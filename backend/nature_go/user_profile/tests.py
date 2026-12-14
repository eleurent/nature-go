from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APITestCase

from observation.models import Observation, RARITY_RARE, Species
from university.models import MultipleChoiceQuestion, MultipleChoiceUserAnswer, Quiz
from user_profile.models import Profile

User = get_user_model()


class ProfileTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='naturalist_prof', password='StrongPassword123!'
        )
        self.client.force_authenticate(user=self.user)
        self.profile, _ = Profile.objects.get_or_create(user=self.user)
        self.species = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Erithacus rubecula',
            commonNames=['European Robin'],
            genus='Erithacus',
            family='Muscicapidae',
            rarity_gpt=1.0,
        )
        self.q1 = MultipleChoiceQuestion.objects.create(
            species=self.species,
            question='Q1?',
            choices=['A', 'B', 'C', 'D'],
            correct_choice=0,
        )
        self.q2 = MultipleChoiceQuestion.objects.create(
            species=self.species,
            question='Q2?',
            choices=['A', 'B', 'C', 'D'],
            correct_choice=1,
        )

    def test_quiz_mean_score_excludes_unanswered_and_partial_quizzes(self):
        # Unanswered quiz
        unanswered = Quiz.objects.create(user=self.user)
        unanswered.multiple_choice_questions.add(self.q1, self.q2)

        # Partially answered quiz (1 of 2 answered)
        partial = Quiz.objects.create(user=self.user)
        partial.multiple_choice_questions.add(self.q1, self.q2)
        MultipleChoiceUserAnswer.objects.create(
            quiz=partial, question=self.q1, user_answer=0
        )

        # No completed quizzes yet -> quiz_mean_score is None
        resp_empty = self.client.get('/api/profile/')
        self.assertEqual(resp_empty.status_code, status.HTTP_200_OK)
        self.assertIsNone(resp_empty.data['quiz_mean_score'])

        # Completed quiz 1: 2/2 correct
        done1 = Quiz.objects.create(user=self.user)
        done1.multiple_choice_questions.add(self.q1, self.q2)
        MultipleChoiceUserAnswer.objects.create(quiz=done1, question=self.q1, user_answer=0)
        MultipleChoiceUserAnswer.objects.create(quiz=done1, question=self.q2, user_answer=1)

        # Completed quiz 2: 1/2 correct
        done2 = Quiz.objects.create(user=self.user)
        done2.multiple_choice_questions.add(self.q1, self.q2)
        MultipleChoiceUserAnswer.objects.create(quiz=done2, question=self.q1, user_answer=0)
        MultipleChoiceUserAnswer.objects.create(quiz=done2, question=self.q2, user_answer=2)

        resp = self.client.get('/api/profile/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertAlmostEqual(resp.data['quiz_mean_score'], 1.5)
        self.assertEqual(resp.data['quiz_count'], 4)

    def test_gain_xp_from_observation_and_level_progression_is_idempotent(self):
        obs = Observation.objects.create(
            user=self.user,
            species=self.species,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=SimpleUploadedFile('r.jpg', b'img', content_type='image/jpeg'),
            rarity=RARITY_RARE,
        )
        # Rare (20) + New (50) = 70 XP -> reaches Level 2 (level_xp(2) = 70)
        self.profile.gain_xp_from(obs)
        self.profile.refresh_from_db()
        obs.refresh_from_db()
        self.assertEqual(obs.xp['total'], 70)
        self.assertEqual(self.profile.xp, 70)
        self.assertEqual(self.profile.level, 2)

        # Calling gain_xp_from again on same observation must not double-award XP
        self.profile.gain_xp_from(obs)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.xp, 70)

    def test_gain_xp_from_quiz(self):
        quiz = Quiz.objects.create(user=self.user)
        quiz.multiple_choice_questions.add(self.q1, self.q2)
        MultipleChoiceUserAnswer.objects.create(quiz=quiz, question=self.q1, user_answer=0)
        MultipleChoiceUserAnswer.objects.create(quiz=quiz, question=self.q2, user_answer=0)

        self.profile.gain_xp_from(quiz)
        self.profile.refresh_from_db()
        quiz.refresh_from_db()
        self.assertEqual(quiz.xp['total'], 10)
        self.assertEqual(self.profile.xp, 10)

    def test_gain_xp_from_quiz_uses_question_difficulty(self):
        q_easy = MultipleChoiceQuestion.objects.create(
            species=self.species,
            question='Easy Q?',
            choices=['A', 'B', 'C', 'D'],
            correct_choice=0,
            difficulty=MultipleChoiceQuestion.DIFFICULTY_EASY,
        )
        q_medium = MultipleChoiceQuestion.objects.create(
            species=self.species,
            question='Medium Q?',
            choices=['A', 'B', 'C', 'D'],
            correct_choice=1,
            difficulty=MultipleChoiceQuestion.DIFFICULTY_MEDIUM,
        )
        q_hard = MultipleChoiceQuestion.objects.create(
            species=self.species,
            question='Hard Q?',
            choices=['A', 'B', 'C', 'D'],
            correct_choice=2,
            difficulty=MultipleChoiceQuestion.DIFFICULTY_HARD,
        )
        q_hard_wrong = MultipleChoiceQuestion.objects.create(
            species=self.species,
            question='Hard Wrong Q?',
            choices=['A', 'B', 'C', 'D'],
            correct_choice=3,
            difficulty=MultipleChoiceQuestion.DIFFICULTY_HARD,
        )
        quiz = Quiz.objects.create(user=self.user)
        quiz.multiple_choice_questions.add(q_easy, q_medium, q_hard, q_hard_wrong)
        MultipleChoiceUserAnswer.objects.create(quiz=quiz, question=q_easy, user_answer=0)
        MultipleChoiceUserAnswer.objects.create(quiz=quiz, question=q_medium, user_answer=1)
        MultipleChoiceUserAnswer.objects.create(quiz=quiz, question=q_hard, user_answer=2)
        MultipleChoiceUserAnswer.objects.create(quiz=quiz, question=q_hard_wrong, user_answer=0)

        self.profile.gain_xp_from(quiz)
        quiz.refresh_from_db()
        # Easy (5) + Medium (10) + Hard (20) + Incorrect (0) = 35 XP
        self.assertEqual(quiz.xp['total'], 35)
        self.assertEqual(
            [item['total'] for item in quiz.xp['breakdown']],
            [5, 10, 20, 0],
        )

    def test_profile_language_default_and_patch(self):
        get_resp = self.client.get('/api/profile/')
        self.assertEqual(get_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(get_resp.data['language'], '')

        patch_fr = self.client.patch(
            '/api/profile/',
            {'language': 'fr'},
            format='json',
        )
        self.assertEqual(patch_fr.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_fr.data['language'], 'fr')
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.language, 'fr')

        patch_en = self.client.patch(
            '/api/profile/',
            {'language': 'en'},
            format='json',
        )
        self.assertEqual(patch_en.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_en.data['language'], 'en')
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.language, 'en')

        patch_blank = self.client.patch(
            '/api/profile/',
            {'language': ''},
            format='json',
        )
        self.assertEqual(patch_blank.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_blank.data['language'], '')
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.language, '')

        bad_resp = self.client.patch(
            '/api/profile/',
            {'language': 'de'},
            format='json',
        )
        self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_i18n_language_negotiation_priority(self):
        from rest_framework.test import APIRequestFactory
        from nature_go.i18n import get_request_language, get_user_language, normalize_language

        self.assertEqual(normalize_language(None), 'en')
        self.assertEqual(normalize_language(''), 'en')
        self.assertEqual(normalize_language('fr'), 'fr')
        self.assertEqual(normalize_language('fr-FR'), 'fr')
        self.assertEqual(normalize_language('fr_CA,fr;q=0.9,en-US;q=0.8'), 'fr')
        self.assertEqual(normalize_language('de-DE,de;q=0.9,fr;q=0.8,en;q=0.7'), 'fr')
        self.assertEqual(normalize_language('fr;q=0,en;q=0.5'), 'en')
        self.assertEqual(normalize_language('es-ES'), 'en')

        factory = APIRequestFactory()

        # Unset profile.language ('') falls through cleanly to Accept-Language -> 'en'
        self.assertEqual(self.profile.language, '')
        self.assertEqual(get_user_language(self.user), 'en')
        self.assertEqual(get_user_language(self.user, default='fr'), 'fr')

        req_fr = factory.get('/api/profile/', HTTP_ACCEPT_LANGUAGE='fr-FR,fr;q=0.9')
        req_fr.user = self.user
        self.assertEqual(get_request_language(req_fr), 'fr')

        req_none = factory.get('/api/profile/')
        req_none.user = self.user
        self.assertEqual(get_request_language(req_none), 'en')

        req_de = factory.get('/api/profile/', HTTP_ACCEPT_LANGUAGE='de-DE,de;q=0.9')
        req_de.user = self.user
        self.assertEqual(get_request_language(req_de), 'en')

        self.profile.language = 'fr'
        self.profile.save(update_fields=['language'])

        # 1. ?lang= overrides Accept-Language and profile.language
        req = factory.get('/api/profile/?lang=en', HTTP_ACCEPT_LANGUAGE='fr-FR,fr;q=0.9')
        req.user = self.user
        self.assertEqual(get_request_language(req), 'en')

        # 2. Accept-Language overrides profile.language
        req = factory.get('/api/profile/', HTTP_ACCEPT_LANGUAGE='en-US,en;q=0.9')
        req.user = self.user
        self.assertEqual(get_request_language(req), 'en')

        # 3. Profile.language used when no ?lang= and no supported Accept-Language
        req = factory.get('/api/profile/', HTTP_ACCEPT_LANGUAGE='de-DE,de;q=0.9')
        req.user = self.user
        self.assertEqual(get_request_language(req), 'fr')

        req = factory.get('/api/profile/')
        req.user = self.user
        self.assertEqual(get_request_language(req), 'fr')

        # 4. Default 'en' for anonymous request with no headers
        anon_req = factory.get('/api/profile/')
        self.assertEqual(get_request_language(anon_req), 'en')


