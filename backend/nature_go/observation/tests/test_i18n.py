import json
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from observation.models import (
    Observation,
    RARITY_RARE,
    RegionalRarity,
    Species,
    SpeciesTranslation,
)
from observation.views import GenerateAudioDescriptionView, SpeciesGenerateDescription

User = get_user_model()


class SpeciesI18nTests(APITestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()

        self.user = User.objects.create_user(
            username='bilingual_naturalist', password='StrongPassword123!'
        )
        self.client.force_authenticate(user=self.user)

        self.robin = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor='Erithacus rubecula',
            commonNames=['European Robin'],
            genus='Erithacus',
            family='Muscicapidae',
            descriptions=[
                'English paragraph 1.',
                'English paragraph 2.',
                'English paragraph 3.',
            ],
            number_of_occurrences=50000,
        )
        self.robin.audio_description.save(
            'erithacus_rubecula_audio_desc.mp3',
            ContentFile(b'ID3-english-audio'),
            save=True,
        )

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    def test_get_species_detail_in_french_is_read_only_and_returns_empty_untranslated_notes(self):
        with patch('observation.views.generate_descriptions') as mock_desc, patch(
            'observation.views.generate_audio_description'
        ) as mock_audio:
            resp = self.client.get(
                f'/api/species/{self.robin.id}/',
                HTTP_ACCEPT_LANGUAGE='fr-FR,fr;q=0.9',
            )

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        mock_desc.assert_not_called()
        mock_audio.assert_not_called()

        # Falls back to English common name until French translation exists
        self.assertEqual(resp.data['commonNames'], ['European Robin'])
        self.assertEqual(resp.data['display_name'], 'European Robin')
        # Descriptions & audio stay empty/None in FR so frontend triggers on-the-fly generation
        self.assertEqual(resp.data['descriptions'], [])
        self.assertIsNone(resp.data['audio_description'])
        self.assertIsNone(resp.data['audio_description_url'])

    @patch.object(SpeciesGenerateDescription, 'throttle_classes', [])
    @patch('observation.views.generate_descriptions')
    def test_generate_descriptions_fr_caches_translation_without_touching_english(
        self, mock_gen_desc
    ):
        fr_paragraphs = [
            'Un petit passereau curieux au plastron roux.',
            'Il chante presque toute l’année dans les haies.',
            'Son territoire hivernal est défendu avec ardeur.',
        ]
        raw_payload = json.dumps({
            'common_name': 'Rouge-gorge familier',
            'paragraphs': fr_paragraphs,
        })
        mock_gen_desc.return_value = (fr_paragraphs, raw_payload)

        resp = self.client.post(
            f'/api/species/{self.robin.id}/generate_descriptions/',
            HTTP_ACCEPT_LANGUAGE='fr',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['commonNames'], ['Rouge-gorge familier'])
        self.assertEqual(resp.data['display_name'], 'Rouge-gorge familier')
        self.assertEqual(resp.data['descriptions'], fr_paragraphs)
        self.assertIsNone(resp.data['audio_description'])

        # English fields on Species must remain completely untouched
        self.robin.refresh_from_db()
        self.assertEqual(self.robin.commonNames, ['European Robin'])
        self.assertEqual(
            self.robin.descriptions,
            ['English paragraph 1.', 'English paragraph 2.', 'English paragraph 3.'],
        )

        # Second POST in French must hit cache and NOT invoke Gemini again
        mock_gen_desc.reset_mock()
        resp2 = self.client.post(
            f'/api/species/{self.robin.id}/generate_descriptions/?lang=fr'
        )
        self.assertEqual(resp2.status_code, status.HTTP_200_OK)
        mock_gen_desc.assert_not_called()
        self.assertEqual(resp2.data['display_name'], 'Rouge-gorge familier')

        # GET in English still serves English
        en_resp = self.client.get(f'/api/species/{self.robin.id}/?lang=en')
        self.assertEqual(en_resp.data['display_name'], 'European Robin')
        self.assertEqual(en_resp.data['descriptions'][0], 'English paragraph 1.')
        self.assertIn('erithacus_rubecula_audio_desc.mp3', en_resp.data['audio_description'])

    @patch.object(GenerateAudioDescriptionView, 'throttle_classes', [])
    @patch('generation.audio_description_generation.gemini.generate_audio')
    def test_generate_audio_description_fr_saves_to_translation_with_fr_suffix(
        self, mock_gen_audio
    ):
        SpeciesTranslation.objects.create(
            species=self.robin,
            language='fr',
            common_names=['Rouge-gorge familier'],
            descriptions=['[DATE], un petit chanteur au plastron roux s’est posé sur la branche.'],
        )
        mock_gen_audio.return_value = (b'ID3-french-audio', '.mp3')

        resp = self.client.post(
            f'/api/species/{self.robin.id}/generate_audio_description/',
            HTTP_ACCEPT_LANGUAGE='fr',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(resp.data['audio_description'])
        self.assertIn('_fr.mp3', resp.data['audio_description'])
        self.assertEqual(resp.data['audio_description'], resp.data['audio_description_url'])

        # English audio untouched
        self.robin.refresh_from_db()
        self.assertTrue(self.robin.audio_description.name.endswith('erithacus_rubecula_audio_desc.mp3'))
        self.assertNotIn('_fr', self.robin.audio_description.name)

    def test_species_search_matches_french_translation_names(self):
        SpeciesTranslation.objects.create(
            species=self.robin,
            language='fr',
            common_names=['Rouge-gorge familier'],
        )

        resp = self.client.get('/api/species/search/?q=rouge-gorge&lang=fr')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data), 1)
        self.assertEqual(resp.data[0]['id'], self.robin.id)
        self.assertEqual(resp.data[0]['commonNames'], ['Rouge-gorge familier'])

    def test_localized_rarity_reason_on_observation_and_species_detail(self):
        rr = RegionalRarity.objects.create(
            species=self.robin,
            region_key='48N_2E',
            season='spring',
            local_scarcity=3.5,
            encounter_difficulty=3.0,
            charisma=4.0,
            is_vagrant=False,
            rarity=RARITY_RARE,
            reason='A localized spring visitor in this region.',
            reason_translations={'fr': 'Un visiteur printanier peu commun dans cette région.'},
        )
        obs = Observation.objects.create(
            user=self.user,
            species=self.robin,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=SimpleUploadedFile('r.jpg', b'img', content_type='image/jpeg'),
            rarity=RARITY_RARE,
            rarity_reason=rr.reason,
            regional_rarity=rr,
        )

        obs_fr = self.client.get(
            f'/api/species/{self.robin.id}/observations/?lang=fr'
        )
        self.assertEqual(obs_fr.status_code, status.HTTP_200_OK)
        self.assertEqual(
            obs_fr.data[0]['rarity_reason'],
            'Un visiteur printanier peu commun dans cette région.',
        )

        detail_fr = self.client.get(f'/api/species/{self.robin.id}/?lang=fr')
        self.assertEqual(
            detail_fr.data['rarity_reason'],
            'Un visiteur printanier peu commun dans cette région.',
        )

        detail_en = self.client.get(f'/api/species/{self.robin.id}/?lang=en')
        self.assertEqual(
            detail_en.data['rarity_reason'],
            'A localized spring visitor in this region.',
        )
        self.assertEqual(obs.get_rarity_reason('fr'), 'Un visiteur printanier peu commun dans cette région.')
        self.assertEqual(obs.get_rarity_reason('en'), 'A localized spring visitor in this region.')
