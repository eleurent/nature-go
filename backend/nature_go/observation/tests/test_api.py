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
from observation.models import (
    IdentificationCandidate,
    IdentificationResponse,
    Observation,
    ObservationPhoto,
    RegionalRarity,
    Species,
    UserSpeciesIllustration,
)
from user_profile.models import Profile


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


class MultiPhotoObservationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()
        self.user = User.objects.create_user(username='multiphoto', password='StrongPassword123!')
        self.client.force_authenticate(user=self.user)
        self.plant = Species.objects.create(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor='Taraxacum officinale',
            commonNames=['Common Dandelion'],
            genus='Taraxacum',
            family='Asteraceae',
            rarity_gpt=1.0,
        )
        self.bird = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Erithacus rubecula',
            commonNames=['European Robin'],
            genus='Erithacus',
            family='Muscicapidae',
            rarity_gpt=1.5,
        )

    def tearDown(self):
        cache.clear()
        self._media_override.disable()
        self._tmp_media.cleanup()

    @patch('observation.views.plantnet.plantnet_identify')
    def test_create_multi_photo_multipart_files_sanitizes_and_passes_organs(self, mock_plantnet):
        mock_plantnet.return_value = IdentificationResponse(
            candidates=[IdentificationCandidate(species=self.plant, confidence=0.91)],
            raw_response='{}',
        )
        exif = Image.Exif()
        exif[274] = 6  # Orientation -> 90 deg CW
        exif[271] = 'CameraMake'
        oversized_extra = _make_jpeg_bytes(size=(2400, 1200), exif=exif.tobytes())

        resp = self.client.post(
            '/api/species/observation/',
            {
                'image': SimpleUploadedFile('primary.jpg', _make_jpeg_bytes(), content_type='image/jpeg'),
                'type': Species.PLANT_TYPE,
                'organ': 'flower',
                'extra_images': [
                    SimpleUploadedFile('leaf.jpg', oversized_extra, content_type='image/jpeg'),
                    SimpleUploadedFile('whole.jpg', _make_jpeg_bytes(), content_type='image/jpeg'),
                ],
                'extra_organs': ['leaf', 'auto'],
            },
            format='multipart',
        )

        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        obs = Observation.objects.get(pk=resp.data['id'])
        extra_photos = list(obs.extra_photos.all())
        self.assertEqual(len(extra_photos), 2)
        self.assertEqual([p.organ for p in extra_photos], ['leaf', 'whole'])

        # Verify EXIF stripped and downscaled on extra photo
        with Image.open(extra_photos[0].image.path) as saved_extra:
            self.assertEqual(saved_extra.size, (800, 1600))
            self.assertEqual(len(saved_extra.getexif()), 0)

        # Verify PlantNet received primary + extra (path, organ) pairs
        mock_plantnet.assert_called_once()
        call_kwargs = mock_plantnet.call_args.kwargs
        self.assertEqual(call_kwargs['image_path'], obs.image.path)
        self.assertEqual(call_kwargs['organ'], 'flower')
        self.assertEqual(
            call_kwargs['extra_images'],
            [(extra_photos[0].image.path, 'leaf'), (extra_photos[1].image.path, 'whole')],
        )

        # Verify serializer exposes extra_photos with absolute URLs
        self.assertEqual(len(resp.data['extra_photos']), 2)
        self.assertEqual(resp.data['extra_photos'][0]['organ'], 'leaf')
        self.assertEqual(resp.data['extra_photos'][1]['organ'], 'whole')
        self.assertTrue(resp.data['extra_photos'][0]['image'].startswith('http://'))
        self.assertTrue(resp.data['extra_photos'][1]['image'].startswith('http://'))

    @patch('observation.views.plantnet.plantnet_identify')
    def test_create_multi_photo_multipart_base64_and_json_organs_string(self, mock_plantnet):
        mock_plantnet.return_value = IdentificationResponse(candidates=[], raw_response='{}')
        img_b64 = base64.b64encode(_make_jpeg_bytes()).decode('ascii')
        data_url = f'data:image/jpeg;base64,{img_b64}'

        resp = self.client.post(
            '/api/species/observation/',
            {
                'image': img_b64,
                'type': Species.PLANT_TYPE,
                'organ': 'whole',
                'extra_images': [img_b64, data_url],
                'extra_organs': '["bark", "fruit"]',
            },
            format='multipart',
        )

        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        obs = Observation.objects.get(pk=resp.data['id'])
        extra_photos = list(obs.extra_photos.all())
        self.assertEqual(len(extra_photos), 2)
        self.assertEqual([p.organ for p in extra_photos], ['bark', 'fruit'])

    @patch('observation.views.gemini.gemini_identify_few_shot')
    def test_create_multi_photo_json_base64_for_bird(self, mock_bird_id):
        mock_bird_id.return_value = IdentificationResponse(
            candidates=[IdentificationCandidate(species=self.bird, confidence=0.88)],
            raw_response='[]',
        )
        img_b64 = base64.b64encode(_make_jpeg_bytes()).decode('ascii')

        resp = self.client.post(
            '/api/species/observation/',
            {
                'image': img_b64,
                'type': Species.BIRD_TYPE,
                'organ': 'whole',
                'extra_images': [img_b64, img_b64],
            },
            format='json',
        )

        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        obs = Observation.objects.get(pk=resp.data['id'])
        extra_photos = list(obs.extra_photos.all())
        self.assertEqual(len(extra_photos), 2)
        self.assertEqual([p.organ for p in extra_photos], ['whole', 'whole'])
        self.assertEqual(
            mock_bird_id.call_args.kwargs['extra_image_paths'],
            [p.image.path for p in extra_photos],
        )

    @patch('observation.views.plantnet.plantnet_identify')
    def test_create_rejects_more_than_4_extra_photos_without_leaking_files(self, mock_plantnet):
        img_b64 = base64.b64encode(_make_jpeg_bytes()).decode('ascii')
        resp = self.client.post(
            '/api/species/observation/',
            {
                'image': img_b64,
                'type': Species.PLANT_TYPE,
                'organ': 'whole',
                'extra_images': [img_b64] * 5,
            },
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('extra_images', resp.data)
        self.assertEqual(Observation.objects.count(), 0)
        self.assertEqual(ObservationPhoto.objects.count(), 0)
        mock_plantnet.assert_not_called()

    @patch('observation.views.plantnet.plantnet_identify', side_effect=RuntimeError('PlantNet down'))
    def test_create_failure_cleans_up_primary_and_extra_photo_files(self, _mock_plantnet):
        img_b64 = base64.b64encode(_make_jpeg_bytes()).decode('ascii')
        resp = self.client.post(
            '/api/species/observation/',
            {
                'image': img_b64,
                'type': Species.PLANT_TYPE,
                'organ': 'flower',
                'extra_images': [img_b64, img_b64],
                'extra_organs': ['leaf', 'bark'],
            },
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertEqual(Observation.objects.count(), 0)
        self.assertEqual(ObservationPhoto.objects.count(), 0)
        obs_dir = os.path.join(self._tmp_media.name, 'observation', 'image')
        if os.path.exists(obs_dir):
            self.assertEqual(os.listdir(obs_dir), [])

    @patch('observation.views.plantnet.plantnet_identify')
    def test_delete_observation_removes_primary_and_extra_photo_files(self, mock_plantnet):
        mock_plantnet.return_value = IdentificationResponse(candidates=[], raw_response='{}')
        img_b64 = base64.b64encode(_make_jpeg_bytes()).decode('ascii')
        create_resp = self.client.post(
            '/api/species/observation/',
            {
                'image': img_b64,
                'type': Species.PLANT_TYPE,
                'organ': 'flower',
                'extra_images': [img_b64, img_b64],
                'extra_organs': ['leaf', 'fruit'],
            },
            format='json',
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        obs = Observation.objects.get(pk=create_resp.data['id'])
        file_paths = [obs.image.path] + [p.image.path for p in obs.extra_photos.all()]
        for p in file_paths:
            self.assertTrue(os.path.exists(p))

        del_resp = self.client.delete(f'/api/species/observation/{obs.id}/delete/')
        self.assertEqual(del_resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(ObservationPhoto.objects.count(), 0)
        for p in file_paths:
            self.assertFalse(os.path.exists(p))


class ObservationCorrectAndSpeciesSearchTests(APITestCase):
    def setUp(self):
        cache.clear()
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()

        self.user = User.objects.create_user(username='owner', password='StrongPassword123!')
        self.other_user = User.objects.create_user(username='stranger', password='StrongPassword123!')
        self.client.force_authenticate(user=self.user)

        self.robin = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Erithacus rubecula',
            commonNames=['European Robin'],
            genus='Erithacus',
            family='Muscicapidae',
            rarity_gpt=1.5,
            number_of_occurrences=50000,
        )
        self.kingfisher = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Alcedo atthis',
            commonNames=['Common Kingfisher'],
            genus='Alcedo',
            family='Alcedinidae',
            rarity_gpt=3.2,
            number_of_occurrences=12000,
        )
        self.daisy = Species.objects.create(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor='Bellis perennis',
            commonNames=['Common Daisy'],
            genus='Bellis',
            family='Asteraceae',
            rarity_gpt=1.0,
            number_of_occurrences=90000,
        )
        self.butterfly = Species.objects.create(
            type=Species.INSECT_TYPE,
            scientificNameWithoutAuthor='Aglais io',
            commonNames=['European Peacock'],
            genus='Aglais',
            family='Nymphalidae',
            rarity_gpt=2.1,
            number_of_occurrences=30000,
        )

        self.profile, _ = Profile.objects.get_or_create(user=self.user)
        self.profile.xp = 250
        self.profile.save(update_fields=['xp'])

        from datetime import datetime, timezone
        self.captured_dt = datetime(2026, 5, 10, 9, 30, 0, tzinfo=timezone.utc)
        self.observation = Observation.objects.create(
            user=self.user,
            image=SimpleUploadedFile('bird.jpg', _make_jpeg_bytes(), content_type='image/jpeg'),
            type=Species.BIRD_TYPE,
            organ='whole',
            species=self.robin,
            location={'latitude': 48.8566, 'longitude': 2.3522},
            datetime=self.captured_dt,
            xp={'total': 100, 'new_species': 100},
            rarity='Common',
            rarity_reason='Widespread garden bird.',
            identification_response={
                'results': [
                    {'confidence': 0.72, 'species': {'id': self.robin.id}},
                    {'confidence': 0.24, 'species': {'id': self.kingfisher.id}},
                ],
                'raw_response': '[]',
            },
        )
        self.extra_photo = ObservationPhoto.objects.create(
            observation=self.observation,
            image=SimpleUploadedFile('angle2.jpg', _make_jpeg_bytes(), content_type='image/jpeg'),
            organ='whole',
        )

    def tearDown(self):
        cache.clear()
        self._media_override.disable()
        self._tmp_media.cleanup()

    @patch('observation.views.gemini.gemini_identify_insect')
    def test_correct_reidentify_uses_stored_photos_and_metadata_without_changing_species(
        self, mock_insect_id
    ):
        mock_insect_id.return_value = IdentificationResponse(
            candidates=[IdentificationCandidate(species=self.butterfly, confidence=0.95)],
            raw_response='[{"scientificName": "Aglais io"}]',
        )

        resp = self.client.post(
            f'/api/species/observation/{self.observation.id}/correct/',
            {'reidentify': True, 'type': Species.INSECT_TYPE},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        # Gemini received original image + extra photo + location + datetime
        mock_insect_id.assert_called_once()
        kwargs = mock_insect_id.call_args.kwargs
        self.assertEqual(kwargs['image_path'], self.observation.image.path)
        self.assertEqual(kwargs['extra_image_paths'], [self.extra_photo.image.path])
        self.assertEqual(kwargs['location'], {'latitude': 48.8566, 'longitude': 2.3522})
        self.assertEqual(kwargs['observed_at'], self.captured_dt)

        # Species & XP remain untouched; type & identification_response updated
        self.observation.refresh_from_db()
        self.assertEqual(self.observation.species_id, self.robin.id)
        self.assertEqual(self.observation.type, Species.INSECT_TYPE)
        self.assertEqual(self.observation.xp, {'total': 100, 'new_species': 100})
        self.assertEqual(
            resp.data['identification_response']['results'][0]['species']['id'],
            self.butterfly.id,
        )
        self.assertEqual(len(resp.data['extra_photos']), 1)

    @patch('observation.views.rate_observation_rarity')
    @patch('observation.views.xp_gained.send')
    def test_correct_assign_by_candidate_index_recomputes_rarity_without_double_xp(
        self, mock_xp_signal, mock_rate_rarity
    ):
        def fake_rate(obs):
            rr = RegionalRarity.objects.create(
                species=obs.species,
                region_key='48N_2E',
                season='spring',
                local_scarcity=3.4,
                encounter_difficulty=3.2,
                charisma=4.5,
                is_vagrant=False,
                rarity='Rare',
                reason='Localized riverside specialist.',
            )
            obs.rarity = 'Rare'
            obs.rarity_reason = rr.reason
            obs.regional_rarity = rr
            obs.save(update_fields=['rarity', 'rarity_reason', 'regional_rarity'])
            return obs.rarity

        mock_rate_rarity.side_effect = fake_rate
        orig_image_name = self.observation.image.name

        resp = self.client.post(
            f'/api/species/observation/{self.observation.id}/correct/',
            {'candidate_index': 1},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        mock_xp_signal.assert_not_called()
        mock_rate_rarity.assert_called_once()

        self.observation.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(self.observation.species_id, self.kingfisher.id)
        self.assertEqual(self.observation.image.name, orig_image_name)
        self.assertEqual(self.observation.datetime, self.captured_dt)
        self.assertEqual(self.observation.location, {'latitude': 48.8566, 'longitude': 2.3522})
        self.assertEqual(self.observation.xp, {'total': 100, 'new_species': 100})
        self.assertEqual(self.profile.xp, 250)
        self.assertEqual(self.observation.rarity, 'Rare')
        self.assertEqual(resp.data['rarity'], 'Rare')
        self.assertEqual(resp.data['rarity_reason'], 'Localized riverside specialist.')
        self.assertEqual(len(resp.data['extra_photos']), 1)

    @patch('observation.views.rate_observation_rarity')
    def test_correct_assign_by_species_id_cleans_up_anchored_old_user_illustration(
        self, mock_rate_rarity
    ):
        mock_rate_rarity.return_value = 'Common'

        # Create a second observation of robin + a sketch anchored specifically to self.observation
        other_robin_obs = Observation.objects.create(
            user=self.user,
            image=SimpleUploadedFile('robin2.jpg', _make_jpeg_bytes(), content_type='image/jpeg'),
            type=Species.BIRD_TYPE,
            organ='whole',
            species=self.robin,
        )
        anchored_sketch = UserSpeciesIllustration.objects.create(
            user=self.user,
            species=self.robin,
            source_observation=self.observation,
            illustration=SimpleUploadedFile('sketch.png', _make_jpeg_bytes(), content_type='image/jpeg'),
        )
        sketch_path = anchored_sketch.illustration.path
        self.assertTrue(os.path.exists(sketch_path))

        # Reassign self.observation to a plant (daisy) by species_id
        resp = self.client.post(
            f'/api/species/observation/{self.observation.id}/correct/',
            {'species_id': self.daisy.id},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.observation.refresh_from_db()
        self.assertEqual(self.observation.species_id, self.daisy.id)
        self.assertEqual(self.observation.type, Species.PLANT_TYPE)
        self.assertFalse(
            UserSpeciesIllustration.objects.filter(pk=anchored_sketch.pk).exists()
        )
        self.assertFalse(os.path.exists(sketch_path))
        self.assertTrue(Observation.objects.filter(pk=other_robin_obs.pk).exists())

    @patch('observation.views.rate_observation_rarity')
    def test_correct_assign_preserves_old_sketch_anchored_to_another_observation(
        self, mock_rate_rarity
    ):
        mock_rate_rarity.return_value = 'Common'
        other_robin_obs = Observation.objects.create(
            user=self.user,
            image=SimpleUploadedFile('robin2.jpg', _make_jpeg_bytes(), content_type='image/jpeg'),
            type=Species.BIRD_TYPE,
            organ='whole',
            species=self.robin,
        )
        other_sketch = UserSpeciesIllustration.objects.create(
            user=self.user,
            species=self.robin,
            source_observation=other_robin_obs,
            illustration=SimpleUploadedFile('other_sketch.png', _make_jpeg_bytes(), content_type='image/jpeg'),
        )

        resp = self.client.post(
            f'/api/species/observation/{self.observation.id}/correct/',
            {'species_id': self.kingfisher.id},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(
            UserSpeciesIllustration.objects.filter(pk=other_sketch.pk).exists()
        )

    def test_correct_owner_isolation_and_validation(self):
        # Other user cannot access or mutate owner's observation
        self.client.force_authenticate(user=self.other_user)
        resp_other = self.client.post(
            f'/api/species/observation/{self.observation.id}/correct/',
            {'species_id': self.kingfisher.id},
            format='json',
        )
        self.assertEqual(resp_other.status_code, status.HTTP_404_NOT_FOUND)

        # Unauthenticated rejected
        self.client.force_authenticate(user=None)
        resp_anon = self.client.post(
            f'/api/species/observation/{self.observation.id}/correct/',
            {'species_id': self.kingfisher.id},
            format='json',
        )
        self.assertIn(
            resp_anon.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

        # Validation errors for owner
        self.client.force_authenticate(user=self.user)
        self.assertEqual(
            self.client.post(
                f'/api/species/observation/{self.observation.id}/correct/',
                {},
                format='json',
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.post(
                f'/api/species/observation/{self.observation.id}/correct/',
                {'candidate_index': 0, 'species_id': self.kingfisher.id},
                format='json',
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.post(
                f'/api/species/observation/{self.observation.id}/correct/',
                {'candidate_index': 99},
                format='json',
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.post(
                f'/api/species/observation/{self.observation.id}/correct/',
                {'species_id': 999999},
                format='json',
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    @patch('observation.views.rate_observation_rarity', return_value='Common')
    @patch('observation.views.gemini.gemini_identify_few_shot')
    def test_correct_throttles_only_reidentify_not_assign(
        self, mock_bird_id, _mock_rate
    ):
        from rest_framework.throttling import ScopedRateThrottle

        mock_bird_id.return_value = IdentificationResponse(candidates=[], raw_response='[]')

        with (
            patch.object(ScopedRateThrottle, 'allow_request', return_value=False) as mock_allow,
            patch.object(ScopedRateThrottle, 'wait', return_value=60),
        ):
            # Assign species should NOT invoke ai_generation throttle
            assign_resp = self.client.post(
                f'/api/species/observation/{self.observation.id}/correct/',
                {'species_id': self.kingfisher.id},
                format='json',
            )
            self.assertEqual(assign_resp.status_code, status.HTTP_200_OK)
            mock_allow.assert_not_called()

            # Re-identify MUST invoke ai_generation throttle
            reid_resp = self.client.post(
                f'/api/species/observation/{self.observation.id}/correct/',
                {'reidentify': True},
                format='json',
            )
            self.assertEqual(reid_resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            mock_allow.assert_called_once()

    def test_species_search_filters_ranks_and_caps_at_20(self):
        # Unauthenticated blocked
        self.client.force_authenticate(user=None)
        anon_resp = self.client.get('/api/species/search/?q=robin')
        self.assertIn(
            anon_resp.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

        self.client.force_authenticate(user=self.user)
        # Empty query -> []
        empty_resp = self.client.get('/api/species/search/?q=')
        self.assertEqual(empty_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(empty_resp.data, [])

        # Invalid type -> 400
        bad_type_resp = self.client.get('/api/species/search/?q=robin&type=reptile')
        self.assertEqual(bad_type_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Prefix & common name ranking
        no_common = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Robinella obscure',
            commonNames=[],
            genus='Robinella',
            family='Testidae',
            number_of_occurrences=100,
        )
        prefix_bird = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Turdus migratorius',
            commonNames=['Robin, American'],
            genus='Turdus',
            family='Turdidae',
            number_of_occurrences=80000,
            illustration=SimpleUploadedFile('illus.jpg', _make_jpeg_bytes(), content_type='image/jpeg'),
        )

        resp = self.client.get('/api/species/search/?q=robin&type=bird')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        ids = [item['id'] for item in resp.data]
        # Prefix common name match comes first, then scientific prefix (no common name) or common substring
        self.assertEqual(ids[0], prefix_bird.id)
        self.assertIn(self.robin.id, ids)
        self.assertIn(no_common.id, ids)
        self.assertNotIn(self.daisy.id, ids)
        self.assertEqual(
            set(resp.data[0].keys()),
            {'id', 'commonNames', 'scientificNameWithoutAuthor', 'type', 'illustration_url'},
        )
        self.assertTrue(resp.data[0]['illustration_url'].startswith('http://'))
        robin_item = next(item for item in resp.data if item['id'] == self.robin.id)
        self.assertIsNone(robin_item['illustration_url'])

        # Cap at 20 results
        bulk_species = [
            Species(
                type=Species.PLANT_TYPE,
                scientificNameWithoutAuthor=f'Testplantus cap{i}',
                commonNames=[f'Capflower {i}'],
                genus='Testplantus',
                family='Testaceae',
                number_of_occurrences=i,
            )
            for i in range(25)
        ]
        Species.objects.bulk_create(bulk_species)
        cap_resp = self.client.get('/api/species/search/?q=Capflower&type=plant')
        self.assertEqual(cap_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(cap_resp.data), 20)
