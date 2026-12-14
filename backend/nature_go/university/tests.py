from datetime import timedelta
from io import BytesIO
import json
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from generation.question_generation import (
    format_descriptions_material,
    parse_questions,
)
from observation.models import Observation, Species, UserSpeciesIllustration
from university.distractors import (
    get_poster_indexes,
    is_broad_country_poster,
    mint_visual_question,
    select_distractors,
)
from university.models import (
    MultipleChoiceQuestion,
    Quiz,
    SpacedRepetitionCard,
)
from university.spaced_repetition import (
    assemble_quiz_questions,
    get_user_stats,
    record_answer,
)


User = get_user_model()


def _make_png_bytes(color=(40, 120, 80, 255)) -> bytes:
    img = Image.new('RGBA', (16, 16), color=color)
    buf = BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


def _make_jpeg_bytes(color=(100, 80, 60)) -> bytes:
    img = Image.new('RGB', (16, 16), color=color)
    buf = BytesIO()
    img.save(buf, format='JPEG')
    return buf.getvalue()


class QuizSecurityTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='student', password='StrongPassword123!')
        self.other_user = User.objects.create_user(username='other', password='StrongPassword123!')
        self.species = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Turdus merula',
            genus='Turdus',
            family='Turdidae',
        )
        self.question_in_quiz = MultipleChoiceQuestion.objects.create(
            species=self.species,
            question='What is its common name?',
            choices=['Blackbird', 'Robin', 'Sparrow', 'Wren'],
            correct_choice=0,
        )
        self.question_in_quiz_2 = MultipleChoiceQuestion.objects.create(
            species=self.species,
            question='What color is the adult male plumage?',
            choices=['Black', 'Blue', 'Green', 'White'],
            correct_choice=0,
        )
        self.question_outside_quiz = MultipleChoiceQuestion.objects.create(
            species=self.species,
            question='Where does it nest?',
            choices=['Trees', 'Caves', 'Burrows', 'Cliffs'],
            correct_choice=0,
        )
        self.quiz = Quiz.objects.create(user=self.user)
        self.quiz.multiple_choice_questions.add(self.question_in_quiz)
        self.other_quiz = Quiz.objects.create(user=self.other_user)
        self.client.force_authenticate(user=self.user)

    def test_cannot_inject_arbitrary_xp_on_quiz_patch(self):
        response = self.client.patch(
            f'/api/university/quiz/{self.quiz.id}/',
            {'xp': {'total': 999999}},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.quiz.refresh_from_db()
        self.assertEqual(self.quiz.xp, {})

    def test_cannot_submit_question_outside_quiz(self):
        response = self.client.patch(
            f'/api/university/quiz/{self.quiz.id}/',
            {
                'multiplechoiceuseranswer_set': [
                    {
                        'quiz': self.quiz.id,
                        'question': self.question_outside_quiz.id,
                        'user_answer': 0,
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_write_answers_to_other_users_quiz(self):
        response = self.client.patch(
            f'/api/university/quiz/{self.quiz.id}/',
            {
                'multiplechoiceuseranswer_set': [
                    {
                        'quiz': self.other_quiz.id,
                        'question': self.question_in_quiz.id,
                        'user_answer': 0,
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.other_quiz.multiplechoiceuseranswer_set.count(), 0)
        self.assertEqual(self.quiz.multiplechoiceuseranswer_set.count(), 1)

    def test_append_only_answers_preserve_immediate_feedback_and_block_tampering(self):
        multi_quiz = Quiz.objects.create(user=self.user)
        multi_quiz.multiple_choice_questions.add(
            self.question_in_quiz, self.question_in_quiz_2
        )

        # Unanswered questions never expose correct_choice
        get_resp = self.client.get(f'/api/university/quiz/{multi_quiz.id}/')
        self.assertEqual(get_resp.status_code, status.HTTP_200_OK)
        for q in get_resp.data['multiple_choice_questions']:
            self.assertNotIn('correct_choice', q)

        # Partial submission (1 of 2): returns immediate feedback for submitted answer
        partial_resp = self.client.patch(
            f'/api/university/quiz/{multi_quiz.id}/',
            {
                'multiplechoiceuseranswer_set': [
                    {
                        'quiz': multi_quiz.id,
                        'question': self.question_in_quiz.id,
                        'user_answer': 1,
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(partial_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(partial_resp.data['multiplechoiceuseranswer_set']), 1)
        answer_item = partial_resp.data['multiplechoiceuseranswer_set'][0]
        self.assertFalse(answer_item['is_correct'])
        self.assertEqual(answer_item['correct_choice'], 0)
        self.assertEqual(partial_resp.data['xp'], {})

        # Attempting to alter the already-submitted answer (answer-oracle exploit) is rejected
        tamper_resp = self.client.patch(
            f'/api/university/quiz/{multi_quiz.id}/',
            {
                'multiplechoiceuseranswer_set': [
                    {
                        'quiz': multi_quiz.id,
                        'question': self.question_in_quiz.id,
                        'user_answer': 0,
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(tamper_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Duplicate question IDs in one submission must be rejected with 400
        dup_resp = self.client.patch(
            f'/api/university/quiz/{multi_quiz.id}/',
            {
                'multiplechoiceuseranswer_set': [
                    {
                        'quiz': multi_quiz.id,
                        'question': self.question_in_quiz_2.id,
                        'user_answer': 0,
                    },
                    {
                        'quiz': multi_quiz.id,
                        'question': self.question_in_quiz_2.id,
                        'user_answer': 1,
                    },
                ]
            },
            format='json',
        )
        self.assertEqual(dup_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Submitting Q2 (with Q1 unchanged, as PWA does) appends Q2, grades quiz, and awards XP
        full_resp = self.client.patch(
            f'/api/university/quiz/{multi_quiz.id}/',
            {
                'multiplechoiceuseranswer_set': [
                    {
                        'quiz': multi_quiz.id,
                        'question': self.question_in_quiz.id,
                        'user_answer': 1,
                    },
                    {
                        'quiz': multi_quiz.id,
                        'question': self.question_in_quiz_2.id,
                        'user_answer': 0,
                    },
                ]
            },
            format='json',
        )
        self.assertEqual(full_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(full_resp.data['xp'])
        self.assertEqual(len(full_resp.data['multiplechoiceuseranswer_set']), 2)

        # Subsequent edits once xp is set must be rejected with 400
        edit_after_grade = self.client.patch(
            f'/api/university/quiz/{multi_quiz.id}/',
            {
                'multiplechoiceuseranswer_set': [
                    {
                        'quiz': multi_quiz.id,
                        'question': self.question_in_quiz.id,
                        'user_answer': 1,
                    },
                    {
                        'quiz': multi_quiz.id,
                        'question': self.question_in_quiz_2.id,
                        'user_answer': 0,
                    },
                ]
            },
            format='json',
        )
        self.assertEqual(edit_after_grade.status_code, status.HTTP_400_BAD_REQUEST)

    def test_question_generation_existing_questions_does_not_typeerror(self):
        admin = User.objects.create_superuser(username='prof', password='StrongPassword123!')
        self.client.force_authenticate(user=admin)
        with patch('university.views.generate_questions') as mock_gen:
            resp = self.client.post(f'/api/university/quiz/questions/generate/{self.species.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        mock_gen.assert_not_called()
        self.assertGreaterEqual(len(resp.data), 1)

    def test_quiz_get_or_create_post_creates_quiz_for_request_user(self):
        Observation.objects.create(
            user=self.user,
            species=self.species,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=SimpleUploadedFile('bird.jpg', b'img', content_type='image/jpeg'),
        )
        resp = self.client.post('/api/university/quiz/get_or_create/', {}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['user'], self.user.id)
        self.assertGreaterEqual(len(resp.data['multiple_choice_questions']), 1)


class SmartDistractorsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='ornithologist', password='StrongPassword123!'
        )

    def test_poster_reverse_index_prefers_thematic_over_broad_country(self):
        sci_to_posters, _ = get_poster_indexes()
        # Corvus corone is in birds_corvids (thematic) and birds_uk / birds_france (broad)
        posters = sci_to_posters.get('corvus corone', ())
        self.assertIn('birds_corvids', posters)
        self.assertFalse(is_broad_country_poster(posters[0]))
        self.assertTrue(is_broad_country_poster('birds_uk'))
        self.assertTrue(is_broad_country_poster('plants_france'))
        self.assertTrue(is_broad_country_poster('birds_us'))

    def test_tier1_same_genus_returns_hard(self):
        target = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Turdus merula',
            commonNames=['Eurasian Blackbird'],
            genus='Turdus',
            family='Turdidae',
        )
        for sci, name in [
            ('Turdus philomelos', 'Song Thrush'),
            ('Turdus pilaris', 'Fieldfare'),
            ('Turdus iliacus', 'Redwing'),
        ]:
            Species.objects.create(
                type=Species.BIRD_TYPE,
                scientificNameWithoutAuthor=sci,
                commonNames=[name],
                genus='Turdus',
                family='Turdidae',
            )
        # Distractor of another type must never be picked
        Species.objects.create(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor='Turdus plantus',
            commonNames=['Fake Plant'],
            genus='Turdus',
            family='Turdidae',
        )

        distractors, difficulty = select_distractors(target, count=3)
        self.assertEqual(len(distractors), 3)
        self.assertEqual(difficulty, MultipleChoiceQuestion.DIFFICULTY_HARD)
        self.assertTrue(all(d.type == Species.BIRD_TYPE for d in distractors))
        self.assertTrue(all(d.genus == 'Turdus' for d in distractors))

    def test_tier2_same_family_returns_hard(self):
        target = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Corvus corax',
            commonNames=['Common Raven'],
            genus='Corvus',
            family='Corvidae',
        )
        for sci, name, genus in [
            ('Pica pica', 'Eurasian Magpie', 'Pica'),
            ('Garrulus glandarius', 'Eurasian Jay', 'Garrulus'),
            ('Coloeus monedula', 'Western Jackdaw', 'Coloeus'),
        ]:
            Species.objects.create(
                type=Species.BIRD_TYPE,
                scientificNameWithoutAuthor=sci,
                commonNames=[name],
                genus=genus,
                family='Corvidae',
            )

        distractors, difficulty = select_distractors(target, count=3)
        self.assertEqual(len(distractors), 3)
        self.assertEqual(difficulty, MultipleChoiceQuestion.DIFFICULTY_HARD)
        self.assertTrue(all(d.family == 'Corvidae' for d in distractors))

    def test_tier3_same_thematic_poster_returns_medium(self):
        # All in birds_raptors thematic poster, but distinct families/genera
        target = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Falco peregrinus',
            commonNames=['Peregrine Falcon'],
            genus='Falco',
            family='Falconidae',
        )
        thematic_peers = [
            ('Pandion haliaetus', 'Osprey', 'Pandion', 'Pandionidae'),
            ('Buteo buteo', 'Common Buzzard', 'Buteo', 'Accipitridae'),
            ('Cathartes aura', 'Turkey Vulture', 'Cathartes', 'Cathartidae'),
        ]
        for sci, name, genus, family in thematic_peers:
            Species.objects.create(
                type=Species.BIRD_TYPE,
                scientificNameWithoutAuthor=sci,
                commonNames=[name],
                genus=genus,
                family=family,
            )
        # Unrelated bird outside birds_raptors
        Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Passer domesticus',
            commonNames=['House Sparrow'],
            genus='Passer',
            family='Passeridae',
        )

        distractors, difficulty = select_distractors(target, count=3)
        self.assertEqual(len(distractors), 3)
        self.assertEqual(difficulty, MultipleChoiceQuestion.DIFFICULTY_MEDIUM)
        picked_scis = {d.scientificNameWithoutAuthor for d in distractors}
        self.assertEqual(
            picked_scis,
            {'Pandion haliaetus', 'Buteo buteo', 'Cathartes aura'},
        )

    def test_tier4_same_type_fallback_returns_easy_and_prefers_common_names(self):
        target = Species.objects.create(
            type=Species.INSECT_TYPE,
            scientificNameWithoutAuthor='Exoticus alpha',
            commonNames=['Alpha Beetle'],
            genus='Exoticus',
            family='Alphidae',
        )
        for idx in range(3):
            Species.objects.create(
                type=Species.INSECT_TYPE,
                scientificNameWithoutAuthor=f'Otherus beta{idx}',
                commonNames=[f'Beta Bug {idx}'],
                genus=f'Otherus{idx}',
                family=f'Betidae{idx}',
            )
        # Species without commonNames should be deprioritized
        Species.objects.create(
            type=Species.INSECT_TYPE,
            scientificNameWithoutAuthor='Namelessus gamma',
            commonNames=[],
            genus='Namelessus',
            family='Gammidae',
        )

        distractors, difficulty = select_distractors(target, count=3)
        self.assertEqual(len(distractors), 3)
        self.assertEqual(difficulty, MultipleChoiceQuestion.DIFFICULTY_EASY)
        self.assertTrue(all(bool(d.commonNames) for d in distractors))

    def test_mint_visual_question_creates_fresh_per_user_questions(self):
        target = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Erithacus rubecula',
            commonNames=['European Robin'],
            genus='Erithacus',
            family='Muscicapidae',
        )
        for idx in range(3):
            Species.objects.create(
                type=Species.BIRD_TYPE,
                scientificNameWithoutAuthor=f'Erithacus peer{idx}',
                commonNames=[f'Robin Peer {idx}'],
                genus='Erithacus',
                family='Muscicapidae',
            )

        q1 = mint_visual_question(
            self.user, target, MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PLATE
        )
        q2 = mint_visual_question(
            self.user, target, MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PLATE
        )
        self.assertIsNotNone(q1)
        self.assertIsNotNone(q2)
        self.assertNotEqual(q1.id, q2.id)
        self.assertEqual(q1.owner_id, self.user.id)
        self.assertEqual(q1.difficulty, MultipleChoiceQuestion.DIFFICULTY_HARD)
        self.assertEqual(q1.choices[q1.correct_choice], 'European Robin')
        self.assertEqual(q2.choices[q2.correct_choice], 'European Robin')
        self.assertEqual(q1.get_card_key(), f'visual_plate:{target.id}')
        self.assertEqual(q1.get_card_key(), q2.get_card_key())


class SpacedRepetitionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='scholar', password='StrongPassword123!'
        )
        self.species = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Alcedo atthis',
            commonNames=['Common Kingfisher'],
            genus='Alcedo',
            family='Alcedinidae',
        )
        self.question = MultipleChoiceQuestion.objects.create(
            species=self.species,
            question='Where does the kingfisher nest?',
            choices=['Riverbank burrows', 'Tree canopies', 'Cliffs', 'Reeds'],
            correct_choice=0,
            question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
            difficulty=MultipleChoiceQuestion.DIFFICULTY_MEDIUM,
        )

    def test_sm2_correct_and_incorrect_transitions(self):
        t0 = timezone.now()

        # Rep 1: interval=1, ease=2.6, box=1
        card = record_answer(self.user, self.question, is_correct=True, now=t0)
        self.assertEqual(card.repetitions, 1)
        self.assertEqual(card.interval_days, 1.0)
        self.assertAlmostEqual(card.ease_factor, 2.6)
        self.assertEqual(card.box, 1)
        self.assertEqual(card.lapses, 0)
        self.assertEqual(card.due_at, t0 + timedelta(days=1.0))

        # Rep 2: interval=3, ease=2.7, box=2
        t1 = t0 + timedelta(days=1)
        card = record_answer(self.user, self.question, is_correct=True, now=t1)
        self.assertEqual(card.repetitions, 2)
        self.assertEqual(card.interval_days, 3.0)
        self.assertAlmostEqual(card.ease_factor, 2.7)
        self.assertEqual(card.box, 2)

        # Rep 3: interval=round(3.0 * 2.7, 1) = 8.1, ease=2.8, box=3
        t2 = t1 + timedelta(days=3)
        card = record_answer(self.user, self.question, is_correct=True, now=t2)
        self.assertEqual(card.repetitions, 3)
        self.assertAlmostEqual(card.interval_days, 8.1)
        self.assertAlmostEqual(card.ease_factor, 2.8)
        self.assertEqual(card.box, 3)

        # Incorrect answer -> lapse: rep=0, lapses=1, interval=0.25, ease=2.6, box=2
        t3 = t2 + timedelta(days=8)
        card = record_answer(self.user, self.question, is_correct=False, now=t3)
        self.assertEqual(card.repetitions, 0)
        self.assertEqual(card.lapses, 1)
        self.assertAlmostEqual(card.interval_days, 0.25)
        self.assertAlmostEqual(card.ease_factor, 2.6)
        self.assertEqual(card.box, 2)
        self.assertEqual(card.due_at, t3 + timedelta(hours=6))

        # Repeated lapses clamp ease >= 1.3 and box >= 0
        for _ in range(10):
            card = record_answer(self.user, self.question, is_correct=False, now=t3)
        self.assertAlmostEqual(card.ease_factor, 1.3)
        self.assertEqual(card.box, 0)

        # Repeated correct answers clamp interval <= 90, ease <= 3.0, box <= 5
        for _ in range(25):
            card = record_answer(self.user, self.question, is_correct=True, now=t3)
        self.assertLessEqual(card.interval_days, 90.0)
        self.assertAlmostEqual(card.ease_factor, 3.0)
        self.assertEqual(card.box, 5)


class OxfordUniversity2APITests(APITestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()

        self.user = User.objects.create_user(
            username='oxford_student', password='StrongPassword123!'
        )
        self.other_user = User.objects.create_user(
            username='oxford_other', password='StrongPassword123!'
        )
        self.client.force_authenticate(user=self.user)

        # Create 6 bird species (with illustrations) + 2 plant species
        self.birds = []
        for idx in range(6):
            sp = Species.objects.create(
                type=Species.BIRD_TYPE,
                scientificNameWithoutAuthor=f'Parus birdus{idx}',
                commonNames=[f'Test Bird {idx}'],
                genus='Parus',
                family='Paridae',
                descriptions=[
                    f'Paragraph zero about bird {idx}.',
                    f'Paragraph one about bird {idx}.',
                    f'Paragraph two about bird {idx}.',
                ],
            )
            sp.illustration_transparent.save(
                f'bird_{idx}.png',
                SimpleUploadedFile(
                    f'bird_{idx}.png', _make_png_bytes(), content_type='image/png'
                ),
                save=True,
            )
            self.birds.append(sp)

        self.plants = []
        for idx in range(2):
            sp = Species.objects.create(
                type=Species.PLANT_TYPE,
                scientificNameWithoutAuthor=f'Rosa plantus{idx}',
                commonNames=[f'Test Plant {idx}'],
                genus='Rosa',
                family='Rosaceae',
                descriptions=[f'Paragraph zero about plant {idx}.'],
            )
            sp.illustration_transparent.save(
                f'plant_{idx}.png',
                SimpleUploadedFile(
                    f'plant_{idx}.png', _make_png_bytes(), content_type='image/png'
                ),
                save=True,
            )
            self.plants.append(sp)

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    def _observe(self, user, species, with_image=True):
        image = (
            SimpleUploadedFile(
                f'obs_{species.id}.jpg', _make_jpeg_bytes(), content_type='image/jpeg'
            )
            if with_image
            else ''
        )
        return Observation.objects.create(
            user=user,
            species=species,
            type=species.type,
            organ='whole',
            image=image,
        )

    def test_paragraph_index_unlocks_progressively_with_observation_count(self):
        bird = self.birds[0]
        q0 = MultipleChoiceQuestion.objects.create(
            species=bird,
            question='Para 0 Q',
            choices=['A', 'B', 'C', 'D'],
            correct_choice=0,
            paragraph_index=0,
        )
        q1 = MultipleChoiceQuestion.objects.create(
            species=bird,
            question='Para 1 Q',
            choices=['A', 'B', 'C', 'D'],
            correct_choice=0,
            paragraph_index=1,
        )
        q2 = MultipleChoiceQuestion.objects.create(
            species=bird,
            question='Para 2 Q',
            choices=['A', 'B', 'C', 'D'],
            correct_choice=0,
            paragraph_index=2,
        )
        q_none = MultipleChoiceQuestion.objects.create(
            species=bird,
            question='Legacy Q',
            choices=['A', 'B', 'C', 'D'],
            correct_choice=0,
            paragraph_index=None,
        )

        # 1 observation -> unlocks paragraph 0 and None only
        self._observe(self.user, bird)
        qs_1 = assemble_quiz_questions(self.user, mode=Quiz.MODE_TEXT, target_count=10)
        ids_1 = {q.id for q in qs_1}
        self.assertEqual(ids_1, {q0.id, q_none.id})

        # 2nd observation -> unlocks paragraph 1 too (still locks paragraph 2)
        self._observe(self.user, bird)
        qs_2 = assemble_quiz_questions(self.user, mode=Quiz.MODE_TEXT, target_count=10)
        ids_2 = {q.id for q in qs_2}
        self.assertEqual(ids_2, {q0.id, q1.id, q_none.id})

        # 3rd observation -> unlocks paragraph 2 too
        self._observe(self.user, bird)
        qs_3 = assemble_quiz_questions(self.user, mode=Quiz.MODE_TEXT, target_count=10)
        ids_3 = {q.id for q in qs_3}
        self.assertEqual(ids_3, {q0.id, q1.id, q2.id, q_none.id})

    def test_exam_assembly_enforces_species_diversity_and_overdue_priority(self):
        text_qs = []
        for bird in self.birds:
            self._observe(self.user, bird)
            text_qs.append(
                MultipleChoiceQuestion.objects.create(
                    species=bird,
                    question=f'Fact about {bird.scientificNameWithoutAuthor}?',
                    choices=['Yes', 'No', 'Maybe', 'Never'],
                    correct_choice=0,
                    paragraph_index=0,
                )
            )

        now = timezone.now()
        # Mark bird 0 text card overdue, bird 1 future review-ahead
        SpacedRepetitionCard.objects.create(
            user=self.user,
            species=self.birds[0],
            card_key=f'text:{text_qs[0].id}',
            due_at=now - timedelta(hours=2),
            lapses=2,
        )
        SpacedRepetitionCard.objects.create(
            user=self.user,
            species=self.birds[1],
            card_key=f'text:{text_qs[1].id}',
            due_at=now + timedelta(days=5),
            box=3,
        )

        # In text mode with 6 species, 5 questions must be from 5 distinct species,
        # including overdue bird 0 and excluding future review-ahead bird 1
        assembled = assemble_quiz_questions(
            self.user, mode=Quiz.MODE_TEXT, target_count=5, now=now
        )
        self.assertEqual(len(assembled), 5)
        species_ids = [q.species_id for q in assembled]
        self.assertEqual(len(set(species_ids)), 5)
        self.assertIn(text_qs[0].id, [q.id for q in assembled])
        self.assertNotIn(text_qs[1].id, [q.id for q in assembled])

    def test_mixed_mode_balances_visual_and_text_and_masks_visual_spoilers(self):
        for bird in self.birds[:5]:
            self._observe(self.user, bird)
            MultipleChoiceQuestion.objects.create(
                species=bird,
                question=f'Trait of {bird.commonNames[0]}?',
                choices=['A', 'B', 'C', 'D'],
                correct_choice=0,
                paragraph_index=0,
            )

        # Create a personal user sketch for bird 0 to verify plate priority
        UserSpeciesIllustration.objects.create(
            user=self.user,
            species=self.birds[0],
            illustration=SimpleUploadedFile(
                'custom_sketch.png', _make_png_bytes(), content_type='image/png'
            ),
        )

        resp = self.client.post(
            '/api/university/quiz/get_or_create/',
            {'mode': 'mixed', 'force_new': True},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['mode'], 'mixed')
        questions = resp.data['multiple_choice_questions']
        self.assertEqual(len(questions), 5)

        visual_qs = [q for q in questions if q['question_type'] != 'text']
        text_qs = [q for q in questions if q['question_type'] == 'text']
        self.assertEqual(len(visual_qs), 3)
        self.assertEqual(len(text_qs), 2)
        # 5 distinct species
        self.assertEqual(len({q['species'] for q in questions}), 5)

        for q in visual_qs:
            self.assertEqual(q['species_name'], '')
            self.assertIsNotNone(q['image_url'])
            self.assertIn(q['difficulty'], ('Easy', 'Medium', 'Hard'))
            self.assertNotIn('correct_choice', q)

        for q in text_qs:
            self.assertTrue(bool(q['species_name']))
            self.assertIsNone(q['image_url'])

        # Answer first question -> reveals species_id, species_name, scientific_name
        # and creates exactly 1 SpacedRepetitionCard; re-sending Q1 with Q2 must not double-update Q1
        quiz_id = resp.data['id']
        q0 = questions[0]
        q1 = questions[1]
        patch1 = self.client.patch(
            f'/api/university/quiz/{quiz_id}/',
            {
                'multiplechoiceuseranswer_set': [
                    {'quiz': quiz_id, 'question': q0['id'], 'user_answer': 0},
                ]
            },
            format='json',
        )
        self.assertEqual(patch1.status_code, status.HTTP_200_OK)
        ans0 = patch1.data['multiplechoiceuseranswer_set'][0]
        self.assertEqual(ans0['species_id'], q0['species'])
        self.assertTrue(bool(ans0['species_name']))
        self.assertTrue(ans0['scientific_name'].startswith('Parus birdus'))

        card0_after_1 = SpacedRepetitionCard.objects.get(user=self.user)
        reps_before = card0_after_1.repetitions
        lapses_before = card0_after_1.lapses

        # Submit Q1 again unchanged alongside Q2
        patch2 = self.client.patch(
            f'/api/university/quiz/{quiz_id}/',
            {
                'multiplechoiceuseranswer_set': [
                    {'quiz': quiz_id, 'question': q0['id'], 'user_answer': 0},
                    {'quiz': quiz_id, 'question': q1['id'], 'user_answer': 0},
                ]
            },
            format='json',
        )
        self.assertEqual(patch2.status_code, status.HTTP_200_OK)
        card0_after_1.refresh_from_db()
        self.assertEqual(card0_after_1.repetitions, reps_before)
        self.assertEqual(card0_after_1.lapses, lapses_before)
        self.assertEqual(SpacedRepetitionCard.objects.filter(user=self.user).count(), 2)

    def test_visual_plate_prefers_user_sketch_over_shared_plate(self):
        bird = self.birds[0]
        self._observe(self.user, bird, with_image=False)
        UserSpeciesIllustration.objects.create(
            user=self.user,
            species=bird,
            illustration=SimpleUploadedFile(
                'my_robin_sketch.png', _make_png_bytes(), content_type='image/png'
            ),
        )
        resp = self.client.post(
            '/api/university/quiz/get_or_create/',
            {'mode': 'visual', 'species_type': 'bird', 'force_new': True},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        q = resp.data['multiple_choice_questions'][0]
        self.assertEqual(q['question_type'], 'visual_plate')
        self.assertEqual(q['species_name'], '')
        self.assertIn('user_illustration', q['image_url'])

    def test_species_type_filter_and_force_new_resume_behavior(self):
        self._observe(self.user, self.birds[0])
        self._observe(self.user, self.plants[0])
        MultipleChoiceQuestion.objects.create(
            species=self.plants[0],
            question='Plant Q?',
            choices=['A', 'B', 'C', 'D'],
            correct_choice=0,
        )

        # Invalid mode / species_type returns 400
        bad_mode = self.client.post(
            '/api/university/quiz/get_or_create/', {'mode': 'bogus'}, format='json'
        )
        self.assertEqual(bad_mode.status_code, status.HTTP_400_BAD_REQUEST)
        bad_type = self.client.post(
            '/api/university/quiz/get_or_create/', {'species_type': 'fungi'}, format='json'
        )
        self.assertEqual(bad_type.status_code, status.HTTP_400_BAD_REQUEST)

        # Create plant-only text quiz
        r1 = self.client.post(
            '/api/university/quiz/get_or_create/',
            {'mode': 'text', 'species_type': 'plant', 'force_new': True},
            format='json',
        )
        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r1.data['mode'], 'text')
        self.assertEqual(r1.data['multiple_choice_questions'][0]['species'], self.plants[0].id)

        # POST with force_new=False resumes matching unfinished quiz (200 OK)
        r_resume = self.client.post(
            '/api/university/quiz/get_or_create/',
            {'mode': 'text', 'species_type': 'plant', 'force_new': False},
            format='json',
        )
        self.assertEqual(r_resume.status_code, status.HTTP_200_OK)
        self.assertEqual(r_resume.data['id'], r1.data['id'])

        # POST with force_new=True creates a brand-new quiz (201 Created)
        r_new = self.client.post(
            '/api/university/quiz/get_or_create/',
            {'mode': 'text', 'species_type': 'plant', 'force_new': True},
            format='json',
        )
        self.assertEqual(r_new.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(r_new.data['id'], r1.data['id'])

    def test_stats_endpoint_reports_due_mastered_total_by_type(self):
        now = timezone.now()
        # 1 due bird card (box 1), 1 mastered bird card (box 4, future), 1 due+mastered plant card
        SpacedRepetitionCard.objects.create(
            user=self.user,
            species=self.birds[0],
            card_key=f'visual_plate:{self.birds[0].id}',
            box=1,
            due_at=now - timedelta(hours=1),
        )
        SpacedRepetitionCard.objects.create(
            user=self.user,
            species=self.birds[1],
            card_key=f'visual_photo:{self.birds[1].id}',
            box=4,
            due_at=now + timedelta(days=10),
        )
        SpacedRepetitionCard.objects.create(
            user=self.user,
            species=self.plants[0],
            card_key=f'visual_plate:{self.plants[0].id}',
            box=5,
            due_at=now - timedelta(minutes=5),
        )
        # Another user's card must be isolated
        SpacedRepetitionCard.objects.create(
            user=self.other_user,
            species=self.birds[2],
            card_key=f'visual_plate:{self.birds[2].id}',
            box=5,
            due_at=now - timedelta(hours=3),
        )

        resp = self.client.get('/api/university/stats/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['total_cards'], 3)
        self.assertEqual(resp.data['due_count'], 2)
        self.assertEqual(resp.data['mastered_count'], 2)
        self.assertEqual(
            resp.data['by_type']['bird'],
            {'due_count': 1, 'mastered_count': 1, 'total_cards': 2},
        )
        self.assertEqual(
            resp.data['by_type']['plant'],
            {'due_count': 1, 'mastered_count': 1, 'total_cards': 1},
        )
        self.assertEqual(
            resp.data['by_type']['insect'],
            {'due_count': 0, 'mastered_count': 0, 'total_cards': 0},
        )

    @patch('university.views.generate_questions')
    def test_lazy_backfill_caps_at_two_species_and_survives_gemini_errors(self, mock_gen):
        # User observed 3 birds with descriptions and 0 text questions
        for bird in self.birds[:3]:
            self._observe(self.user, bird, with_image=False)

        mock_gen.return_value = (
            [
                {
                    'question': 'Auto-generated question?',
                    'choices': ['One', 'Two', 'Three', 'Four'],
                    'correct_choice': 0,
                    'paragraph_index': 0,
                    'difficulty': 'Easy',
                }
            ],
            '[]',
        )

        resp = self.client.post(
            '/api/university/quiz/get_or_create/',
            {'mode': 'text', 'force_new': True},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        # Capped at 2 species per quiz creation
        self.assertEqual(mock_gen.call_count, 2)
        self.assertEqual(len(resp.data['multiple_choice_questions']), 2)

        # When Gemini raises on the remaining 3rd species, quiz creation still succeeds cleanly
        mock_gen.reset_mock()
        mock_gen.side_effect = RuntimeError('Gemini offline')
        resp2 = self.client.post(
            '/api/university/quiz/get_or_create/',
            {'mode': 'text', 'force_new': True},
            format='json',
        )
        self.assertEqual(resp2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(mock_gen.call_count, 1)

    @patch('university.views.MultipleChoiceQuestionGeneration.throttle_classes', [])
    @patch('university.views.generate_questions')
    def test_question_generation_endpoint_allows_observed_user_blocks_unobserved(
        self, mock_gen
    ):
        mock_gen.return_value = (
            [
                {
                    'question': 'Generated Q?',
                    'choices': ['A', 'B', 'C', 'D'],
                    'correct_choice': 2,
                    'paragraph_index': 0,
                    'difficulty': 'Hard',
                }
            ],
            '[]',
        )
        target = self.birds[0]

        # Non-admin who has NOT observed the species -> 403 Forbidden
        forbidden = self.client.post(
            f'/api/university/quiz/questions/generate/{target.id}/'
        )
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)
        mock_gen.assert_not_called()

        # Once user observes the species -> 200 OK & creates shared text question
        self._observe(self.user, target)
        ok_resp = self.client.post(
            f'/api/university/quiz/questions/generate/{target.id}/'
        )
        self.assertEqual(ok_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(ok_resp.data), 1)
        self.assertEqual(ok_resp.data[0]['difficulty'], 'Hard')
        self.assertEqual(ok_resp.data[0]['question_type'], 'text')
        mock_gen.assert_called_once()

    @patch('university.management.commands.generate_missing_questions.generate_questions')
    def test_generate_missing_questions_command(self, mock_gen):
        mock_gen.return_value = (
            [
                {
                    'question': 'Cmd Q?',
                    'choices': ['A', 'B', 'C', 'D'],
                    'correct_choice': 1,
                    'paragraph_index': 0,
                    'difficulty': 'Medium',
                }
            ],
            '[]',
        )
        # Dry run touches nothing
        call_command('generate_missing_questions', '--species-type=plant', '--dry-run')
        mock_gen.assert_not_called()

        # Real run with limit=1 creates text question for 1 plant
        call_command('generate_missing_questions', '--species-type=plant', '--limit=1')
        self.assertEqual(mock_gen.call_count, 1)
        self.assertEqual(
            MultipleChoiceQuestion.objects.filter(
                species__type=Species.PLANT_TYPE,
                question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
                owner__isnull=True,
            ).count(),
            1,
        )

    def test_parse_questions_handles_optional_paragraph_index_and_difficulty(self):
        payload = json.dumps([
            {
                'question': 'Q with fields?',
                'choices': ['A', 'B'],
                'correct_choice': 0,
                'paragraph_index': 2,
                'difficulty': 'hard',
            },
            {
                'question': 'Q with bad optional fields?',
                'choices': ['A', 'B'],
                'correct_choice': 1,
                'paragraph_index': 99,
                'difficulty': 'Extreme',
            },
            {
                'question': 'Legacy Q without optional fields?',
                'choices': ['A', 'B'],
                'correct_choice': 0,
            },
        ])
        parsed = parse_questions(payload)
        self.assertEqual(len(parsed), 3)
        self.assertEqual(parsed[0]['paragraph_index'], 2)
        self.assertEqual(parsed[0]['difficulty'], 'Hard')
        self.assertIsNone(parsed[1]['paragraph_index'])
        self.assertEqual(parsed[1]['difficulty'], 'Medium')
        self.assertIsNone(parsed[2]['paragraph_index'])
        self.assertEqual(parsed[2]['difficulty'], 'Medium')

        formatted = format_descriptions_material(['First para.', 'Second para.'])
        self.assertIn('[Paragraph 0]\nFirst para.', formatted)
        self.assertIn('[Paragraph 1]\nSecond para.', formatted)

    @patch('university.views.generate_questions')
    def test_french_quiz_visual_distractors_lazy_backfill_and_language_isolation(
        self, mock_gen
    ):
        from observation.models import SpeciesTranslation
        from university.distractors import mint_visual_question

        # Add French translations to observed birds + descriptions
        target = self.birds[0]
        distractor_bird = self.birds[1]
        SpeciesTranslation.objects.create(
            species=target,
            language='fr',
            common_names=['Oiseau cible'],
            descriptions=['Un oiseau forestier discret au chant flûté.'],
        )
        SpeciesTranslation.objects.create(
            species=distractor_bird,
            language='fr',
            common_names=['Oiseau voisin'],
        )
        self._observe(self.user, target)

        # Create an English text question — must NOT leak into French quiz
        en_q = MultipleChoiceQuestion.objects.create(
            species=target,
            question='English-only question?',
            choices=['Yes', 'No'],
            correct_choice=0,
            question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
            language='en',
            paragraph_index=0,
        )

        # Direct mint_visual_question in FR uses French prompts & French names
        visual_fr = mint_visual_question(
            user=self.user,
            species=target,
            question_type=MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PLATE,
            language='fr',
        )
        self.assertIsNotNone(visual_fr)
        self.assertEqual(visual_fr.language, 'fr')
        self.assertEqual(visual_fr.question, 'Quelle est cette espèce ?')
        self.assertIn('Oiseau cible', visual_fr.choices)

        photo_fr = mint_visual_question(
            user=self.user,
            species=target,
            question_type=MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PHOTO,
            language='fr',
        )
        self.assertIsNotNone(photo_fr)
        self.assertEqual(photo_fr.question, 'Quelle espèce apparaît sur cette photo ?')

        # First create an unfinished English quiz
        en_quiz_resp = self.client.get(
            '/api/university/quiz/get_or_create/?mode=text&lang=en'
        )
        self.assertEqual(en_quiz_resp.status_code, status.HTTP_201_CREATED)
        en_quiz_id = en_quiz_resp.data['id']

        # Now request a French text quiz -> must NOT return unfinished EN quiz,
        # must lazily backfill FR text question from French SpeciesTranslation.descriptions
        mock_gen.return_value = (
            [
                {
                    'question': 'Comment décrire le chant de cet oiseau ?',
                    'choices': ['Flûté', 'Rauque', 'Silencieux', 'Strident'],
                    'correct_choice': 0,
                    'paragraph_index': 0,
                    'difficulty': 'Medium',
                }
            ],
            '[]',
        )
        fr_quiz_resp = self.client.get(
            '/api/university/quiz/get_or_create/?mode=text',
            HTTP_ACCEPT_LANGUAGE='fr-FR,fr;q=0.9',
        )
        self.assertEqual(fr_quiz_resp.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(fr_quiz_resp.data['id'], en_quiz_id)
        self.assertEqual(len(fr_quiz_resp.data['multiple_choice_questions']), 1)
        fr_q_data = fr_quiz_resp.data['multiple_choice_questions'][0]
        self.assertNotEqual(fr_q_data['id'], en_q.id)
        self.assertEqual(fr_q_data['question'], 'Comment décrire le chant de cet oiseau ?')
        self.assertEqual(fr_q_data['species_name'], 'Oiseau cible')
        mock_gen.assert_called_once()
        self.assertEqual(mock_gen.call_args.kwargs.get('language'), 'fr')

        # Re-fetching in French resumes the unfinished French quiz (200 OK)
        fr_resume = self.client.get(
            '/api/university/quiz/get_or_create/?mode=text',
            HTTP_ACCEPT_LANGUAGE='fr',
        )
        self.assertEqual(fr_resume.status_code, status.HTTP_200_OK)
        self.assertEqual(fr_resume.data['id'], fr_quiz_resp.data['id'])

        # Answering the French quiz reveals localized French species_name
        answer_resp = self.client.patch(
            f"/api/university/quiz/{fr_quiz_resp.data['id']}/",
            {
                'multiplechoiceuseranswer_set': [
                    {
                        'quiz': fr_quiz_resp.data['id'],
                        'question': fr_q_data['id'],
                        'user_answer': 0,
                    }
                ]
            },
            format='json',
            HTTP_ACCEPT_LANGUAGE='fr',
        )
        self.assertEqual(answer_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            answer_resp.data['multiplechoiceuseranswer_set'][0]['species_name'],
            'Oiseau cible',
        )


