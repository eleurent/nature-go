import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from notifications.models import Notification
from notifications.services import notify_level_up, notify_new_species
from observation.models import Observation, Species
from university.models import MultipleChoiceQuestion, Quiz
from user_profile.models import Profile


User = get_user_model()


class NotificationAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='naturalist', password='StrongPassword123!'
        )
        self.other_user = User.objects.create_user(
            username='rival', password='StrongPassword123!'
        )
        self.client.force_authenticate(user=self.user)

        self.n1 = Notification.objects.create(
            user=self.user,
            notification_type=Notification.TYPE_LEVEL_UP,
            title='Promoted to Field Assistant!',
            message='Level 2 reached.',
            data={'old_level': 1, 'new_level': 2},
        )
        self.n2 = Notification.objects.create(
            user=self.user,
            notification_type=Notification.TYPE_BADGE_UNLOCKED,
            title='Pigeons — Bronze Badge Unlocked!',
            message='Bronze rank achieved.',
            data={'poster_id': 'birds_pigeons', 'new_level': 'Bronze'},
            is_read=True,
        )
        self.other_notif = Notification.objects.create(
            user=self.other_user,
            notification_type=Notification.TYPE_INFO,
            title='Private dispatch',
        )

    def test_list_notifications_scoped_to_user_and_filters(self):
        resp = self.client.get('/api/notifications/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        ids = [n['id'] for n in resp.data]
        self.assertEqual(set(ids), {self.n1.id, self.n2.id})

        unread_resp = self.client.get('/api/notifications/?unread=true')
        self.assertEqual(unread_resp.status_code, status.HTTP_200_OK)
        self.assertEqual([n['id'] for n in unread_resp.data], [self.n1.id])

        type_resp = self.client.get('/api/notifications/?type=badge_unlocked')
        self.assertEqual(type_resp.status_code, status.HTTP_200_OK)
        self.assertEqual([n['id'] for n in type_resp.data], [self.n2.id])

    def test_unread_count_and_mark_read(self):
        count_resp = self.client.get('/api/notifications/unread_count/')
        self.assertEqual(count_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(count_resp.data['unread_count'], 1)

        mark_resp = self.client.post(
            '/api/notifications/mark_read/',
            {'ids': [self.n1.id, self.other_notif.id]},
            format='json',
        )
        self.assertEqual(mark_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(mark_resp.data['updated'], 1)
        self.assertEqual(mark_resp.data['unread_count'], 0)

        self.other_notif.refresh_from_db()
        self.assertFalse(self.other_notif.is_read)

    def test_mark_single_read_and_delete_isolation(self):
        resp = self.client.post(f'/api/notifications/{self.other_notif.id}/read/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

        del_resp = self.client.delete(f'/api/notifications/{self.other_notif.id}/')
        self.assertEqual(del_resp.status_code, status.HTTP_404_NOT_FOUND)

        own_resp = self.client.post(f'/api/notifications/{self.n1.id}/read/')
        self.assertEqual(own_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(own_resp.data['notification']['is_read'])

        own_del = self.client.delete(f'/api/notifications/{self.n2.id}/')
        self.assertEqual(own_del.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Notification.objects.filter(id=self.n2.id).exists())

    def test_mark_read_string_false_and_ids_cap(self):
        extra = Notification.objects.create(
            user=self.user,
            notification_type=Notification.TYPE_INFO,
            title='Keep unread',
        )
        resp = self.client.post(
            '/api/notifications/mark_read/',
            {'all': 'false', 'ids': [self.n1.id]},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['updated'], 1)
        extra.refresh_from_db()
        self.assertFalse(extra.is_read)

        too_many_resp = self.client.post(
            '/api/notifications/mark_read/',
            {'ids': list(range(501))},
            format='json',
        )
        self.assertEqual(too_many_resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_level_11_plus_notification_avoids_duplicate_title(self):
        notif = notify_level_up(self.user, old_level=10, new_level=11)
        self.assertEqual(notif.title, 'Reached Level 11!')
        self.assertEqual(notif.message.count('Distinguished Professor'), 1)

    def test_notify_new_species_uses_correct_indefinite_article(self):
        species = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Ardea cinerea',
            commonNames=['Grey Heron'],
            genus='Ardea',
            family='Ardeidae',
        )
        uncommon_notif = notify_new_species(self.user, species, rarity='Uncommon')
        self.assertIn('Discovered an uncommon bird', uncommon_notif.message)

        rare_notif = notify_new_species(self.user, species, rarity='Rare')
        self.assertIn('Discovered a rare bird', rare_notif.message)


class ProgressionNotificationTests(APITestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()
        self.user = User.objects.create_user(
            username='darwin', password='StrongPassword123!'
        )
        self.client.force_authenticate(user=self.user)
        self.profile, _ = Profile.objects.get_or_create(user=self.user)

        # Columba livia is in the 'birds_pigeons' poster (3 core species -> 1 seen = 33% = Bronze)
        self.pigeon = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Columba livia',
            commonNames=['Rock Dove'],
            genus='Columba',
            family='Columbidae',
            rarity_gpt=3.5,  # Uncommon -> 10 XP + 50 New = 60 XP (enough for Level 1 -> Level 2 at 70? Wait: level_xp(2)=70)
        )

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    @patch('observation.views.rate_observation_rarity')
    def test_observation_confirm_creates_level_badge_species_and_milestone_notifications(self, _mock_rate):
        # Give user 15 XP so 60 XP from observation crosses level 2 threshold (70 XP)
        self.profile.xp = 15
        self.profile.save()

        observation = Observation.objects.create(
            user=self.user,
            image=SimpleUploadedFile('pigeon.jpg', b'img', content_type='image/jpeg'),
            type=Species.BIRD_TYPE,
            organ='whole',
            identification_response={
                'results': [{'species': {'id': self.pigeon.id}, 'confidence': 0.95}]
            },
        )

        resp = self.client.patch(
            f'/api/species/observation/{observation.id}/',
            {'species': 0},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('achievements', resp.data)
        self.assertIn('notifications', resp.data)

        self.assertTrue(resp.data['achievements']['new_species'])
        self.assertEqual(
            resp.data['achievements']['level_up'],
            {'old_level': 1, 'new_level': 2},
        )
        poster_ids = [p['poster_id'] for p in resp.data['achievements']['poster_updates']]
        self.assertIn('birds_pigeons', poster_ids)

        notif_types = {n['notification_type'] for n in resp.data['notifications']}
        self.assertIn(Notification.TYPE_NEW_SPECIES, notif_types)
        self.assertIn(Notification.TYPE_LEVEL_UP, notif_types)
        self.assertIn(Notification.TYPE_BADGE_UNLOCKED, notif_types)
        self.assertIn(Notification.TYPE_MILESTONE, notif_types)

        self.assertEqual(
            Notification.objects.filter(user=self.user, is_read=False).count(),
            len(resp.data['notifications']),
        )

    def test_quiz_completion_creates_level_up_and_quiz_notifications(self):
        # Put user right below level 2 (level_xp(2) = 70)
        self.profile.xp = 65
        self.profile.save()

        question = MultipleChoiceQuestion.objects.create(
            species=self.pigeon,
            question='What family does the Rock Dove belong to?',
            choices=['Columbidae', 'Corvidae', 'Strigidae', 'Anatidae'],
            correct_choice=0,
        )
        quiz = Quiz.objects.create(user=self.user)
        quiz.multiple_choice_questions.add(question)

        resp = self.client.patch(
            f'/api/university/quiz/{quiz.id}/',
            {
                'multiplechoiceuseranswer_set': [
                    {
                        'quiz': quiz.id,
                        'question': question.id,
                        'user_answer': 0,
                    }
                ]
            },
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('achievements', resp.data)
        self.assertEqual(
            resp.data['achievements']['level_up'],
            {'old_level': 1, 'new_level': 2},
        )
        self.assertIn('notifications', resp.data)
        notif_types = {n['notification_type'] for n in resp.data['notifications']}
        self.assertIn(Notification.TYPE_LEVEL_UP, notif_types)
        self.assertIn(Notification.TYPE_QUIZ_COMPLETED, notif_types)

    def test_french_naturalist_ranks_and_notifications(self):
        from notifications.ranks import NATURALIST_TITLES_FR, get_naturalist_title
        from notifications.services import (
            check_observation_milestones,
            notify_badge_unlocked,
            notify_quiz_completed,
        )
        from observation.models import SpeciesTranslation

        self.assertEqual(len(NATURALIST_TITLES_FR), 10)
        self.assertEqual(get_naturalist_title(0, language='fr'), 'Éclaireur')
        self.assertEqual(get_naturalist_title(1, language='fr'), 'Éclaireur')
        self.assertEqual(get_naturalist_title(2, language='fr'), 'Aide de terrain')
        self.assertEqual(get_naturalist_title(7, language='fr'), 'Maître de conférences')
        self.assertEqual(get_naturalist_title(10, language='fr'), 'Professeur émérite')
        self.assertEqual(get_naturalist_title(15, language='fr'), 'Professeur émérite')
        self.assertEqual(get_naturalist_title(1, language='en'), 'Scout')

        self.profile.language = 'fr'
        self.profile.save(update_fields=['language'])

        lvl_notif = notify_level_up(self.user, 1, 2)
        self.assertEqual(lvl_notif.title, 'Nouveau rang : Aide de terrain')
        self.assertIn('Éclaireur', lvl_notif.message)
        self.assertIn('Aide de terrain', lvl_notif.message)

        badge_notif = notify_badge_unlocked(
            user=self.user,
            poster_id='birds_pigeons',
            poster_name='Pigeons et tourterelles',
            old_level=None,
            new_level='Bronze',
            seen_count=1,
            total_count=3,
        )
        self.assertIn('badge débloqué', badge_notif.title)
        self.assertIn('bronze', badge_notif.message)

        SpeciesTranslation.objects.create(
            species=self.pigeon,
            language='fr',
            common_names=['Pigeon biset'],
        )
        bird_notif = notify_new_species(self.user, self.pigeon, rarity='Common')
        self.assertEqual(bird_notif.title, 'Nouvelle espèce : Pigeon biset')
        self.assertIn('un oiseau commun', bird_notif.message)

        daisy = Species.objects.create(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor='Bellis perennis',
            commonNames=['Common Daisy'],
            genus='Bellis',
            family='Asteraceae',
        )
        SpeciesTranslation.objects.create(
            species=daisy,
            language='fr',
            common_names=['Pâquerette'],
        )
        plant_notif = notify_new_species(self.user, daisy, rarity='Uncommon')
        self.assertEqual(plant_notif.title, 'Nouvelle espèce : Pâquerette')
        self.assertIn('une plante peu commune', plant_notif.message)
        self.assertIn("l'avez ajoutée", plant_notif.message)

        quiz = Quiz.objects.create(user=self.user)
        quiz_notif = notify_quiz_completed(self.user, quiz, xp_total=25, correct_count=4, total_count=5)
        self.assertEqual(quiz_notif.title, 'Examen terminé (4/5)')
        self.assertIn('+25 XP', quiz_notif.message)

        Observation.objects.create(
            user=self.user,
            species=self.pigeon,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=SimpleUploadedFile('p.jpg', b'img', content_type='image/jpeg'),
        )
        milestones = check_observation_milestones(self.user)
        self.assertEqual(len(milestones), 1)
        self.assertEqual(milestones[0].title, 'Palier atteint : Premier spécimen')
