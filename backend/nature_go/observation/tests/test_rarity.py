from datetime import datetime, timezone
from io import StringIO
import json
import tempfile
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from generation.rarity_generation import (
    bucket_location,
    compute_rarity_tier,
    get_or_create_regional_rarity,
    get_season,
    parse_rarity_response,
    rate_observation_rarity,
)
from observation.models import (
    Observation,
    RARITY_COMMON,
    RARITY_LEGENDARY,
    RARITY_RARE,
    RARITY_UNCOMMON,
    RegionalRarity,
    Species,
)
from user_profile.models import compute_observation_xp

User = get_user_model()


class RarityScoringLogicTests(TestCase):
    def test_species_baseline_bird_vs_plant_scales(self):
        bird_common = Species(type=Species.BIRD_TYPE, scientificNameWithoutAuthor='Passer domesticus', rarity_gpt=1.0)
        bird_uncommon = Species(type=Species.BIRD_TYPE, scientificNameWithoutAuthor='Picus viridis', rarity_gpt=2.2)
        bird_rare = Species(type=Species.BIRD_TYPE, scientificNameWithoutAuthor='Coccothraustes coccothraustes', rarity_gpt=3.2)
        bird_legendary = Species(type=Species.BIRD_TYPE, scientificNameWithoutAuthor='Gypaetus barbatus', rarity_gpt=4.8)
        self.assertEqual(bird_common.rarity, RARITY_COMMON)
        self.assertEqual(bird_uncommon.rarity, RARITY_UNCOMMON)
        self.assertEqual(bird_rare.rarity, RARITY_RARE)
        self.assertEqual(bird_legendary.rarity, RARITY_LEGENDARY)

        plant_missing = Species(type=Species.PLANT_TYPE, scientificNameWithoutAuthor='Unseeded plantus', rarity_gpt=None)
        self.assertEqual(plant_missing.rarity, RARITY_COMMON)

        insect_common = Species(type=Species.INSECT_TYPE, scientificNameWithoutAuthor='Coccinella septempunctata', rarity_gpt=2.6)
        insect_uncommon = Species(type=Species.INSECT_TYPE, scientificNameWithoutAuthor='Argynnis paphia', rarity_gpt=3.3)
        insect_rare = Species(type=Species.INSECT_TYPE, scientificNameWithoutAuthor='Mantis religiosa', rarity_gpt=3.4)
        insect_rare_edge = Species(type=Species.INSECT_TYPE, scientificNameWithoutAuthor='Lucanus cervus', rarity_gpt=4.2)
        insect_legendary = Species(type=Species.INSECT_TYPE, scientificNameWithoutAuthor='Parnassius apollo', rarity_gpt=4.3)
        self.assertEqual(insect_common.rarity, RARITY_COMMON)
        self.assertEqual(insect_uncommon.rarity, RARITY_UNCOMMON)
        self.assertEqual(insect_rare.rarity, RARITY_RARE)
        self.assertEqual(insect_rare_edge.rarity, RARITY_RARE)
        self.assertEqual(insect_legendary.rarity, RARITY_LEGENDARY)

    def test_bucket_location_and_season(self):
        key, coords = bucket_location({'latitude': 48.8566, 'longitude': 2.3522})
        self.assertEqual(key, '48N_2E')
        self.assertEqual(coords, (48, 2))

        key_sw, coords_sw = bucket_location({'latitude': -33.8688, 'longitude': -70.6693})
        self.assertEqual(key_sw, '34S_70W')
        self.assertEqual(coords_sw, (-34, -70))

        self.assertEqual(bucket_location(None), ('global', None))
        self.assertEqual(bucket_location({}), ('global', None))
        self.assertEqual(bucket_location({'latitude': 'bad', 'longitude': 2}), ('global', None))

        july = datetime(2026, 7, 15, tzinfo=timezone.utc)
        self.assertEqual(get_season(july, latitude=48.0), 'summer')
        self.assertEqual(get_season(july, latitude=-34.0), 'winter')
        self.assertEqual(get_season(None, latitude=48.0), 'any')

    def test_compute_rarity_tier_examples(self):
        # House sparrow
        self.assertEqual(compute_rarity_tier(1, 1, 1), RARITY_COMMON)
        # European robin
        self.assertEqual(compute_rarity_tier(1, 1.5, 3), RARITY_COMMON)
        # Grey heron (common/widespread bird with cool factor)
        self.assertEqual(compute_rarity_tier(1.5, 2, 4), RARITY_UNCOMMON)
        self.assertEqual(compute_rarity_tier(2, 2, 4), RARITY_UNCOMMON)
        # Kingfisher / Barn Owl
        self.assertEqual(compute_rarity_tier(2, 4, 5), RARITY_RARE)
        self.assertEqual(compute_rarity_tier(2, 5, 5), RARITY_RARE)
        # Widespread ultra-charismatic species cannot reach Legendary without scarcity
        self.assertEqual(compute_rarity_tier(2, 5, 5, is_vagrant=False), RARITY_RARE)
        self.assertEqual(compute_rarity_tier(3.0, 3.5, 5.0, is_vagrant=False), RARITY_RARE)
        # Scarce iconic showstoppers (e.g. Golden Eagle, Hoopoe in northern France)
        self.assertEqual(compute_rarity_tier(3.5, 3.0, 5.0, is_vagrant=False), RARITY_LEGENDARY)
        # Bearded Vulture
        self.assertEqual(compute_rarity_tier(5, 4, 5, is_vagrant=False), RARITY_LEGENDARY)
        # American Robin in Europe (vagrant)
        self.assertEqual(compute_rarity_tier(5, 5, 2, is_vagrant=True), RARITY_LEGENDARY)

    def test_parse_rarity_response_handles_fences_and_invalid(self):
        fenced = '```json\n{"local_scarcity": 2, "encounter_difficulty": 3, "charisma": 4, "is_vagrant": false, "reason": "Stately heron."}\n```'
        parsed = parse_rarity_response(fenced)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed['rarity'], RARITY_UNCOMMON)
        self.assertEqual(parsed['reason'], 'Stately heron.')

        self.assertIsNone(parse_rarity_response('not json'))
        self.assertIsNone(parse_rarity_response('{"local_scarcity": 2}'))
        # NaN / Inf / booleans must be rejected before clamping
        self.assertIsNone(parse_rarity_response('{"local_scarcity": "NaN", "encounter_difficulty": 2, "charisma": 2}'))
        self.assertIsNone(parse_rarity_response('{"local_scarcity": "Infinity", "encounter_difficulty": 2, "charisma": 2}'))
        self.assertIsNone(parse_rarity_response('{"local_scarcity": "-Infinity", "encounter_difficulty": 2, "charisma": 2}'))
        self.assertIsNone(parse_rarity_response('{"local_scarcity": true, "encounter_difficulty": 2, "charisma": 2}'))


class RegionalRarityCacheAndObservationTests(TestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()
        self.user = User.objects.create_user(username='birder', password='StrongPassword123!')
        self.robin = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Turdus migratorius',
            commonNames=['American Robin'],
            genus='Turdus',
            family='Turdidae',
            rarity_gpt=1.0,
        )

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    def test_equatorial_southern_hemisphere_uses_raw_latitude_for_season(self):
        payload = json.dumps({
            'local_scarcity': 3,
            'encounter_difficulty': 2,
            'charisma': 3,
            'is_vagrant': False,
            'reason': 'Southern hemisphere winter visitor.',
        })
        mock_llm = MagicMock(return_value=payload)
        # -0.4 deg buckets to 0N_78W, but raw latitude is negative -> July is winter
        rr = get_or_create_regional_rarity(
            self.robin,
            location={'latitude': -0.4, 'longitude': -78.5},
            dt=datetime(2026, 7, 15, tzinfo=timezone.utc),
            generate_text_fn=mock_llm,
        )
        self.assertIsNotNone(rr)
        self.assertEqual(rr.season, 'winter')

    def test_regional_caching_reuses_same_bucket_and_separates_regions(self):
        paris_payload = json.dumps({
            'local_scarcity': 5,
            'encounter_difficulty': 5,
            'charisma': 2.5,
            'is_vagrant': True,
            'reason': 'Extraordinary North American vagrant in Europe.',
        })
        boston_payload = json.dumps({
            'local_scarcity': 1,
            'encounter_difficulty': 1,
            'charisma': 2,
            'is_vagrant': False,
            'reason': 'Ubiquitous across North American lawns.',
        })
        mock_llm = MagicMock(side_effect=[paris_payload, boston_payload])

        dt = datetime(2026, 4, 10, tzinfo=timezone.utc)
        rr1 = get_or_create_regional_rarity(
            self.robin,
            location={'latitude': 48.85, 'longitude': 2.35},
            dt=dt,
            generate_text_fn=mock_llm,
        )
        # Second call in same 2-degree bucket & season should hit cache
        rr2 = get_or_create_regional_rarity(
            self.robin,
            location={'latitude': 48.2, 'longitude': 2.1},
            dt=dt,
            generate_text_fn=mock_llm,
        )
        self.assertEqual(rr1.id, rr2.id)
        self.assertEqual(rr1.rarity, RARITY_LEGENDARY)
        self.assertTrue(rr1.is_vagrant)
        self.assertEqual(mock_llm.call_count, 1)

        # Call in Boston should miss cache and get Common
        rr3 = get_or_create_regional_rarity(
            self.robin,
            location={'latitude': 42.36, 'longitude': -71.06},
            dt=dt,
            generate_text_fn=mock_llm,
        )
        self.assertEqual(rr3.rarity, RARITY_COMMON)
        self.assertFalse(rr3.is_vagrant)
        self.assertEqual(mock_llm.call_count, 2)

    def test_rate_observation_rarity_fallback_on_llm_error(self):
        obs = Observation.objects.create(
            user=self.user,
            species=self.robin,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=SimpleUploadedFile('robin.jpg', b'img', content_type='image/jpeg'),
            location={'latitude': 48.85, 'longitude': 2.35},
        )
        failing_llm = MagicMock(side_effect=RuntimeError('API down'))
        tier = rate_observation_rarity(obs, generate_text_fn=failing_llm)
        self.assertEqual(tier, RARITY_COMMON)
        obs.refresh_from_db()
        self.assertEqual(obs.rarity, RARITY_COMMON)
        self.assertIsNone(obs.regional_rarity)

    def test_xp_uses_observation_rarity_over_species_baseline(self):
        obs = Observation.objects.create(
            user=self.user,
            species=self.robin,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=SimpleUploadedFile('robin.jpg', b'img', content_type='image/jpeg'),
            rarity=RARITY_LEGENDARY,
        )
        xp = compute_observation_xp(obs)
        # 40 (Legendary) + 50 (New) = 90
        self.assertEqual(xp['total'], 90)
        self.assertEqual(xp['breakdown'][0], {'value': 40, 'reason': {'Rarity': 'Legendary'}})


class ContextRarityAPITests(APITestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()
        self.user = User.objects.create_user(username='naturalist', password='StrongPassword123!')
        self.client.force_authenticate(user=self.user)
        self.heron = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Ardea cinerea',
            commonNames=['Grey Heron'],
            genus='Ardea',
            family='Ardeidae',
            rarity_gpt=1.0,
        )

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    @patch('observation.views.rate_observation_rarity')
    def test_observation_update_rates_rarity_and_returns_reason(self, mock_rate):
        def _apply_rarity(obs):
            rr = RegionalRarity.objects.create(
                species=obs.species,
                region_key='48N_2E',
                season='spring',
                local_scarcity=5.0,
                encounter_difficulty=4.0,
                charisma=4.0,
                is_vagrant=True,
                rarity=RARITY_UNCOMMON,
                reason='A stately wetland hunter always rewarding to photograph.',
            )
            obs.rarity = RARITY_UNCOMMON
            obs.rarity_reason = rr.reason
            obs.regional_rarity = rr
            obs.save(update_fields=['rarity', 'rarity_reason', 'regional_rarity'])
            return obs.rarity

        mock_rate.side_effect = _apply_rarity

        other_bird = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Passer domesticus',
            commonNames=['House Sparrow'],
            genus='Passer',
            family='Passeridae',
            rarity_gpt=1.0,
        )

        obs = Observation.objects.create(
            user=self.user,
            image=SimpleUploadedFile('heron.jpg', b'img', content_type='image/jpeg'),
            type=Species.BIRD_TYPE,
            organ='whole',
            location={'latitude': 48.85, 'longitude': 2.35},
            identification_response={
                'results': [
                    {'species': {'id': self.heron.id}, 'confidence': 0.98},
                    {'species': {'id': other_bird.id}, 'confidence': 0.02},
                ]
            },
        )

        resp = self.client.patch(
            f'/api/species/observation/{obs.id}/',
            {'species': 0},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['rarity'], RARITY_UNCOMMON)
        self.assertEqual(
            resp.data['rarity_reason'],
            'A stately wetland hunter always rewarding to photograph.',
        )
        self.assertEqual(resp.data['achievements']['species_rarity'], RARITY_UNCOMMON)
        self.assertTrue(resp.data['achievements']['species_is_vagrant'])
        self.assertEqual(
            resp.data['achievements']['species_rarity_reason'],
            'A stately wetland hunter always rewarding to photograph.',
        )
        # 10 (Uncommon) + 50 (New) = 60
        self.assertEqual(resp.data['xp']['total'], 60)

        # Attempting to re-confirm with a different species once XP is awarded must fail with 400
        reconfirm_diff = self.client.patch(
            f'/api/species/observation/{obs.id}/',
            {'species': 1},
            format='json',
        )
        self.assertEqual(reconfirm_diff.status_code, status.HTTP_400_BAD_REQUEST)
        obs.refresh_from_db()
        self.assertEqual(obs.species_id, self.heron.id)

        # Idempotent re-confirm with the same species returns 200 without re-rating
        mock_rate.reset_mock()
        reconfirm_same = self.client.patch(
            f'/api/species/observation/{obs.id}/',
            {'species': 0},
            format='json',
        )
        self.assertEqual(reconfirm_same.status_code, status.HTTP_200_OK)
        mock_rate.assert_not_called()

    def test_species_endpoints_reflect_best_user_observation_rarity(self):
        Observation.objects.create(
            user=self.user,
            species=self.heron,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=SimpleUploadedFile('heron1.jpg', b'img', content_type='image/jpeg'),
            rarity=RARITY_COMMON,
            rarity_reason='Common sighting.',
        )
        Observation.objects.create(
            user=self.user,
            species=self.heron,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=SimpleUploadedFile('heron2.jpg', b'img', content_type='image/jpeg'),
            rarity=RARITY_RARE,
            rarity_reason='Rare seasonal sighting!',
        )

        list_resp = self.client.get('/api/species/bird/')
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(list_resp.data[0]['rarity'], RARITY_RARE)

        detail_resp = self.client.get(f'/api/species/{self.heron.id}/')
        self.assertEqual(detail_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_resp.data['rarity'], RARITY_RARE)
        self.assertEqual(detail_resp.data['rarity_reason'], 'Rare seasonal sighting!')


class BackfillObservationRaritiesCommandTests(TestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()
        self.user = User.objects.create_user(username='backfiller', password='StrongPassword123!')
        self.sparrow = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Passer domesticus',
            commonNames=['House Sparrow'],
            genus='Passer',
            family='Passeridae',
            rarity_gpt=1.0,
        )
        dt = datetime(2026, 5, 1, tzinfo=timezone.utc)
        self.obs1 = Observation.objects.create(
            user=self.user,
            species=self.sparrow,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=SimpleUploadedFile('s1.jpg', b'img', content_type='image/jpeg'),
            location={'latitude': 48.85, 'longitude': 2.35},
            datetime=dt,
        )
        self.obs2 = Observation.objects.create(
            user=self.user,
            species=self.sparrow,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=SimpleUploadedFile('s2.jpg', b'img', content_type='image/jpeg'),
            location={'latitude': 48.7, 'longitude': 2.1},
            datetime=dt,
        )

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    def test_requires_selector(self):
        with self.assertRaises(CommandError):
            call_command('backfill_observation_rarities')

    @patch('observation.management.commands.backfill_observation_rarities.get_or_create_regional_rarity')
    def test_backfill_deduplicates_buckets_and_updates_observations(self, mock_get_rr):
        rr = RegionalRarity.objects.create(
            species=self.sparrow,
            region_key='48N_2E',
            season='spring',
            local_scarcity=1.0,
            encounter_difficulty=1.0,
            charisma=1.0,
            is_vagrant=False,
            rarity=RARITY_COMMON,
            reason='Everyday urban companion.',
        )
        mock_get_rr.return_value = rr

        out = StringIO()
        call_command('backfill_observation_rarities', '--user', 'backfiller', stdout=out)

        # Both observations fall in the same (sparrow, 48N_2E, spring) bucket -> 1 call
        self.assertEqual(mock_get_rr.call_count, 1)
        self.obs1.refresh_from_db()
        self.obs2.refresh_from_db()
        self.assertEqual(self.obs1.rarity, RARITY_COMMON)
        self.assertEqual(self.obs2.rarity_reason, 'Everyday urban companion.')
        self.assertEqual(self.obs1.regional_rarity_id, rr.id)

    def test_recompute_only_updates_tier_from_stored_subscores(self):
        rr = RegionalRarity.objects.create(
            species=self.sparrow,
            region_key='48N_2E',
            season='spring',
            local_scarcity=2.0,
            encounter_difficulty=2.0,
            charisma=4.0,
            is_vagrant=False,
            rarity=RARITY_COMMON,  # Stale tier; subscores compute to Uncommon (2.5)
            reason='Stately heron.',
        )
        self.obs1.regional_rarity = rr
        self.obs1.rarity = RARITY_COMMON
        self.obs1.save(update_fields=['regional_rarity', 'rarity'])

        out = StringIO()
        call_command('backfill_observation_rarities', '--recompute-only', stdout=out)

        rr.refresh_from_db()
        self.obs1.refresh_from_db()
        self.assertEqual(rr.rarity, RARITY_UNCOMMON)
        self.assertEqual(self.obs1.rarity, RARITY_UNCOMMON)

    def test_recompute_only_respects_user_flag(self):
        other_user = User.objects.create_user(username='other_user', password='StrongPassword123!')
        other_bird = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Erithacus rubecula',
            commonNames=['European Robin'],
            genus='Erithacus',
            family='Muscicapidae',
        )
        rr_backfiller = RegionalRarity.objects.create(
            species=self.sparrow,
            region_key='48N_2E',
            season='spring',
            local_scarcity=2.0,
            encounter_difficulty=2.0,
            charisma=4.0,
            is_vagrant=False,
            rarity=RARITY_COMMON,
            reason='Backfiller record.',
        )
        rr_other = RegionalRarity.objects.create(
            species=other_bird,
            region_key='48N_2E',
            season='spring',
            local_scarcity=2.0,
            encounter_difficulty=2.0,
            charisma=4.0,
            is_vagrant=False,
            rarity=RARITY_COMMON,
            reason='Other record.',
        )
        self.obs1.regional_rarity = rr_backfiller
        self.obs1.rarity = RARITY_COMMON
        self.obs1.save(update_fields=['regional_rarity', 'rarity'])

        other_obs = Observation.objects.create(
            user=other_user,
            species=other_bird,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=SimpleUploadedFile('o1.jpg', b'img', content_type='image/jpeg'),
            regional_rarity=rr_other,
            rarity=RARITY_COMMON,
        )

        out = StringIO()
        call_command(
            'backfill_observation_rarities',
            '--recompute-only',
            '--user',
            'backfiller',
            stdout=out,
        )

        rr_backfiller.refresh_from_db()
        self.obs1.refresh_from_db()
        rr_other.refresh_from_db()
        other_obs.refresh_from_db()
        self.assertEqual(rr_backfiller.rarity, RARITY_UNCOMMON)
        self.assertEqual(self.obs1.rarity, RARITY_UNCOMMON)
        self.assertEqual(rr_other.rarity, RARITY_COMMON)
        self.assertEqual(other_obs.rarity, RARITY_COMMON)

    @patch('observation.management.commands.backfill_observation_rarities.fetch_rarity_scores')
    def test_workers_catches_per_future_exceptions_and_persists_completed_buckets(
        self, mock_fetch
    ):
        eagle = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Aquila chrysaetos',
            commonNames=['Golden Eagle'],
            genus='Aquila',
            family='Accipitridae',
        )
        obs_eagle = Observation.objects.create(
            user=self.user,
            species=eagle,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=SimpleUploadedFile('eagle.jpg', b'img', content_type='image/jpeg'),
            location={'latitude': 46.0, 'longitude': 7.0},
            datetime=datetime(2026, 7, 1, tzinfo=timezone.utc),
        )

        def fake_fetch(prompt, generate_text_fn=None, label=''):
            if 'Aquila chrysaetos' in prompt:
                raise RuntimeError('Simulated Gemini crash')
            return {
                'local_scarcity': 1.0,
                'encounter_difficulty': 1.0,
                'charisma': 1.0,
                'is_vagrant': False,
                'rarity': RARITY_COMMON,
                'reason': 'Ubiquitous sparrow.',
            }

        mock_fetch.side_effect = fake_fetch

        out = StringIO()
        err = StringIO()
        call_command(
            'backfill_observation_rarities',
            '--user',
            'backfiller',
            '--workers',
            '2',
            stdout=out,
            stderr=err,
        )

        # Sparrow bucket must still be persisted even though Eagle threw an exception
        self.obs1.refresh_from_db()
        self.obs2.refresh_from_db()
        obs_eagle.refresh_from_db()
        self.assertEqual(self.obs1.rarity, RARITY_COMMON)
        self.assertEqual(self.obs1.rarity_reason, 'Ubiquitous sparrow.')
        self.assertEqual(self.obs2.rarity, RARITY_COMMON)
        self.assertEqual(obs_eagle.rarity, '')
        self.assertIn('scored_buckets=1', out.getvalue())
        self.assertIn('failed_buckets=1', out.getvalue())
