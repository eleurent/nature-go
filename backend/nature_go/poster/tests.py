from io import BytesIO
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from observation.models import Observation, Species
from poster.posters import POSTERS

User = get_user_model()


class PosterAPITests(APITestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()

        self.user = User.objects.create_user(
            username='collector', password='StrongPassword123!'
        )
        self.client.force_authenticate(user=self.user)

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    def _make_png(self) -> bytes:
        buf = BytesIO()
        Image.new('RGB', (16, 16), color=(100, 150, 100)).save(buf, format='PNG')
        return buf.getvalue()

    def test_poster_detail_is_read_only_and_never_calls_llm_for_missing_size(self):
        # Columba livia is in 'birds_pigeons'
        pigeon = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Columba livia',
            commonNames=['Rock Dove'],
            genus='Columba',
            family='Columbidae',
            body_length_cm=None,
        )

        with patch('generation.species_data_generation.generate_bird_size') as mock_gen:
            resp = self.client.get('/api/poster/birds_pigeons/')

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        mock_gen.assert_not_called()
        pigeon.refresh_from_db()
        self.assertIsNone(pigeon.body_length_cm)

    def test_has_illustration_checks_species_illustration_fallback(self):
        pigeon = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Columba livia',
            commonNames=['Rock Dove'],
            genus='Columba',
            family='Columbidae',
        )
        pigeon.illustration.save('pigeon.png', ContentFile(self._make_png()), save=True)

        resp = self.client.get('/api/poster/birds_pigeons/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        entry = next(
            s for s in resp.data['species'] if s['scientific_name'] == 'Columba livia'
        )
        self.assertTrue(entry['has_illustration'])
        self.assertIsNotNone(entry['illustration_url'])

    def test_poster_list_and_detail_counts_consistent_with_extended_bonus_species(self):
        poster = POSTERS['birds_pigeons']
        core_names = poster['species']
        extended_names = poster.get('species_extended', [])
        self.assertTrue(extended_names)

        # Observe ALL core species + 1 extended bonus species
        for sci_name in list(core_names) + [extended_names[0]]:
            sp = Species.objects.create(
                type=Species.BIRD_TYPE,
                scientificNameWithoutAuthor=sci_name,
                commonNames=[sci_name],
                genus=sci_name.split()[0],
                family='Columbidae',
            )
            Observation.objects.create(
                user=self.user,
                species=sp,
                type=Species.BIRD_TYPE,
                organ='whole',
                image=SimpleUploadedFile('b.jpg', b'img', content_type='image/jpeg'),
            )

        list_resp = self.client.get('/api/poster/')
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        list_entry = next(p for p in list_resp.data if p['id'] == 'birds_pigeons')

        detail_resp = self.client.get('/api/poster/birds_pigeons/')
        self.assertEqual(detail_resp.status_code, status.HTTP_200_OK)

        expected_count = len(core_names) + 1
        self.assertEqual(list_entry['seen_count'], expected_count)
        self.assertEqual(list_entry['total_count'], expected_count)
        self.assertLessEqual(list_entry['seen_count'], list_entry['total_count'])
        self.assertEqual(detail_resp.data['seen_count'], list_entry['seen_count'])
        self.assertEqual(detail_resp.data['total_count'], list_entry['total_count'])
        self.assertEqual(detail_resp.data['level'], list_entry['level'])

    def test_unknown_poster_returns_404(self):
        resp = self.client.get('/api/poster/does_not_exist/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_pollinators_poster_title_and_list_type_isolation(self):
        self.assertEqual(POSTERS['insects_pollinators']['name'], 'Bees, Wasps & Hoverflies')

        # Create a plant with a bird poster's scientific name to ensure PosterListView isolates by type
        fake_plant = Species.objects.create(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor='Columba livia',
            commonNames=['Misclassified Plant'],
            genus='Columba',
            family='Testaceae',
        )
        Observation.objects.create(
            user=self.user,
            species=fake_plant,
            type=Species.PLANT_TYPE,
            organ='whole',
            image=SimpleUploadedFile('p.jpg', b'img', content_type='image/jpeg'),
        )

        list_resp = self.client.get('/api/poster/')
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        pigeons_entry = next(p for p in list_resp.data if p['id'] == 'birds_pigeons')
        self.assertEqual(pigeons_entry['seen_count'], 0)
        pollinators_entry = next(p for p in list_resp.data if p['id'] == 'insects_pollinators')
        self.assertEqual(pollinators_entry['name'], 'Bees, Wasps & Hoverflies')

    def test_all_posters_have_french_localization_and_localized_endpoints(self):
        from observation.models import SpeciesTranslation

        for poster_id, config in POSTERS.items():
            self.assertTrue(config.get('name_fr'), f'{poster_id} missing name_fr')
            self.assertTrue(config.get('description_fr'), f'{poster_id} missing description_fr')

        pigeon = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Columba livia',
            commonNames=['Rock Dove'],
            genus='Columba',
            family='Columbidae',
        )
        SpeciesTranslation.objects.create(
            species=pigeon,
            language='fr',
            common_names=['Pigeon biset'],
        )

        list_fr = self.client.get('/api/poster/', HTTP_ACCEPT_LANGUAGE='fr-FR,fr;q=0.9')
        self.assertEqual(list_fr.status_code, status.HTTP_200_OK)
        pigeons_fr = next(p for p in list_fr.data if p['id'] == 'birds_pigeons')
        self.assertEqual(pigeons_fr['name'], 'Pigeons et tourterelles')
        self.assertIn('Pigeons bisets', pigeons_fr['description'])

        detail_fr = self.client.get('/api/poster/birds_pigeons/?lang=fr')
        self.assertEqual(detail_fr.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_fr.data['poster_name'], 'Pigeons et tourterelles')
        self.assertIn('Pigeons bisets', detail_fr.data['poster_description'])
        entry = next(
            s for s in detail_fr.data['species'] if s['scientific_name'] == 'Columba livia'
        )
        self.assertEqual(entry['name'], 'Pigeon biset')

        # English stays untouched
        detail_en = self.client.get('/api/poster/birds_pigeons/?lang=en')
        self.assertEqual(detail_en.data['poster_name'], 'Pigeons')
        entry_en = next(
            s for s in detail_en.data['species'] if s['scientific_name'] == 'Columba livia'
        )
        self.assertEqual(entry_en['name'], 'Rock Dove')
