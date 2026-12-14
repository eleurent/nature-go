import base64
from io import BytesIO
import os
import tempfile
from unittest.mock import MagicMock, patch
import requests
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from identification.plantnet import plantnet_identify
from observation.models import IdentificationResponse, Observation, Species


User = get_user_model()


def _make_jpeg_bytes(size=(32, 32), exif=None) -> bytes:
    buf = BytesIO()
    img = Image.new('RGB', size, color=(40, 120, 60))
    save_kwargs = {'format': 'JPEG'}
    if exif is not None:
        save_kwargs['exif'] = exif
    img.save(buf, **save_kwargs)
    return buf.getvalue()


class SpeciesAndPlantNetTests(TestCase):
    def test_rarity_handles_zero_values(self):
        species = Species(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor='Bellis perennis',
            genus='Bellis',
            family='Asteraceae',
            rarity_gpt=0.0,
            occurences_cdf=0.0,
        )
        self.assertEqual(species.rarity, 'Common')

    def test_rarity_none_defaults_to_common_not_legendary(self):
        species = Species(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor='Hydrangea macrophylla',
            genus='Hydrangea',
            family='Hydrangeaceae',
            rarity_gpt=None,
            occurences_cdf=None,
        )
        self.assertEqual(species.rarity, 'Common')

    @patch('identification.plantnet.requests.post')
    def test_plantnet_404_returns_empty_identification_response(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 404
        http_err = requests.exceptions.HTTPError(response=mock_response)
        mock_response.raise_for_status.side_effect = http_err
        mock_post.return_value = mock_response

        with patch('builtins.open', MagicMock()):
            result = plantnet_identify('dummy.jpg', 'flower')

        self.assertIsInstance(result, IdentificationResponse)
        self.assertEqual(result.candidates, [])


class ObservationUpdateValidationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()
        self.user = User.objects.create_user(username='observer', password='StrongPassword123!')
        self.client.force_authenticate(user=self.user)
        self.species = Species.objects.create(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor='Bellis perennis',
            commonNames=['Common Daisy'],
            genus='Bellis',
            family='Asteraceae',
            rarity_gpt=1.0,
        )
        self.observation = Observation.objects.create(
            user=self.user,
            image=SimpleUploadedFile('test.jpg', _make_jpeg_bytes(), content_type='image/jpeg'),
            type=Species.PLANT_TYPE,
            organ='flower',
            identification_response={'results': []},
        )

    def tearDown(self):
        cache.clear()
        self._media_override.disable()
        self._tmp_media.cleanup()

    def test_out_of_range_candidate_index_returns_400(self):
        response = self.client.patch(
            f'/api/species/observation/{self.observation.id}/',
            {'species': 0},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_non_integer_candidate_index_returns_400(self):
        response = self.client.patch(
            f'/api/species/observation/{self.observation.id}/',
            {'species': 'abc'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_without_image_returns_400(self):
        response = self.client.post(
            '/api/species/observation/',
            {'type': Species.PLANT_TYPE, 'organ': 'flower'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('image', response.data)

    @patch('observation.views.plantnet.plantnet_identify')
    def test_cannot_mass_assign_xp_or_species_on_create_or_patch(self, mock_identify):
        mock_identify.return_value = IdentificationResponse(candidates=[], raw_response='{}')
        img_b64 = base64.b64encode(_make_jpeg_bytes()).decode('ascii')

        create_resp = self.client.post(
            '/api/species/observation/',
            {
                'image': img_b64,
                'type': Species.PLANT_TYPE,
                'organ': 'flower',
                'species': self.species.id,
                'xp': {'total': 999999},
            },
            format='json',
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        obs = Observation.objects.get(pk=create_resp.data['id'])
        self.assertIsNone(obs.species)
        self.assertEqual(obs.xp, {})

        patch_resp = self.client.patch(
            f'/api/species/observation/{obs.id}/',
            {'xp': {'total': 999999}},
            format='json',
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        obs.refresh_from_db()
        self.assertEqual(obs.xp, {})

    @patch('observation.views.plantnet.plantnet_identify')
    def test_upload_downscales_transposes_and_strips_exif(self, mock_identify):
        mock_identify.return_value = IdentificationResponse(candidates=[], raw_response='{}')
        # 2400x1200 image with EXIF Orientation=6 (90 deg CW -> transposed to 1200x2400 -> downscaled to 800x1600)
        exif = Image.Exif()
        exif[274] = 6  # Orientation
        exif[271] = 'SecretCameraMake'  # Make
        raw_bytes = _make_jpeg_bytes(size=(2400, 1200), exif=exif.tobytes())

        resp = self.client.post(
            '/api/species/observation/',
            {
                'image': base64.b64encode(raw_bytes).decode('ascii'),
                'type': Species.PLANT_TYPE,
                'organ': 'flower',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        obs = Observation.objects.get(pk=resp.data['id'])
        with Image.open(obs.image.path) as saved:
            self.assertEqual(saved.size, (800, 1600))
            self.assertEqual(len(saved.getexif()), 0)

    @patch('observation.views.plantnet.plantnet_identify', side_effect=RuntimeError('API down'))
    def test_create_failure_deletes_uploaded_image_file(self, _mock_identify):
        img_b64 = base64.b64encode(_make_jpeg_bytes()).decode('ascii')
        resp = self.client.post(
            '/api/species/observation/',
            {
                'image': img_b64,
                'type': Species.PLANT_TYPE,
                'organ': 'flower',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_502_BAD_GATEWAY)
        obs_dir = os.path.join(self._tmp_media.name, 'observation', 'image')
        if os.path.exists(obs_dir):
            # Only the setUp observation's image should remain
            self.assertEqual(len(os.listdir(obs_dir)), 1)

    def test_delete_observation_removes_image_file(self):
        image_path = self.observation.image.path
        self.assertTrue(os.path.exists(image_path))
        resp = self.client.delete(f'/api/species/observation/{self.observation.id}/delete/')
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(os.path.exists(image_path))

    def test_species_detail_requires_authentication(self):
        self.client.force_authenticate(user=None)
        resp = self.client.get(f'/api/species/{self.species.id}/')
        self.assertIn(resp.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_species_all_list_supports_lookup_filters(self):
        admin = User.objects.create_superuser(username='admin_obs', password='StrongPassword123!')
        self.client.force_authenticate(user=admin)
        resp = self.client.get("/api/species/all/?illustration__exact=''")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data), 1)
        self.assertEqual(resp.data[0]['id'], self.species.id)

    @patch('observation.views.generate_descriptions')
    def test_generate_description_does_not_save_when_already_populated(self, mock_gen):
        self.species.descriptions = ['Already present.']
        self.species.save(update_fields=['descriptions'])
        with patch.object(Species, 'save') as mock_save:
            resp = self.client.post(f'/api/species/{self.species.id}/generate_descriptions/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        mock_gen.assert_not_called()
        mock_save.assert_not_called()

    @patch('observation.views.gemini.gemini_identify_insect')
    @patch('observation.views.gemini.gemini_identify_few_shot')
    def test_create_preserves_client_datetime_and_passes_observed_at(
        self, mock_bird_id, mock_insect_id
    ):
        from datetime import datetime, timezone

        mock_bird_id.return_value = IdentificationResponse(candidates=[], raw_response='[]')
        mock_insect_id.return_value = IdentificationResponse(candidates=[], raw_response='[]')
        img_b64 = base64.b64encode(_make_jpeg_bytes()).decode('ascii')
        captured_iso = '2026-03-14T08:15:00Z'
        expected_dt = datetime(2026, 3, 14, 8, 15, 0, tzinfo=timezone.utc)

        bird_resp = self.client.post(
            '/api/species/observation/',
            {
                'image': img_b64,
                'type': Species.BIRD_TYPE,
                'organ': 'whole',
                'datetime': captured_iso,
            },
            format='json',
        )
        self.assertEqual(bird_resp.status_code, status.HTTP_201_CREATED)
        bird_obs = Observation.objects.get(pk=bird_resp.data['id'])
        self.assertEqual(bird_obs.datetime, expected_dt)
        self.assertEqual(mock_bird_id.call_args.kwargs['observed_at'], expected_dt)

        insect_resp = self.client.post(
            '/api/species/observation/',
            {
                'image': img_b64,
                'type': Species.INSECT_TYPE,
                'organ': 'whole',
                'datetime': captured_iso,
            },
            format='json',
        )
        self.assertEqual(insect_resp.status_code, status.HTTP_201_CREATED)
        insect_obs = Observation.objects.get(pk=insect_resp.data['id'])
        self.assertEqual(insect_obs.datetime, expected_dt)
        self.assertEqual(mock_insect_id.call_args.kwargs['observed_at'], expected_dt)
