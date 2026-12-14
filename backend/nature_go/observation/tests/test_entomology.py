import base64
import json
from io import BytesIO, StringIO
import tempfile
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from generation.description_generation import generate_descriptions
from generation.illustration_generation import generate_illustration
from generation.question_generation import generate_questions
from identification import gbif, gemini
from observation.models import Observation, Species
from poster.posters import POSTERS

User = get_user_model()


def _make_jpeg_base64() -> str:
    buf = BytesIO()
    Image.new('RGB', (32, 32), color=(40, 120, 60)).save(buf, format='JPEG')
    return base64.b64encode(buf.getvalue()).decode('ascii')


class GbifLookupTests(TestCase):
    @patch('identification.gbif._session.get')
    def test_match_arthropod_species_accepted(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            'matchType': 'EXACT',
            'confidence': 99,
            'status': 'ACCEPTED',
            'rank': 'SPECIES',
            'phylum': 'Arthropoda',
            'class': 'Insecta',
            'family': 'Coccinellidae',
            'genus': 'Coccinella',
            'species': 'Coccinella septempunctata',
            'canonicalName': 'Coccinella septempunctata',
            'scientificName': 'Coccinella septempunctata Linnaeus, 1758',
            'speciesKey': 4990188,
        }
        mock_get.return_value = mock_resp

        result = gbif.match_arthropod_species('Coccinella septempunctata')
        self.assertTrue(result.is_matched)
        self.assertEqual(result.match_status, gbif.MATCH_STATUS_MATCHED)
        self.assertEqual(result['canonical_name'], 'Coccinella septempunctata')
        self.assertEqual(result['authorship'], 'Linnaeus, 1758')
        self.assertEqual(result['genus'], 'Coccinella')
        self.assertEqual(result['family'], 'Coccinellidae')
        self.assertEqual(result['gbif_id'], '4990188')
        self.assertFalse(result['is_synonym'])

    @patch('identification.gbif._session.get')
    def test_match_arthropod_species_synonym_resolves_canonical(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            'matchType': 'EXACT',
            'confidence': 98,
            'status': 'SYNONYM',
            'synonym': True,
            'rank': 'SPECIES',
            'phylum': 'Arthropoda',
            'class': 'Insecta',
            'family': 'Nymphalidae',
            'genus': 'Aglais',
            'species': 'Aglais io',
            'canonicalName': 'Inachis io',
            'scientificName': 'Inachis io (Linnaeus, 1758)',
            'speciesKey': 5133088,
        }
        mock_get.return_value = mock_resp

        result = gbif.match_arthropod_species('Inachis io')
        self.assertTrue(result.is_matched)
        self.assertEqual(result['canonical_name'], 'Aglais io')
        self.assertEqual(result['gbif_id'], '5133088')
        self.assertTrue(result['is_synonym'])

    @patch('identification.gbif._session.get')
    def test_match_rejects_non_arthropod(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            'matchType': 'EXACT',
            'confidence': 99,
            'status': 'ACCEPTED',
            'rank': 'SPECIES',
            'phylum': 'Chordata',
            'species': 'Turdus merula',
        }
        mock_get.return_value = mock_resp

        result = gbif.match_arthropod_species('Turdus merula')
        self.assertEqual(result.match_status, gbif.MATCH_STATUS_REJECTED)
        self.assertTrue(result.is_rejected)
        self.assertFalse(result)

    @patch('identification.gbif._session.get')
    def test_match_handles_network_error_gracefully(self, mock_get):
        import requests

        mock_get.side_effect = requests.Timeout('timed out')
        result = gbif.match_arthropod_species('Araneus diadematus')
        self.assertEqual(result.match_status, gbif.MATCH_STATUS_UNAVAILABLE)
        self.assertTrue(result.is_unavailable)
        self.assertFalse(result)


class InsectOnTheFlyIdentificationTests(TestCase):
    @patch('identification.gemini.gbif.get_occurrence_count', return_value=125000)
    @patch('identification.gemini.gbif.match_arthropod_species')
    def test_creates_new_spider_species_on_the_fly_with_gbif(self, mock_match, mock_count):
        mock_match.return_value = gbif.GbifMatchResult(
            match_status=gbif.MATCH_STATUS_MATCHED,
            canonical_name='Araneus diadematus',
            authorship='Clerck, 1757',
            genus='Araneus',
            family='Araneidae',
            gbif_id='2160003',
            status='ACCEPTED',
            is_synonym=False,
            confidence=99,
        )

        species = gemini.get_or_create_insect_species({
            'commonName': 'European Garden Spider',
            'scientificName': 'araneus diadematus',
            'genus': 'Araneus',
            'family': 'Araneidae',
            'rarityScore': 2.0,
            'bodyLengthCm': 1.5,
            'confidence': 0.92,
        })

        self.assertIsNotNone(species)
        self.assertEqual(species.type, Species.INSECT_TYPE)
        self.assertEqual(species.scientificNameWithoutAuthor, 'Araneus diadematus')
        self.assertEqual(species.scientificNameAuthorship, 'Clerck, 1757')
        self.assertEqual(species.commonNames, ['European Garden Spider'])
        self.assertEqual(species.gbif_id, '2160003')
        self.assertIsNone(species.number_of_occurrences)
        self.assertEqual(species.rarity, 'Common')
        self.assertEqual(species.body_length_cm, 1.5)
        mock_count.assert_not_called()

    @patch('identification.gemini.gbif.match_arthropod_species', return_value=None)
    def test_creates_species_falling_back_to_gemini_when_gbif_unavailable(self, mock_match):
        species = gemini.get_or_create_insect_species({
            'commonName': 'Orchid Mantis',
            'scientificName': 'Hymenopus coronatus',
            'genus': 'Hymenopus',
            'family': 'Hymenopodidae',
            'rarityScore': 4.8,
            'bodyLengthCm': 6.0,
            'confidence': 0.85,
        })

        self.assertIsNotNone(species)
        self.assertEqual(species.type, Species.INSECT_TYPE)
        self.assertEqual(species.scientificNameWithoutAuthor, 'Hymenopus coronatus')
        self.assertEqual(species.genus, 'Hymenopus')
        self.assertEqual(species.family, 'Hymenopodidae')
        self.assertEqual(species.rarity, 'Legendary')
        self.assertEqual(species.gbif_id, '')
        mock_match.assert_called_once()

    @patch('identification.gemini.gbif.match_arthropod_species')
    def test_existing_species_fast_path_skips_gbif(self, mock_match):
        existing = Species.objects.create(
            type=Species.INSECT_TYPE,
            scientificNameWithoutAuthor='Apis mellifera',
            commonNames=['Western Honey Bee'],
            genus='Apis',
            family='Apidae',
            rarity_gpt=1.6,
        )

        found = gemini.get_or_create_insect_species({
            'commonName': 'Honeybee',
            'scientificName': 'Apis mellifera',
            'genus': 'Apis',
            'family': 'Apidae',
            'rarityScore': 2.0,
            'bodyLengthCm': 1.5,
            'confidence': 0.95,
        })

        self.assertEqual(found.id, existing.id)
        mock_match.assert_not_called()

    @patch('identification.gemini.gbif.match_arthropod_species')
    def test_gbif_synonym_links_to_existing_species_and_records_protonym(self, mock_match):
        peacock = Species.objects.create(
            type=Species.INSECT_TYPE,
            scientificNameWithoutAuthor='Aglais io',
            commonNames=['Peacock Butterfly'],
            protonyms=[],
            genus='Aglais',
            family='Nymphalidae',
            rarity_gpt=2.4,
        )
        mock_match.return_value = {
            'canonical_name': 'Aglais io',
            'authorship': '',
            'genus': 'Aglais',
            'family': 'Nymphalidae',
            'gbif_id': '5133088',
            'status': 'SYNONYM',
            'is_synonym': True,
            'confidence': 98,
        }

        found = gemini.get_or_create_insect_species({
            'commonName': 'Peacock Butterfly',
            'scientificName': 'Inachis io',
            'genus': 'Inachis',
            'family': 'Nymphalidae',
            'rarityScore': 2.4,
            'bodyLengthCm': 5.5,
            'confidence': 0.9,
        })

        self.assertEqual(found.id, peacock.id)
        peacock.refresh_from_db()
        self.assertIn('Inachis io', peacock.protonyms)

    @patch('identification.gemini.gbif.match_arthropod_species', return_value=None)
    @patch('identification.gemini.PIL.Image.open')
    @patch('identification.gemini.genai.Client')
    def test_gemini_identify_insect_deduplicates_candidates(
        self, mock_client_cls, mock_open, _mock_gbif
    ):
        mock_response = MagicMock()
        mock_response.text = json.dumps([
            {
                'commonName': 'Seven-spot Ladybird',
                'scientificName': 'Coccinella septempunctata',
                'genus': 'Coccinella',
                'family': 'Coccinellidae',
                'rarityScore': 1.7,
                'bodyLengthCm': 0.75,
                'confidence': 0.6,
            },
            {
                'commonName': 'Seven-spotted Ladybug',
                'scientificName': 'coccinella septempunctata',
                'genus': 'Coccinella',
                'family': 'Coccinellidae',
                'rarityScore': 1.7,
                'bodyLengthCm': 0.75,
                'confidence': 0.25,
            },
        ])
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client

        gemini.client = None
        try:
            result = gemini.gemini_identify_insect('dummy.jpg', {'latitude': 48.8, 'longitude': 2.3})
        finally:
            gemini.client = None

        self.assertEqual(len(result.candidates), 1)
        self.assertAlmostEqual(result.candidates[0].confidence, 0.85)
        self.assertEqual(
            result.candidates[0].species.scientificNameWithoutAuthor,
            'Coccinella septempunctata',
        )


class EntomologyApiAndPosterTests(APITestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()
        self.user = User.objects.create_user(
            username='entomologist', password='StrongPassword123!'
        )
        self.client.force_authenticate(user=self.user)

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    @patch('observation.views.rate_observation_rarity')
    @patch('observation.views.gemini.gemini_identify_insect')
    def test_insect_observation_create_confirm_and_list_endpoints(self, mock_identify, _mock_rate):
        butterfly = Species.objects.create(
            type=Species.INSECT_TYPE,
            scientificNameWithoutAuthor='Aglais io',
            commonNames=['Peacock Butterfly'],
            genus='Aglais',
            family='Nymphalidae',
            rarity_gpt=2.4,
            body_length_cm=5.5,
        )
        mock_identify.return_value = gemini.IdentificationResponse(
            candidates=[
                gemini.ModelIdentificationCandidate(species=butterfly, confidence=0.94)
            ],
            raw_response='[]',
        )

        # 1. Create insect observation
        create_resp = self.client.post(
            '/api/species/observation/',
            {
                'image': _make_jpeg_base64(),
                'type': Species.INSECT_TYPE,
                'organ': 'whole',
                'location': json.dumps({'latitude': 48.85, 'longitude': 2.35}),
            },
            format='multipart',
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        obs_id = create_resp.data['id']
        self.addCleanup(lambda: Observation.objects.get(pk=obs_id).image.delete(save=False))
        self.assertEqual(create_resp.data['type'], Species.INSECT_TYPE)
        self.assertEqual(len(create_resp.data['identification_response']['results']), 1)

        # 2. Confirm species candidate
        patch_resp = self.client.patch(
            f'/api/species/observation/{obs_id}/',
            {'species': 0},
            format='json',
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.data['species'], butterfly.id)
        self.assertTrue(patch_resp.data['achievements']['new_species'])

        # 3. Insect species list returns only observed insects
        list_resp = self.client.get('/api/species/insect/')
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_resp.data), 1)
        self.assertEqual(list_resp.data[0]['scientificNameWithoutAuthor'], 'Aglais io')

        # 4. Bird and plant lists stay empty
        self.assertEqual(self.client.get('/api/species/bird/').data, [])
        self.assertEqual(self.client.get('/api/species/plant/').data, [])

        # 5. Poster list & detail reflect the observed insect
        posters_resp = self.client.get('/api/poster/')
        self.assertEqual(posters_resp.status_code, status.HTTP_200_OK)
        butterfly_poster = next(
            p for p in posters_resp.data if p['id'] == 'insects_butterflies'
        )
        self.assertEqual(butterfly_poster['type'], 'insect')
        self.assertEqual(butterfly_poster['seen_count'], 1)

        detail_resp = self.client.get('/api/poster/insects_butterflies/')
        self.assertEqual(detail_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_resp.data['seen_count'], 1)
        aglais_entry = next(
            s for s in detail_resp.data['species'] if s['scientific_name'] == 'Aglais io'
        )
        self.assertTrue(aglais_entry['is_seen'])
        self.assertEqual(aglais_entry['body_length_cm'], 5.5)


class EntomologyGenerationAndCsvCommandTests(TestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    def test_description_and_illustration_generation_support_insects(self):
        insect = Species.objects.create(
            type=Species.INSECT_TYPE,
            scientificNameWithoutAuthor='Lucanus cervus',
            commonNames=['European Stag Beetle'],
            genus='Lucanus',
            family='Lucanidae',
            rarity_gpt=4.1,
        )

        captured_prompts = []

        def fake_generate_text(contents):
            captured_prompts.append(contents[0])
            return json.dumps(['First note.', 'Second note.', 'Third note.'])

        descs, _ = generate_descriptions(
            generate_text=fake_generate_text,
            species=insect,
            material='The stag beetle is one of the largest beetles in Europe.',
        )
        self.assertEqual(len(descs), 3)
        self.assertIn('entomologist', captured_prompts[0])

        # Illustration generation uses 'entomological'
        captured_img_prompts = []

        def fake_generate_image(prompt):
            captured_img_prompts.append(prompt)
            buf = BytesIO()
            Image.new('RGB', (16, 16), color='brown').save(buf, format='PNG')
            return buf.getvalue()

        ok = generate_illustration(fake_generate_image, insect)
        self.assertTrue(ok)
        self.assertIn('entomological', captured_img_prompts[0])
        insect.illustration_transparent.delete(save=False)

        # Question generation handles empty commonNames safely
        unnamed_insect = Species(
            type=Species.INSECT_TYPE,
            scientificNameWithoutAuthor='Rosalia alpina',
            commonNames=[],
            genus='Rosalia',
            family='Cerambycidae',
        )
        qs, _ = generate_questions(
            generate_text=lambda contents: json.dumps([
                {'question': 'Q?', 'choices': ['A', 'B'], 'correct_choice': 0}
            ]),
            species=unnamed_insect,
            material='Alpine longhorn beetle material.',
        )
        self.assertEqual(len(qs), 1)

    def test_create_insect_species_from_csv_command_seeds_all_poster_species(self):
        out = StringIO()
        call_command('create_insect_species_from_csv', '--yes', stdout=out)
        self.assertIn('Successfully created', out.getvalue())

        insect_count = Species.objects.filter(type=Species.INSECT_TYPE).count()
        self.assertGreaterEqual(insect_count, 150)

        # Every core and extended species in all Entomology posters must exist in DB
        db_names = set(
            Species.objects.filter(type=Species.INSECT_TYPE).values_list(
                'scientificNameWithoutAuthor', flat=True
            )
        )
        for poster_id, poster in POSTERS.items():
            if poster.get('type') == 'insect':
                for sci_name in poster['species'] + poster.get('species_extended', []):
                    self.assertIn(
                        sci_name,
                        db_names,
                        f'Poster {poster_id} species {sci_name} missing after CSV seed',
                    )

        # Running again is idempotent
        out_second = StringIO()
        call_command('create_insect_species_from_csv', '--yes', stdout=out_second)
        self.assertEqual(
            Species.objects.filter(type=Species.INSECT_TYPE).count(),
            insect_count,
        )
        self.assertIn('already exist', out_second.getvalue())
