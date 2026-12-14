from io import StringIO
import json
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from observation.models import Observation, Species, SpeciesTranslation
from university.models import MultipleChoiceQuestion

User = get_user_model()


def _make_desc_payload(common_name: str, paragraphs: list[str]) -> tuple[list[str], str]:
    raw = json.dumps({"common_name": common_name, "paragraphs": paragraphs})
    return paragraphs, raw


class GenerateSpeciesTranslationsCommandTests(TestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()

        self.alice = User.objects.create_user(username="alice", password="password123")
        self.bob = User.objects.create_user(username="bob", password="password123")

        self.robin = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Erithacus rubecula",
            commonNames=["European Robin"],
            genus="Erithacus",
            family="Muscicapidae",
            descriptions=["English robin paragraph 1."],
        )
        self.robin.audio_description.save(
            "erithacus_rubecula_audio_desc.mp3",
            ContentFile(b"ID3-en-robin"),
            save=True,
        )

        self.daisy = Species.objects.create(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor="Bellis perennis",
            commonNames=["Common Daisy"],
            genus="Bellis",
            family="Asteraceae",
            descriptions=["English daisy paragraph 1."],
        )

        self.ladybug = Species.objects.create(
            type=Species.INSECT_TYPE,
            scientificNameWithoutAuthor="Coccinella septempunctata",
            commonNames=["Seven-spot Ladybird"],
            genus="Coccinella",
            family="Coccinellidae",
            descriptions=["English ladybug paragraph 1."],
        )

        self.unobserved_owl = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Tyto alba",
            commonNames=["Barn Owl"],
            genus="Tyto",
            family="Tytonidae",
        )

        # Alice observed robin and daisy; Bob observed ladybug; owl is unobserved.
        Observation.objects.create(
            user=self.alice,
            species=self.robin,
            type=Species.BIRD_TYPE,
            organ=Observation.WHOLE_ORGAN,
            image=ContentFile(b"img-robin", name="robin.jpg"),
        )
        Observation.objects.create(
            user=self.alice,
            species=self.daisy,
            type=Species.PLANT_TYPE,
            organ=Observation.FLOWER_ORGAN,
            image=ContentFile(b"img-daisy", name="daisy.jpg"),
        )
        Observation.objects.create(
            user=self.bob,
            species=self.ladybug,
            type=Species.INSECT_TYPE,
            organ=Observation.WHOLE_ORGAN,
            image=ContentFile(b"img-ladybug", name="ladybug.jpg"),
        )
        # Unconfirmed observation (species=None) must be ignored cleanly.
        Observation.objects.create(
            user=self.alice,
            species=None,
            type=Species.BIRD_TYPE,
            organ=Observation.WHOLE_ORGAN,
            image=ContentFile(b"img-unknown", name="unknown.jpg"),
        )

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    def test_argument_validation_errors(self):
        with self.assertRaises(CommandError):
            call_command("generate_species_translations", "--language", "en")

        with self.assertRaises(CommandError):
            call_command("generate_species_translations", "--language", "de")

        with self.assertRaises(CommandError):
            call_command("generate_species_translations", "--user", "nonexistent")

        with self.assertRaises(CommandError):
            call_command(
                "generate_species_translations",
                "--user",
                "alice",
                "--all-species",
            )

        with self.assertRaises(CommandError):
            call_command(
                "generate_species_translations",
                "--skip-descriptions",
                "--skip-audio",
            )

        with self.assertRaises(CommandError):
            call_command("generate_species_translations", "--limit", "-1")

    @patch("generation.audio_description_generation.gemini.generate_audio")
    @patch("observation.management.commands.generate_species_translations.generate_descriptions")
    def test_observed_only_default_generates_descriptions_and_audio_without_touching_english(
        self, mock_gen_desc, mock_gen_audio
    ):
        fr_names = {
            "Erithacus rubecula": ("Rouge-gorge familier", ["[DATE], un rouge-gorge chantait."]),
            "Bellis perennis": ("Pâquerette", ["[DATE], la pâquerette fleurit dans le pré."]),
            "Coccinella septempunctata": ("Coccinelle à sept points", ["[DATE], une coccinelle sur la tige."]),
        }

        def fake_desc(generate_text, species, material=None, language="en"):
            self.assertEqual(language, "fr")
            name, paras = fr_names[species.scientificNameWithoutAuthor]
            return _make_desc_payload(name, paras)

        mock_gen_desc.side_effect = fake_desc
        mock_gen_audio.return_value = (b"ID3-french-audio", ".mp3")

        out = StringIO()
        call_command("generate_species_translations", stdout=out)

        # Only the 3 observed species should be translated; unobserved owl must be skipped
        self.assertEqual(mock_gen_desc.call_count, 3)
        self.assertEqual(mock_gen_audio.call_count, 3)

        self.assertFalse(
            SpeciesTranslation.objects.filter(species=self.unobserved_owl, language="fr").exists()
        )

        robin_tr = SpeciesTranslation.objects.get(species=self.robin, language="fr")
        self.assertEqual(robin_tr.common_names, ["Rouge-gorge familier"])
        self.assertEqual(robin_tr.descriptions, ["[DATE], un rouge-gorge chantait."])
        self.assertTrue(bool(robin_tr.audio_description))
        self.assertIn("_fr.mp3", robin_tr.audio_description.name)

        # Audio transcript must immediately use the freshly generated French common name
        robin_audio_calls = [
            call.args[0]
            for call in mock_gen_audio.call_args_list
            if "Erithacus rubecula" in call.args[0]
        ]
        self.assertEqual(len(robin_audio_calls), 1)
        self.assertIn("Rouge-gorge familier", robin_audio_calls[0])

        # English fields on Species must remain completely untouched
        self.robin.refresh_from_db()
        self.assertEqual(self.robin.commonNames, ["European Robin"])
        self.assertEqual(self.robin.descriptions, ["English robin paragraph 1."])
        self.assertTrue(
            self.robin.audio_description.name.endswith("erithacus_rubecula_audio_desc.mp3")
        )

    @patch("observation.management.commands.generate_species_translations.generate_audio_description")
    @patch("observation.management.commands.generate_species_translations.generate_descriptions")
    def test_all_species_flag_includes_unobserved_species(self, mock_gen_desc, mock_gen_audio):
        mock_gen_desc.side_effect = lambda **kw: _make_desc_payload(
            f"FR {kw['species'].scientificNameWithoutAuthor}",
            [f"Description FR pour {kw['species'].scientificNameWithoutAuthor}."],
        )
        mock_gen_audio.return_value = True

        call_command("generate_species_translations", "--all-species")

        self.assertEqual(mock_gen_desc.call_count, 4)
        self.assertTrue(
            SpeciesTranslation.objects.filter(species=self.unobserved_owl, language="fr").exists()
        )

    @patch("observation.management.commands.generate_species_translations.generate_audio_description")
    @patch("observation.management.commands.generate_species_translations.generate_descriptions")
    def test_user_filter_and_type_and_species_id_filters(self, mock_gen_desc, mock_gen_audio):
        mock_gen_desc.side_effect = lambda **kw: _make_desc_payload(
            f"FR {kw['species'].scientificNameWithoutAuthor}",
            ["Paragraphe FR."],
        )
        mock_gen_audio.return_value = True

        # --user bob only observed ladybug
        call_command("generate_species_translations", "--user", "bob")
        self.assertEqual(mock_gen_desc.call_count, 1)
        self.assertTrue(
            SpeciesTranslation.objects.filter(species=self.ladybug, language="fr").exists()
        )
        self.assertFalse(
            SpeciesTranslation.objects.filter(species=self.robin, language="fr").exists()
        )

        # --user alice --type plant only matches daisy
        mock_gen_desc.reset_mock()
        call_command("generate_species_translations", "--user", "alice", "--type", "plant")
        self.assertEqual(mock_gen_desc.call_count, 1)
        self.assertTrue(
            SpeciesTranslation.objects.filter(species=self.daisy, language="fr").exists()
        )
        self.assertFalse(
            SpeciesTranslation.objects.filter(species=self.robin, language="fr").exists()
        )

        # --species-id repeatable filter + normalized language tag fr-FR
        mock_gen_desc.reset_mock()
        call_command(
            "generate_species_translations",
            "--language",
            "fr-FR",
            "--species-id",
            str(self.robin.id),
            "--species-id",
            str(self.unobserved_owl.id),
        )
        # Only robin is observed (owl is unobserved so excluded without --all-species)
        self.assertEqual(mock_gen_desc.call_count, 1)
        self.assertTrue(
            SpeciesTranslation.objects.filter(species=self.robin, language="fr").exists()
        )

    @patch("observation.management.commands.generate_species_translations.generate_questions")
    @patch("observation.management.commands.generate_species_translations.generate_audio_description")
    @patch("observation.management.commands.generate_species_translations.generate_descriptions")
    def test_dry_run_makes_no_api_calls_and_no_db_writes(
        self, mock_gen_desc, mock_gen_audio, mock_gen_q
    ):
        out = StringIO()
        call_command(
            "generate_species_translations",
            "--with-questions",
            "--dry-run",
            stdout=out,
        )

        mock_gen_desc.assert_not_called()
        mock_gen_audio.assert_not_called()
        mock_gen_q.assert_not_called()
        self.assertEqual(SpeciesTranslation.objects.count(), 0)
        self.assertEqual(MultipleChoiceQuestion.objects.count(), 0)

        output = out.getvalue()
        self.assertIn("[DRY RUN]", output)
        self.assertIn("Erithacus rubecula", output)
        self.assertIn("Bellis perennis", output)
        self.assertIn("Coccinella septempunctata", output)
        self.assertNotIn("Tyto alba", output)

    @patch("observation.management.commands.generate_species_translations.generate_audio_description")
    @patch("observation.management.commands.generate_species_translations.generate_descriptions")
    def test_limit_caps_processed_species_and_advances_past_completed(
        self, mock_gen_desc, mock_gen_audio
    ):
        # Pre-complete robin so --limit 1 should skip robin and process daisy
        robin_tr = SpeciesTranslation.objects.create(
            species=self.robin,
            language="fr",
            common_names=["Rouge-gorge familier"],
            descriptions=["Déjà traduit."],
        )
        robin_tr.audio_description.save(
            "erithacus_rubecula_audio_desc_fr.mp3",
            ContentFile(b"ID3-existing"),
            save=True,
        )

        mock_gen_desc.side_effect = lambda **kw: _make_desc_payload(
            f"FR {kw['species'].scientificNameWithoutAuthor}",
            ["Paragraphe FR."],
        )
        mock_gen_audio.return_value = True

        call_command("generate_species_translations", "--limit", "1")

        self.assertEqual(mock_gen_desc.call_count, 1)
        self.assertEqual(mock_gen_desc.call_args.kwargs["species"], self.daisy)
        self.assertTrue(
            SpeciesTranslation.objects.filter(species=self.daisy, language="fr").exists()
        )
        self.assertFalse(
            SpeciesTranslation.objects.filter(species=self.ladybug, language="fr").exists()
        )

    @patch("generation.audio_description_generation.gemini.generate_audio")
    @patch("observation.management.commands.generate_species_translations.generate_descriptions")
    def test_idempotent_skip_and_partial_completion(self, mock_gen_desc, mock_gen_audio):
        # Robin has both FR descriptions and audio -> fully skipped
        robin_tr = SpeciesTranslation.objects.create(
            species=self.robin,
            language="fr",
            common_names=["Rouge-gorge familier"],
            descriptions=["Déjà traduit."],
        )
        robin_tr.audio_description.save(
            "erithacus_rubecula_audio_desc_fr.mp3",
            ContentFile(b"ID3-existing"),
            save=True,
        )

        # Daisy has FR descriptions ONLY -> descriptions skipped, audio generated
        SpeciesTranslation.objects.create(
            species=self.daisy,
            language="fr",
            common_names=["Pâquerette"],
            descriptions=["Une petite fleur blanche des prairies."],
        )

        mock_gen_audio.return_value = (b"ID3-daisy-fr", ".mp3")

        out = StringIO()
        call_command(
            "generate_species_translations",
            "--user",
            "alice",
            stdout=out,
        )

        mock_gen_desc.assert_not_called()
        self.assertEqual(mock_gen_audio.call_count, 1)
        self.assertIn("Pâquerette", mock_gen_audio.call_args.args[0])

        daisy_tr = SpeciesTranslation.objects.get(species=self.daisy, language="fr")
        self.assertTrue(bool(daisy_tr.audio_description))
        self.assertIn("_fr.mp3", daisy_tr.audio_description.name)

        # Second run for alice should do zero work
        mock_gen_audio.reset_mock()
        call_command("generate_species_translations", "--user", "alice", stdout=out)
        mock_gen_desc.assert_not_called()
        mock_gen_audio.assert_not_called()

    @patch("generation.audio_description_generation.gemini.generate_audio")
    @patch("observation.management.commands.generate_species_translations.generate_descriptions")
    def test_force_regenerates_existing_descriptions_and_audio_and_restores_on_audio_failure(
        self, mock_gen_desc, mock_gen_audio
    ):
        robin_tr = SpeciesTranslation.objects.create(
            species=self.robin,
            language="fr",
            common_names=["Ancien nom"],
            descriptions=["Ancienne description."],
        )
        robin_tr.audio_description.save(
            "erithacus_rubecula_audio_desc_fr.mp3",
            ContentFile(b"ID3-old-fr"),
            save=True,
        )
        old_audio_name = robin_tr.audio_description.name

        mock_gen_desc.return_value = _make_desc_payload(
            "Rouge-gorge familier",
            ["Nouvelle description du rouge-gorge."],
        )
        mock_gen_audio.return_value = (b"ID3-new-fr", ".mp3")

        call_command(
            "generate_species_translations",
            "--species-id",
            str(self.robin.id),
            "--force",
        )

        self.assertEqual(mock_gen_desc.call_count, 1)
        self.assertEqual(mock_gen_audio.call_count, 1)

        robin_tr.refresh_from_db()
        self.assertEqual(robin_tr.common_names, ["Rouge-gorge familier"])
        self.assertEqual(robin_tr.descriptions, ["Nouvelle description du rouge-gorge."])
        self.assertTrue(bool(robin_tr.audio_description))
        with robin_tr.audio_description.open("rb") as fh:
            self.assertEqual(fh.read(), b"ID3-new-fr")
        updated_audio_name = robin_tr.audio_description.name
        if updated_audio_name != old_audio_name:
            self.assertFalse(robin_tr.audio_description.storage.exists(old_audio_name))

        # Now simulate TTS failure during --force --skip-descriptions: previous audio must be preserved!
        mock_gen_audio.return_value = (None, None)
        call_command(
            "generate_species_translations",
            "--species-id",
            str(self.robin.id),
            "--skip-descriptions",
            "--force",
        )
        robin_tr.refresh_from_db()
        self.assertEqual(robin_tr.audio_description.name, updated_audio_name)

    @patch("observation.management.commands.generate_species_translations.generate_questions")
    @patch("observation.management.commands.generate_species_translations.generate_audio_description")
    @patch("observation.management.commands.generate_species_translations.generate_descriptions")
    def test_with_questions_idempotent_and_force_preserves_english_questions(
        self, mock_gen_desc, mock_gen_audio, mock_gen_q
    ):
        # Existing English question must never block FR generation or be deleted by FR --force
        en_q = MultipleChoiceQuestion.objects.create(
            species=self.robin,
            question="English question?",
            choices=["A", "B", "C", "D"],
            correct_choice=0,
            question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
            language="en",
            owner=None,
        )

        mock_gen_desc.return_value = _make_desc_payload(
            "Rouge-gorge familier",
            ["Plastron roux vif.", "Chante toute l'année."],
        )
        mock_gen_audio.return_value = True
        mock_gen_q.return_value = (
            [
                {
                    "question": "Quelle est la couleur du plastron du rouge-gorge ?",
                    "choices": ["Roux", "Bleu", "Vert", "Noir"],
                    "correct_choice": 0,
                    "difficulty": "Easy",
                    "paragraph_index": 0,
                }
            ],
            "[]",
        )

        call_command(
            "generate_species_translations",
            "--species-id",
            str(self.robin.id),
            "--with-questions",
        )

        self.assertEqual(mock_gen_q.call_count, 1)
        self.assertEqual(mock_gen_q.call_args.kwargs["language"], "fr")
        self.assertIn("[Paragraph 0]", mock_gen_q.call_args.kwargs["material"])
        self.assertIn("Plastron roux vif.", mock_gen_q.call_args.kwargs["material"])

        fr_qs = MultipleChoiceQuestion.objects.filter(species=self.robin, language="fr")
        self.assertEqual(fr_qs.count(), 1)
        self.assertEqual(fr_qs.first().difficulty, "Easy")
        self.assertEqual(fr_qs.first().paragraph_index, 0)
        self.assertIsNone(fr_qs.first().owner)

        # Second run without --force skips existing FR questions
        mock_gen_q.reset_mock()
        call_command(
            "generate_species_translations",
            "--species-id",
            str(self.robin.id),
            "--skip-descriptions",
            "--skip-audio",
            "--with-questions",
        )
        mock_gen_q.assert_not_called()

        # --force replaces FR questions while keeping EN question intact
        mock_gen_q.return_value = (
            [
                {
                    "question": "Nouvelle question FR ?",
                    "choices": ["Oui", "Non"],
                    "correct_choice": 0,
                    "difficulty": "Hard",
                    "paragraph_index": 1,
                }
            ],
            "[]",
        )
        call_command(
            "generate_species_translations",
            "--species-id",
            str(self.robin.id),
            "--skip-descriptions",
            "--skip-audio",
            "--with-questions",
            "--force",
        )
        fr_qs = list(
            MultipleChoiceQuestion.objects.filter(species=self.robin, language="fr")
        )
        self.assertEqual(len(fr_qs), 1)
        self.assertEqual(fr_qs[0].question, "Nouvelle question FR ?")
        self.assertEqual(fr_qs[0].difficulty, "Hard")
        self.assertTrue(MultipleChoiceQuestion.objects.filter(pk=en_q.pk).exists())

    @patch("generation.audio_description_generation.gemini.generate_audio")
    @patch("observation.management.commands.generate_species_translations.generate_descriptions")
    def test_error_isolation_sequential_continues_after_single_species_failure(
        self, mock_gen_desc, mock_gen_audio
    ):
        def flaky_desc(generate_text, species, material=None, language="en"):
            if species.scientificNameWithoutAuthor == "Erithacus rubecula":
                raise RuntimeError("Simulated Gemini outage for robin")
            return _make_desc_payload("Pâquerette", ["Une fleur des prés."])

        mock_gen_desc.side_effect = flaky_desc
        mock_gen_audio.return_value = (b"ID3-daisy-fr", ".mp3")

        out = StringIO()
        call_command(
            "generate_species_translations",
            "--user",
            "alice",
            stdout=out,
        )

        # Robin failed, but daisy still succeeded with both descriptions and audio
        self.assertFalse(
            SpeciesTranslation.objects.filter(species=self.robin, language="fr").exists()
        )
        daisy_tr = SpeciesTranslation.objects.get(species=self.daisy, language="fr")
        self.assertEqual(daisy_tr.common_names, ["Pâquerette"])
        self.assertTrue(bool(daisy_tr.audio_description))

        output = out.getvalue()
        self.assertIn("Descriptions generated: 1 (failed: 1)", output)
        self.assertIn("Audio generated:        1", output)

    @patch("generation.audio_description_generation.gemini.generate_audio")
    @patch("observation.management.commands.generate_species_translations.generate_questions")
    @patch("observation.management.commands.generate_species_translations.generate_descriptions")
    def test_workers_concurrent_writes_on_main_thread_and_survives_single_failure(
        self, mock_gen_desc, mock_gen_q, mock_gen_audio
    ):
        def flaky_desc(generate_text, species, material=None, language="en"):
            if species.scientificNameWithoutAuthor == "Bellis perennis":
                raise RuntimeError("Simulated transient failure")
            return _make_desc_payload(
                f"FR {species.scientificNameWithoutAuthor}",
                [f"Note FR pour {species.scientificNameWithoutAuthor}."],
            )

        mock_gen_desc.side_effect = flaky_desc
        mock_gen_audio.return_value = (b"ID3-worker-fr", ".mp3")
        mock_gen_q.side_effect = lambda **kw: (
            [
                {
                    "question": f"Question FR pour {kw['species'].scientificNameWithoutAuthor} ?",
                    "choices": ["A", "B"],
                    "correct_choice": 0,
                    "difficulty": "Medium",
                    "paragraph_index": 0,
                }
            ],
            "[]",
        )

        out = StringIO()
        call_command(
            "generate_species_translations",
            "--with-questions",
            "--workers",
            "2",
            stdout=out,
        )

        self.assertTrue(
            SpeciesTranslation.objects.filter(species=self.robin, language="fr").exists()
        )
        self.assertFalse(
            SpeciesTranslation.objects.filter(species=self.daisy, language="fr").exists()
        )
        self.assertTrue(
            SpeciesTranslation.objects.filter(species=self.ladybug, language="fr").exists()
        )
        self.assertTrue(
            bool(
                SpeciesTranslation.objects.get(
                    species=self.robin, language="fr"
                ).audio_description
            )
        )
        self.assertEqual(
            MultipleChoiceQuestion.objects.filter(species=self.robin, language="fr").count(),
            1,
        )
        self.assertEqual(
            MultipleChoiceQuestion.objects.filter(species=self.ladybug, language="fr").count(),
            1,
        )
        output = out.getvalue()
        self.assertIn("Descriptions generated: 2 (failed: 1)", output)
        self.assertIn("Audio generated:        2", output)

    @patch("observation.management.commands.generate_species_translations.generate_audio_description")
    @patch("observation.management.commands.generate_species_translations.generate_descriptions")
    def test_skip_descriptions_skips_audio_when_no_localized_descriptions_exist(
        self, mock_gen_desc, mock_gen_audio
    ):
        out = StringIO()
        call_command(
            "generate_species_translations",
            "--species-id",
            str(self.robin.id),
            "--skip-descriptions",
            stdout=out,
        )
        mock_gen_desc.assert_not_called()
        mock_gen_audio.assert_not_called()
        self.assertIn("no 'fr' descriptions available", out.getvalue())

    @patch("observation.management.commands.generate_species_translations.generate_audio_description")
    @patch("observation.management.commands.generate_species_translations.generate_descriptions")
    def test_skip_audio_generates_only_descriptions(self, mock_gen_desc, mock_gen_audio):
        mock_gen_desc.return_value = _make_desc_payload(
            "Rouge-gorge familier",
            ["Paragraphe unique."],
        )

        call_command(
            "generate_species_translations",
            "--species-id",
            str(self.robin.id),
            "--skip-audio",
        )

        self.assertEqual(mock_gen_desc.call_count, 1)
        mock_gen_audio.assert_not_called()
        robin_tr = SpeciesTranslation.objects.get(species=self.robin, language="fr")
        self.assertEqual(robin_tr.common_names, ["Rouge-gorge familier"])
        self.assertFalse(bool(robin_tr.audio_description))
