from io import StringIO
import tempfile
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from generation.gemini import convert_to_wav
from observation.models import Species, SpeciesTranslation


class CompressAudioDescriptionsCommandTests(TestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()

        self.wav_bytes = convert_to_wav(b"\x00\x00" * 2400, "audio/L16;rate=24000")
        self.mp3_bytes = b"ID3fake-compressed-mp3-bytes"

        self.robin = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Erithacus rubecula",
            commonNames=["European Robin"],
            genus="Erithacus",
            family="Muscicapidae",
        )
        self.robin.audio_description.save(
            "erithacus_rubecula_audio_desc.wav",
            ContentFile(self.wav_bytes),
            save=True,
        )

        self.kingfisher = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Alcedo atthis",
            commonNames=["Common Kingfisher"],
            genus="Alcedo",
            family="Alcedinidae",
        )
        self.kingfisher.audio_description.save(
            "alcedo_atthis_audio_desc.mp3",
            ContentFile(self.mp3_bytes),
            save=True,
        )

        self.robin_fr = SpeciesTranslation.objects.create(
            species=self.robin,
            language="fr",
            common_names=["Rouge-gorge familier"],
        )
        self.robin_fr.audio_description.save(
            "erithacus_rubecula_audio_desc_fr.wav",
            ContentFile(self.wav_bytes),
            save=True,
        )

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    @patch("observation.management.commands.compress_audio_descriptions.compress_audio_if_available")
    def test_compresses_species_and_translation_wavs_and_deletes_old_wavs(self, mock_compress):
        mock_compress.return_value = (self.mp3_bytes, ".mp3")
        old_sp_name = self.robin.audio_description.name
        old_tr_name = self.robin_fr.audio_description.name
        existing_mp3_name = self.kingfisher.audio_description.name
        storage = self.robin.audio_description.storage

        out = StringIO()
        call_command("compress_audio_descriptions", stdout=out)

        self.robin.refresh_from_db()
        self.robin_fr.refresh_from_db()
        self.kingfisher.refresh_from_db()

        self.assertEqual(mock_compress.call_count, 2)
        self.assertTrue(self.robin.audio_description.name.endswith(".mp3"))
        self.assertTrue(self.robin_fr.audio_description.name.endswith("_fr.mp3"))
        self.assertEqual(self.kingfisher.audio_description.name, existing_mp3_name)

        # New MP3 files exist with expected bytes; old WAV files are deleted
        self.assertTrue(storage.exists(self.robin.audio_description.name))
        self.assertTrue(storage.exists(self.robin_fr.audio_description.name))
        self.assertFalse(storage.exists(old_sp_name))
        self.assertFalse(storage.exists(old_tr_name))

        with storage.open(self.robin.audio_description.name, "rb") as fh:
            self.assertEqual(fh.read(), self.mp3_bytes)
        with storage.open(self.robin_fr.audio_description.name, "rb") as fh:
            self.assertEqual(fh.read(), self.mp3_bytes)

        self.assertIn("compressed=2", out.getvalue())

        # Second invocation is idempotent and does nothing
        mock_compress.reset_mock()
        out2 = StringIO()
        call_command("compress_audio_descriptions", stdout=out2)
        mock_compress.assert_not_called()
        self.assertIn("No .wav audio descriptions found.", out2.getvalue())

    @patch("observation.management.commands.compress_audio_descriptions.compress_audio_if_available")
    def test_dry_run_makes_no_changes(self, mock_compress):
        old_sp_name = self.robin.audio_description.name
        old_tr_name = self.robin_fr.audio_description.name
        storage = self.robin.audio_description.storage

        out = StringIO()
        call_command("compress_audio_descriptions", "--dry-run", stdout=out)

        mock_compress.assert_not_called()
        self.robin.refresh_from_db()
        self.robin_fr.refresh_from_db()
        self.assertEqual(self.robin.audio_description.name, old_sp_name)
        self.assertEqual(self.robin_fr.audio_description.name, old_tr_name)
        self.assertTrue(storage.exists(old_sp_name))
        self.assertTrue(storage.exists(old_tr_name))
        self.assertIn("[DRY RUN]", out.getvalue())
        self.assertIn("2 .wav audio description(s)", out.getvalue())

    @patch("observation.management.commands.compress_audio_descriptions.compress_audio_if_available")
    def test_limit_caps_total_processed_across_models(self, mock_compress):
        mock_compress.return_value = (self.mp3_bytes, ".mp3")
        old_tr_name = self.robin_fr.audio_description.name

        out = StringIO()
        call_command("compress_audio_descriptions", "--limit", "1", stdout=out)

        self.robin.refresh_from_db()
        self.robin_fr.refresh_from_db()
        self.assertEqual(mock_compress.call_count, 1)
        self.assertTrue(self.robin.audio_description.name.endswith(".mp3"))
        self.assertEqual(self.robin_fr.audio_description.name, old_tr_name)
        self.assertIn("compressed=1", out.getvalue())

    @patch("observation.management.commands.compress_audio_descriptions.compress_audio_if_available")
    def test_keep_wav_preserves_original_files(self, mock_compress):
        mock_compress.return_value = (self.mp3_bytes, ".mp3")
        old_sp_name = self.robin.audio_description.name
        old_tr_name = self.robin_fr.audio_description.name
        storage = self.robin.audio_description.storage

        call_command("compress_audio_descriptions", "--keep-wav", stdout=StringIO())

        self.robin.refresh_from_db()
        self.robin_fr.refresh_from_db()
        self.assertTrue(self.robin.audio_description.name.endswith(".mp3"))
        self.assertTrue(self.robin_fr.audio_description.name.endswith(".mp3"))
        self.assertTrue(storage.exists(self.robin.audio_description.name))
        self.assertTrue(storage.exists(self.robin_fr.audio_description.name))
        self.assertTrue(storage.exists(old_sp_name))
        self.assertTrue(storage.exists(old_tr_name))

    @patch("observation.management.commands.compress_audio_descriptions.compress_audio_if_available")
    def test_failed_compression_leaves_wav_and_db_untouched(self, mock_compress):
        mock_compress.side_effect = lambda data, ext: (data, ".wav")
        old_sp_name = self.robin.audio_description.name
        old_tr_name = self.robin_fr.audio_description.name
        storage = self.robin.audio_description.storage

        out = StringIO()
        err = StringIO()
        call_command("compress_audio_descriptions", stdout=out, stderr=err)

        self.robin.refresh_from_db()
        self.robin_fr.refresh_from_db()
        self.assertEqual(self.robin.audio_description.name, old_sp_name)
        self.assertEqual(self.robin_fr.audio_description.name, old_tr_name)
        self.assertTrue(storage.exists(old_sp_name))
        self.assertTrue(storage.exists(old_tr_name))
        self.assertIn("compressed=0, skipped=2", out.getvalue())

    @patch("observation.management.commands.compress_audio_descriptions.compress_audio_if_available")
    def test_missing_wav_on_disk_is_reported_and_skipped(self, mock_compress):
        mock_compress.return_value = (self.mp3_bytes, ".mp3")
        missing_name = self.robin.audio_description.name
        self.robin.audio_description.storage.delete(missing_name)

        out = StringIO()
        err = StringIO()
        call_command("compress_audio_descriptions", stdout=out, stderr=err)

        self.robin.refresh_from_db()
        self.robin_fr.refresh_from_db()
        self.assertEqual(self.robin.audio_description.name, missing_name)
        self.assertTrue(self.robin_fr.audio_description.name.endswith(".mp3"))
        self.assertIn("Missing file in storage", err.getvalue())
        self.assertIn("compressed=1, skipped=0, missing=1", out.getvalue())

    def test_negative_limit_raises_command_error(self):
        with self.assertRaises(CommandError):
            call_command("compress_audio_descriptions", "--limit", "-1")

    @patch("observation.management.commands.compress_audio_descriptions.compress_audio_if_available")
    def test_db_save_failure_preserves_old_wav_and_cleans_up_new_mp3(self, mock_compress):
        mock_compress.return_value = (self.mp3_bytes, ".mp3")
        old_sp_name = self.robin.audio_description.name
        storage = self.robin.audio_description.storage

        with patch.object(Species, "save", side_effect=RuntimeError("DB write error")):
            out = StringIO()
            err = StringIO()
            call_command("compress_audio_descriptions", "--limit", "1", stdout=out, stderr=err)

        self.robin.refresh_from_db()
        self.assertEqual(self.robin.audio_description.name, old_sp_name)
        self.assertTrue(storage.exists(old_sp_name))
        self.assertFalse(storage.exists(old_sp_name.replace(".wav", ".mp3")))
        self.assertIn("failed=1", out.getvalue())

