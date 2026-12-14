from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APITestCase

from observation.models import Observation, Species
from university.models import MultipleChoiceQuestion, Quiz


User = get_user_model()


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
