from io import BytesIO
import os
import subprocess
import tempfile
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from google.genai import types
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from generation import gemini as gemini_generation
from generation.illustration_generation import (
    generate_illustration,
    generate_user_illustration,
)
from observation.models import Observation, Species, UserSpeciesIllustration

User = get_user_model()


def _make_transparent_png_bytes() -> bytes:
    img = Image.new("RGBA", (32, 32), color=(255, 0, 0, 0))
    img.putpixel((16, 16), (255, 0, 0, 255))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class NanoBanana3GenerationTests(TestCase):
    def tearDown(self):
        gemini_generation.client = None

    @patch("generation.gemini.genai.Client")
    def test_generate_image_uses_nano_banana_3_transparent_v1beta(self, mock_client_cls):
        png_bytes = _make_transparent_png_bytes()
        mock_part = MagicMock()
        mock_part.inline_data.data = png_bytes
        mock_response = MagicMock()
        mock_response.candidates = [MagicMock(content=MagicMock(parts=[mock_part]))]

        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client

        result = gemini_generation.generate_image("A robin")

        self.assertEqual(result, png_bytes)
        mock_client.models.generate_content.assert_called_once()
        kwargs = mock_client.models.generate_content.call_args.kwargs
        self.assertEqual(kwargs["model"], "gemini-nano-banana-3")
        self.assertEqual(kwargs["contents"], ["A robin"])
        config = kwargs["config"]
        self.assertEqual(config.response_modalities, ["IMAGE"])
        self.assertEqual(config.image_config.aspect_ratio, "1:1")
        self.assertEqual(config.image_config.background, types.Background.TRANSPARENT)
        self.assertEqual(config.http_options.api_version, "v1beta")

    def test_generate_illustration_saves_directly_to_illustration_transparent(self):
        species = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Erithacus rubecula",
            commonNames=["European Robin"],
            genus="Erithacus",
            family="Muscicapidae",
        )
        png_bytes = _make_transparent_png_bytes()
        mock_generate_image = MagicMock(return_value=png_bytes)

        success = generate_illustration(mock_generate_image, species)

        self.assertTrue(success)
        mock_generate_image.assert_called_once()
        prompt_arg = mock_generate_image.call_args.args[0]
        self.assertIn("European Robin", prompt_arg)
        self.assertIn("Erithacus rubecula", prompt_arg)
        self.assertIn("transparent background", prompt_arg)

        species.refresh_from_db()
        self.assertFalse(species.illustration)
        self.assertTrue(species.illustration_transparent)
        self.assertTrue(species.illustration_transparent.name.endswith("_illustration_transparent.png"))

        # Second call should short-circuit without regenerating
        mock_generate_image.reset_mock()
        self.assertTrue(generate_illustration(mock_generate_image, species))
        mock_generate_image.assert_not_called()

        # Cleanup generated test file
        species.illustration_transparent.delete(save=True)


class GenerateIllustrationEndpointTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="illustrator", password="StrongPassword123!")
        self.client.force_authenticate(user=self.user)
        self.species = Species.objects.create(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor="Bellis perennis",
            commonNames=["Common Daisy"],
            genus="Bellis",
            family="Asteraceae",
        )

    @patch("observation.views.GenerateIllustrationView.throttle_classes", [])
    @patch("observation.views.generate_image")
    def test_generate_illustration_endpoint_creates_transparent_illustration(self, mock_generate_image):
        mock_generate_image.return_value = _make_transparent_png_bytes()

        response = self.client.post(f"/api/species/{self.species.id}/generate_illustration/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.species.refresh_from_db()
        self.assertTrue(self.species.illustration_transparent)
        self.assertFalse(self.species.illustration)
        self.assertIsNotNone(response.data["illustration_url"])

        # Cleanup generated test file
        self.species.illustration_transparent.delete(save=True)

    def test_deprecated_generate_transparent_illustration_endpoint_is_removed(self):
        response = self.client.post(f"/api/species/{self.species.id}/generate_transparent_illustration/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


def _make_jpeg_bytes(color=(30, 120, 60)) -> bytes:
    img = Image.new("RGB", (64, 64), color=color)
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


class UserAnchoredIllustrationTests(APITestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()
        self.user_a = User.objects.create_user(username="alice", password="StrongPassword123!")
        self.user_b = User.objects.create_user(username="bob", password="StrongPassword123!")
        # Columba livia is a core species in the 'birds_pigeons' poster
        self.species = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Columba livia",
            commonNames=["Rock Dove"],
            genus="Columba",
            family="Columbidae",
            body_length_cm=33.0,
        )
        self.unseen_species = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Columba palumbus",
            commonNames=["Common Wood Pigeon"],
            genus="Columba",
            family="Columbidae",
            body_length_cm=41.0,
        )
        self.species.illustration_transparent.save(
            "shared_rock_dove.png",
            SimpleUploadedFile("shared_rock_dove.png", _make_transparent_png_bytes(), content_type="image/png"),
            save=True,
        )
        self.unseen_species.illustration_transparent.save(
            "shared_wood_pigeon.png",
            SimpleUploadedFile("shared_wood_pigeon.png", _make_transparent_png_bytes(), content_type="image/png"),
            save=True,
        )

    def tearDown(self):
        gemini_generation.client = None
        self._media_override.disable()
        self._tmp_media.cleanup()

    @patch("generation.gemini.genai.Client")
    def test_generate_image_passes_reference_image_in_contents(self, mock_client_cls):
        png_bytes = _make_transparent_png_bytes()
        mock_part = MagicMock()
        mock_part.inline_data.data = png_bytes
        mock_response = MagicMock()
        mock_response.candidates = [MagicMock(content=MagicMock(parts=[mock_part]))]

        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(_make_jpeg_bytes())
            tmp_path = tmp.name

        try:
            result = gemini_generation.generate_image(
                "Sketch this pigeon", reference_image_path=tmp_path
            )
            self.assertEqual(result, png_bytes)
            kwargs = mock_client.models.generate_content.call_args.kwargs
            self.assertEqual(len(kwargs["contents"]), 2)
            self.assertEqual(kwargs["contents"][0], "Sketch this pigeon")
            self.assertIsInstance(kwargs["contents"][1], Image.Image)
            self.assertEqual(kwargs["config"].image_config.background, types.Background.TRANSPARENT)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_generate_user_illustration_creates_caches_and_resketches(self):
        obs1 = Observation.objects.create(
            user=self.user_a,
            species=self.species,
            type=Species.BIRD_TYPE,
            organ="whole",
            image=SimpleUploadedFile("obs1.jpg", _make_jpeg_bytes((10, 20, 30)), content_type="image/jpeg"),
        )
        obs2 = Observation.objects.create(
            user=self.user_a,
            species=self.species,
            type=Species.BIRD_TYPE,
            organ="whole",
            image=SimpleUploadedFile("obs2.jpg", _make_jpeg_bytes((200, 100, 50)), content_type="image/jpeg"),
        )
        mock_generate_image = MagicMock(return_value=_make_transparent_png_bytes())

        # First call generates anchored on earliest observation (obs1)
        ui = generate_user_illustration(mock_generate_image, self.user_a, self.species)
        self.assertIsNotNone(ui)
        self.assertEqual(ui.source_observation_id, obs1.id)
        self.assertTrue(ui.illustration)
        mock_generate_image.assert_called_once()
        self.assertEqual(mock_generate_image.call_args.kwargs["reference_image_path"], obs1.image.path)
        self.assertIn("Rock Dove", mock_generate_image.call_args.args[0])
        self.assertIn("Columba livia", mock_generate_image.call_args.args[0])

        first_file_name = ui.illustration.name

        # Second call with force=False short-circuits
        mock_generate_image.reset_mock()
        ui_cached = generate_user_illustration(mock_generate_image, self.user_a, self.species)
        self.assertEqual(ui_cached.id, ui.id)
        mock_generate_image.assert_not_called()

        # Re-sketching from obs2 regenerates and cleans up old file
        ui_updated = generate_user_illustration(
            mock_generate_image, self.user_a, self.species, observation=obs2, force=True
        )
        self.assertEqual(ui_updated.id, ui.id)
        self.assertEqual(ui_updated.source_observation_id, obs2.id)
        self.assertNotEqual(ui_updated.illustration.name, first_file_name)
        mock_generate_image.assert_called_once()
        self.assertEqual(mock_generate_image.call_args.kwargs["reference_image_path"], obs2.image.path)

    @patch("observation.views.GenerateUserIllustrationView.throttle_classes", [])
    @patch("observation.views.generate_image")
    def test_user_illustration_endpoint_and_isolation_across_views(self, mock_generate_image):
        mock_generate_image.return_value = _make_transparent_png_bytes()

        # Cannot generate without an observation
        self.client.force_authenticate(user=self.user_a)
        resp_no_obs = self.client.post(f"/api/species/{self.species.id}/generate_user_illustration/")
        self.assertEqual(resp_no_obs.status_code, status.HTTP_400_BAD_REQUEST)

        # Create observations for Alice and Bob
        obs_a1 = Observation.objects.create(
            user=self.user_a,
            species=self.species,
            type=Species.BIRD_TYPE,
            organ="whole",
            image=SimpleUploadedFile("alice1.jpg", _make_jpeg_bytes(), content_type="image/jpeg"),
        )
        obs_a2 = Observation.objects.create(
            user=self.user_a,
            species=self.species,
            type=Species.BIRD_TYPE,
            organ="whole",
            image=SimpleUploadedFile("alice2.jpg", _make_jpeg_bytes(), content_type="image/jpeg"),
        )
        obs_b = Observation.objects.create(
            user=self.user_b,
            species=self.species,
            type=Species.BIRD_TYPE,
            organ="whole",
            image=SimpleUploadedFile("bob1.jpg", _make_jpeg_bytes(), content_type="image/jpeg"),
        )

        # Alice generates her personal illustration
        resp = self.client.post(f"/api/species/{self.species.id}/generate_user_illustration/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp.data["has_user_illustration"])
        self.assertEqual(resp.data["user_illustration_observation_id"], obs_a1.id)
        self.assertIn("user_illustration", resp.data["illustration_url"])
        alice_url = resp.data["illustration_url"]

        # Alice cannot use Bob's observation
        resp_forbidden_obs = self.client.post(
            f"/api/species/{self.species.id}/generate_user_illustration/",
            {"observation_id": obs_b.id, "force": True},
            format="json",
        )
        self.assertEqual(resp_forbidden_obs.status_code, status.HTTP_404_NOT_FOUND)

        # Alice sees her personal illustration on Species List, Species Detail, and Poster
        list_resp = self.client.get("/api/species/bird/")
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(list_resp.data[0]["illustration_url"], alice_url)

        poster_resp = self.client.get("/api/poster/birds_pigeons/")
        self.assertEqual(poster_resp.status_code, status.HTTP_200_OK)
        poster_by_sci = {s["scientific_name"]: s for s in poster_resp.data["species"]}
        self.assertEqual(poster_by_sci["Columba livia"]["illustration_url"], alice_url)
        self.assertTrue(poster_by_sci["Columba livia"]["has_user_illustration"])
        self.assertIn("shared_wood_pigeon", poster_by_sci["Columba palumbus"]["illustration_url"])
        self.assertFalse(poster_by_sci["Columba palumbus"]["has_user_illustration"])

        # Bob still sees the shared illustration (never Alice's sketch!)
        self.client.force_authenticate(user=self.user_b)
        bob_detail = self.client.get(f"/api/species/{self.species.id}/")
        self.assertEqual(bob_detail.status_code, status.HTTP_200_OK)
        self.assertFalse(bob_detail.data["has_user_illustration"])
        self.assertIsNone(bob_detail.data["user_illustration_observation_id"])
        self.assertIn("shared_rock_dove", bob_detail.data["illustration_url"])

        bob_poster = self.client.get("/api/poster/birds_pigeons/")
        bob_poster_by_sci = {s["scientific_name"]: s for s in bob_poster.data["species"]}
        self.assertIn("shared_rock_dove", bob_poster_by_sci["Columba livia"]["illustration_url"])
        self.assertFalse(bob_poster_by_sci["Columba livia"]["has_user_illustration"])

        # Alice re-sketches from obs_a2
        self.client.force_authenticate(user=self.user_a)
        resp_resketch = self.client.post(
            f"/api/species/{self.species.id}/generate_user_illustration/",
            {"observation_id": obs_a2.id, "force": True},
            format="json",
        )
        self.assertEqual(resp_resketch.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_resketch.data["user_illustration_observation_id"], obs_a2.id)
        self.assertNotEqual(resp_resketch.data["illustration_url"], alice_url)

        # Deleting one observation keeps Alice's sketch; deleting the last removes it
        del1 = self.client.delete(f"/api/species/observation/{obs_a1.id}/delete/")
        self.assertEqual(del1.status_code, status.HTTP_204_NO_CONTENT)
        self.assertTrue(
            UserSpeciesIllustration.objects.filter(user=self.user_a, species=self.species).exists()
        )

        del2 = self.client.delete(f"/api/species/observation/{obs_a2.id}/delete/")
        self.assertEqual(del2.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(
            UserSpeciesIllustration.objects.filter(user=self.user_a, species=self.species).exists()
        )


class GeminiClientAndAudioCompressionTests(TestCase):
    def tearDown(self):
        gemini_generation.client = None

    @patch("generation.gemini.time.sleep")
    @patch("generation.gemini.genai.Client")
    def test_generate_text_supports_response_schema_and_retries_transient_errors(
        self, mock_client_cls, mock_sleep
    ):
        from google.genai import errors as genai_errors
        from generation.description_generation import DescriptionResponse

        transient_429 = genai_errors.APIError(429, {"error": {"message": "Rate limit"}})
        transient_503 = genai_errors.APIError(503, {"error": {"message": "Unavailable"}})
        mock_ok = MagicMock(text='{"paragraphs": ["A", "B", "C"]}')

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = [
            transient_429,
            transient_503,
            mock_ok,
        ]
        mock_client_cls.return_value = mock_client

        result = gemini_generation.generate_text(
            "Tell me about robins",
            response_schema=DescriptionResponse,
        )
        self.assertEqual(result, '{"paragraphs": ["A", "B", "C"]}')
        self.assertEqual(mock_client.models.generate_content.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)
        config = mock_client.models.generate_content.call_args.kwargs["config"]
        self.assertEqual(config.response_schema, DescriptionResponse)

    @patch("generation.gemini.time.sleep")
    @patch("generation.gemini.genai.Client")
    def test_generate_text_does_not_retry_non_transient_400_error(
        self, mock_client_cls, mock_sleep
    ):
        from google.genai import errors as genai_errors

        bad_req = genai_errors.APIError(400, {"error": {"message": "Bad request"}})
        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = bad_req
        mock_client_cls.return_value = mock_client

        with self.assertRaises(genai_errors.APIError):
            gemini_generation.generate_text("Bad prompt")

        self.assertEqual(mock_client.models.generate_content.call_count, 1)
        mock_sleep.assert_not_called()

    def test_compress_audio_falls_back_to_wav_when_ffmpeg_unavailable(self):
        wav_bytes = gemini_generation.convert_to_wav(b"\x00\x00" * 2400, "audio/L16;rate=24000")
        with (
            patch("generation.gemini.shutil.which", return_value=None),
            patch("generation.gemini.subprocess.run") as mock_run,
        ):
            out_bytes, ext = gemini_generation.compress_audio_if_available(wav_bytes, ".wav")
        self.assertEqual(ext, ".wav")
        self.assertEqual(out_bytes, wav_bytes)
        mock_run.assert_not_called()

    def test_compress_audio_transcodes_wav_to_mp3_via_ffmpeg(self):
        wav_bytes = gemini_generation.convert_to_wav(b"\x00\x00" * 2400, "audio/L16;rate=24000")
        fake_mp3 = b"ID3fake-compressed-mp3-bytes"
        completed = subprocess.CompletedProcess(
            args=["/usr/bin/ffmpeg"],
            returncode=0,
            stdout=fake_mp3,
            stderr=b"",
        )
        with (
            patch("generation.gemini.shutil.which", return_value="/usr/bin/ffmpeg"),
            patch("generation.gemini.subprocess.run", return_value=completed) as mock_run,
        ):
            out_bytes, ext = gemini_generation.compress_audio_if_available(wav_bytes, ".wav")

        self.assertEqual(ext, ".mp3")
        self.assertEqual(out_bytes, fake_mp3)
        mock_run.assert_called_once_with(
            [
                "/usr/bin/ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "wav",
                "-i",
                "pipe:0",
                "-codec:a",
                "libmp3lame",
                "-b:a",
                "64k",
                "-f",
                "mp3",
                "pipe:1",
            ],
            input=wav_bytes,
            capture_output=True,
            timeout=30,
        )

    def test_compress_audio_falls_back_to_wav_on_ffmpeg_nonzero_exit(self):
        wav_bytes = gemini_generation.convert_to_wav(b"\x00\x00" * 2400, "audio/L16;rate=24000")
        failed = subprocess.CompletedProcess(
            args=["/usr/bin/ffmpeg"],
            returncode=1,
            stdout=b"",
            stderr=b"Unknown encoder 'libmp3lame'",
        )
        with (
            patch("generation.gemini.shutil.which", return_value="/usr/bin/ffmpeg"),
            patch("generation.gemini.subprocess.run", return_value=failed),
        ):
            out_bytes, ext = gemini_generation.compress_audio_if_available(wav_bytes, ".wav")

        self.assertEqual(ext, ".wav")
        self.assertEqual(out_bytes, wav_bytes)

    def test_compress_audio_falls_back_to_wav_on_ffmpeg_timeout(self):
        wav_bytes = gemini_generation.convert_to_wav(b"\x00\x00" * 2400, "audio/L16;rate=24000")
        with (
            patch("generation.gemini.shutil.which", return_value="/usr/bin/ffmpeg"),
            patch(
                "generation.gemini.subprocess.run",
                side_effect=subprocess.TimeoutExpired(cmd="ffmpeg", timeout=30),
            ),
        ):
            out_bytes, ext = gemini_generation.compress_audio_if_available(wav_bytes, ".wav")

        self.assertEqual(ext, ".wav")
        self.assertEqual(out_bytes, wav_bytes)

    def test_compress_audio_skips_non_wav_or_non_riff_bytes(self):
        fake_mp3 = b"ID3already-mp3"
        with (
            patch("generation.gemini.shutil.which") as mock_which,
            patch("generation.gemini.subprocess.run") as mock_run,
        ):
            out_bytes, ext = gemini_generation.compress_audio_if_available(fake_mp3, ".mp3")
            self.assertEqual((out_bytes, ext), (fake_mp3, ".mp3"))

            out_bytes2, ext2 = gemini_generation.compress_audio_if_available(b"NOTRIFF", ".wav")
            self.assertEqual((out_bytes2, ext2), (b"NOTRIFF", ".wav"))

        mock_which.assert_not_called()
        mock_run.assert_not_called()

    @patch("generation.gemini.shutil.which", return_value="/usr/bin/ffmpeg")
    @patch("generation.gemini.subprocess.run")
    @patch("generation.gemini.genai.Client")
    def test_generate_audio_returns_compressed_mp3_when_ffmpeg_available(
        self, mock_client_cls, mock_run, _mock_which
    ):
        wav_bytes = gemini_generation.convert_to_wav(b"\x00\x00" * 1200, "audio/L16;rate=24000")
        fake_mp3 = b"ID3fake-mp3-stream"
        mock_run.return_value = subprocess.CompletedProcess(
            args=["/usr/bin/ffmpeg"], returncode=0, stdout=fake_mp3, stderr=b""
        )
        mock_part = MagicMock()
        mock_part.inline_data.data = wav_bytes
        mock_part.inline_data.mime_type = "audio/wav"
        mock_response = MagicMock()
        mock_response.candidates = [MagicMock(content=MagicMock(parts=[mock_part]))]

        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client

        out_bytes, ext = gemini_generation.generate_audio(
            "European Robin. A bold little songbird.",
            style="composed 19th-century naturalist",
        )
        self.assertEqual(ext, ".mp3")
        self.assertEqual(out_bytes, fake_mp3)
        mock_run.assert_called_once()

    @patch("generation.gemini.shutil.which", return_value=None)
    @patch("generation.gemini.genai.Client")
    def test_generate_audio_decodes_wav_and_falls_back_cleanly(self, mock_client_cls, _mock_which):
        wav_bytes = gemini_generation.convert_to_wav(b"\x00\x00" * 1200, "audio/L16;rate=24000")
        mock_part = MagicMock()
        mock_part.inline_data.data = wav_bytes
        mock_part.inline_data.mime_type = "audio/wav"
        mock_response = MagicMock()
        mock_response.candidates = [MagicMock(content=MagicMock(parts=[mock_part]))]

        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client

        out_bytes, ext = gemini_generation.generate_audio(
            "European Robin. A bold little songbird.",
            style="composed 19th-century naturalist",
        )
        self.assertEqual(ext, ".wav")
        self.assertEqual(out_bytes, wav_bytes)
        config = mock_client.models.generate_content.call_args.kwargs["config"]
        self.assertEqual(config.http_options.api_version, "v1beta")
        self.assertIsNone(config.speech_config.language_code)

    @patch("generation.gemini.shutil.which", return_value=None)
    @patch("generation.gemini.genai.Client")
    def test_generate_audio_sets_v1beta_and_language_code(self, mock_client_cls, _mock_which):
        wav_bytes = gemini_generation.convert_to_wav(b"\x00\x00" * 1200, "audio/L16;rate=24000")
        mock_part = MagicMock()
        mock_part.inline_data.data = wav_bytes
        mock_part.inline_data.mime_type = "audio/wav"
        mock_response = MagicMock()
        mock_response.candidates = [MagicMock(content=MagicMock(parts=[mock_part]))]

        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client

        for lang, sample_text in (
            ("en", "European Robin (Erithacus rubecula). A bold little songbird."),
            ("fr", "Rouge-gorge familier (Erithacus rubecula). Un petit passereau familier."),
        ):
            with self.subTest(language_code=lang):
                out_bytes, ext = gemini_generation.generate_audio(
                    sample_text,
                    style="composed 19th-century naturalist",
                    language_code=lang,
                )
                self.assertEqual(ext, ".wav")
                self.assertEqual(out_bytes, wav_bytes)
                config = mock_client.models.generate_content.call_args.kwargs["config"]
                self.assertEqual(config.http_options.api_version, "v1beta")
                self.assertEqual(config.speech_config.language_code, lang)


class WikipediaUtilsTests(TestCase):
    @patch("generation.utils.requests.get")
    def test_is_wikipedia_species_page_sets_timeout_and_user_agent(self, mock_get):
        from generation import utils as gen_utils

        mock_resp = MagicMock()
        mock_resp.text = (
            '<table class="infobox"><a href="/wiki/Taxonomy">Scientific classification</a></table>'
        )
        mock_get.return_value = mock_resp

        fake_page = MagicMock(url="https://en.wikipedia.org/wiki/Erithacus_rubecula")
        self.assertTrue(gen_utils.is_wikipedia_species_page(fake_page))
        call_kwargs = mock_get.call_args.kwargs
        self.assertEqual(call_kwargs["timeout"], 10)
        self.assertIn("User-Agent", call_kwargs["headers"])
        self.assertIn("NatureGO", call_kwargs["headers"]["User-Agent"])

    @patch("generation.utils.wikipedia.page")
    def test_get_wikipedia_species_page_handles_disambiguation_redirect_and_request_errors(
        self, mock_wiki_page
    ):
        import requests
        import wikipedia
        from generation import utils as gen_utils

        for exc in (
            wikipedia.exceptions.DisambiguationError("Robin", ["European robin", "American robin"]),
            wikipedia.exceptions.RedirectError("Old name"),
            wikipedia.exceptions.PageError("Missing"),
            requests.RequestException("network timeout"),
        ):
            mock_wiki_page.side_effect = exc
            self.assertEqual(
                gen_utils.get_wikipedia_species_page("Robin", "Erithacus rubecula"),
                "",
            )


class DescriptionGenerationTests(TestCase):
    def test_summary_v9_is_gender_neutral(self):
        from generation.prompts import description_prompt

        self.assertIn("their logbook", description_prompt.summary_v9)
        self.assertNotIn("his logbook", description_prompt.summary_v9)

    @patch("generation.description_generation.utils.get_wikipedia_species_page", return_value="")
    def test_generate_descriptions_handles_empty_common_names_empty_material_and_pydantic_schema(
        self, _mock_wiki
    ):
        import json
        from generation.description_generation import (
            DescriptionResponse,
            generate_descriptions,
        )

        species = Species(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Alcedo atthis",
            commonNames=[],
            genus="Alcedo",
            family="Alcedinidae",
        )

        captured = {}

        def fake_generate_text(contents, response_schema=None):
            captured["prompt"] = contents[0]
            captured["schema"] = response_schema
            return json.dumps({
                "paragraphs": [
                    "Today, I observed a flash of turquoise by the stream.",
                    "It dives headfirst for minnows.",
                    "A true jewel of the riverbank.",
                ]
            })

        descriptions, raw = generate_descriptions(fake_generate_text, species)
        self.assertEqual(captured["schema"], DescriptionResponse)
        self.assertIn("Alcedo atthis", captured["prompt"])
        self.assertIn("established natural history knowledge", captured["prompt"])
        self.assertEqual(len(descriptions), 3)
        self.assertTrue(descriptions[0].startswith("[DATE], I observed"))
        self.assertTrue(raw)

    def test_generate_descriptions_returns_empty_list_on_failure(self):
        from generation.description_generation import generate_descriptions

        species = Species(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor="Bellis perennis",
            commonNames=[],
            genus="Bellis",
            family="Asteraceae",
        )

        def failing_generate_text(contents, response_schema=None):
            raise ValueError("API error")

        descs, raw = generate_descriptions(failing_generate_text, species, material="Daisy facts")
        self.assertEqual(descs, [])
        self.assertIsInstance(descs, list)
        self.assertEqual(raw, "")

        # Malformed JSON also returns ([], "")
        descs_bad, raw_bad = generate_descriptions(
            lambda contents: "{bad json",
            species,
            material="Daisy facts",
        )
        self.assertEqual(descs_bad, [])
        self.assertEqual(raw_bad, "")


class QuestionGenerationTests(TestCase):
    def test_question_prompt_few_shot_json_blocks_are_valid_and_unambiguous(self):
        import json
        import re
        from generation.prompts import question_prompt

        blocks = re.findall(r"```json\s*(.*?)\s*```", question_prompt.question_prompt_few_shot, re.S)
        self.assertEqual(len(blocks), 2)
        for block in blocks:
            parsed = json.loads(block)
            self.assertIsInstance(parsed, list)
            for item in parsed:
                self.assertIn("question", item)
                self.assertGreaterEqual(len(item["choices"]), 2)
                self.assertTrue(0 <= item["correct_choice"] < len(item["choices"]))

        # Verify Edelweiss family question does not ambiguously list both Daisy and Sunflower
        edelweiss_qs = json.loads(blocks[0])
        family_q = edelweiss_qs[2]
        choices_lower = [c.lower() for c in family_q["choices"]]
        self.assertFalse(
            any("daisy" in c for c in choices_lower) and any("sunflower" in c for c in choices_lower)
        )

    def test_generate_questions_handles_dollar_signs_and_validates_bounds(self):
        import json
        from generation.question_generation import QuizQuestion, generate_questions

        species = Species(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor="Leontopodium nivale",
            commonNames=[],
            genus="Leontopodium",
            family="Asteraceae",
        )

        captured = {}

        def fake_generate_text(contents, response_schema=None):
            captured["prompt"] = contents[0]
            captured["schema"] = response_schema
            return json.dumps([
                {
                    "question": "Valid question?",
                    "choices": ["Alpha", "Beta", "Gamma"],
                    "correct_choice": 1,
                },
                {
                    "question": "Out of bounds positive?",
                    "choices": ["A", "B"],
                    "correct_choice": 5,
                },
                {
                    "question": "Out of bounds negative?",
                    "choices": ["A", "B"],
                    "correct_choice": -1,
                },
                {
                    "question": "Too few choices?",
                    "choices": ["Only one"],
                    "correct_choice": 0,
                },
                {
                    "question": "Boolean choice?",
                    "choices": ["A", "B"],
                    "correct_choice": True,
                },
            ])

        material_with_dollars = "Historically traded for $50 per specimen ($invalid_var and $$)."
        questions, _ = generate_questions(
            fake_generate_text,
            species,
            material=material_with_dollars,
        )

        self.assertEqual(captured["schema"], list[QuizQuestion])
        self.assertIn("$50", captured["prompt"])
        self.assertIn("Leontopodium nivale", captured["prompt"])
        self.assertEqual(len(questions), 1)
        self.assertEqual(questions[0]["question"], "Valid question?")
        self.assertEqual(questions[0]["correct_choice"], 1)


class AudioDescriptionAndSpeciesSizeTests(TestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    def test_clean_transcript_text_strips_date_placeholders(self):
        from generation.audio_description_generation import clean_transcript_text

        self.assertEqual(
            clean_transcript_text("[DATE], I encountered a bright robin."),
            "I encountered a bright robin.",
        )
        self.assertEqual(
            clean_transcript_text("[DATE], while walking by the marsh, I heard its call."),
            "While walking by the marsh, I heard its call.",
        )
        self.assertEqual(
            clean_transcript_text("On [DATE], we catalogued a rare beetle."),
            "We catalogued a rare beetle.",
        )
        self.assertEqual(
            clean_transcript_text("Spotted on [DATE] near the oak tree."),
            "Spotted near the oak tree.",
        )

    @patch("generation.audio_description_generation.gemini.generate_audio")
    def test_generate_audio_description_strips_date_and_uses_naturalist_style(self, mock_gen_audio):
        from generation.audio_description_generation import (
            NATURALIST_STYLE_DIRECTION,
            generate_audio_description,
        )

        mock_gen_audio.return_value = (b"ID3fake-mp3-bytes", ".mp3")
        species = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Erithacus rubecula",
            commonNames=["European Robin"],
            genus="Erithacus",
            family="Muscicapidae",
            descriptions=["[DATE], I noticed this bold little songbird in the hedgerow."],
        )

        ok = generate_audio_description(species)
        self.assertTrue(ok)
        mock_gen_audio.assert_called_once()
        sent_text = mock_gen_audio.call_args.args[0]
        sent_style = mock_gen_audio.call_args.kwargs["style"]
        self.assertNotIn("[DATE]", sent_text)
        self.assertIn("European Robin (Erithacus rubecula).", sent_text)
        self.assertIn("I noticed this bold little songbird", sent_text)
        self.assertEqual(sent_style, NATURALIST_STYLE_DIRECTION)
        self.assertEqual(mock_gen_audio.call_args.kwargs["language_code"], "en")
        species.refresh_from_db()
        self.assertTrue(species.audio_description.name.endswith(".mp3"))

    @patch("generation.species_data_generation.generate_text")
    def test_species_size_validates_range_and_catches_api_errors(self, mock_gen_text):
        from generation.species_data_generation import (
            generate_bird_size,
            generate_insect_size,
        )

        mock_gen_text.return_value = '{"body_length_cm": 25}'
        self.assertEqual(generate_bird_size("American Robin"), 25.0)

        mock_gen_text.return_value = '{"body_length_cm": 0.7}'
        self.assertEqual(generate_insect_size("Seven-spot Ladybird"), 0.7)

        for bad_payload in (
            '{"body_length_cm": 0}',
            '{"body_length_cm": -5}',
            '{"body_length_cm": 500}',
            '{"body_length_cm": 9999}',
            '{"body_length_cm": true}',
            '{"body_length_cm": null}',
            "not json",
        ):
            mock_gen_text.return_value = bad_payload
            self.assertIsNone(generate_bird_size("Test Bird"))
            self.assertIsNone(generate_insect_size("Test Insect"))

        mock_gen_text.side_effect = RuntimeError("Gemini outage")
        self.assertIsNone(generate_bird_size("Test Bird"))
        self.assertIsNone(generate_insect_size("Test Insect"))


class SketchPromptAndRarityPromptTests(TestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()
        self.user = User.objects.create_user(username="sketch_prompt_user", password="StrongPassword123!")

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    def test_user_anchored_prompt_v3_parameterizes_by_species_type(self):
        bird = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Erithacus rubecula",
            commonNames=["European Robin"],
            genus="Erithacus",
            family="Muscicapidae",
        )
        plant = Species.objects.create(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor="Ophrys apifera",
            commonNames=["Bee Orchid"],
            genus="Ophrys",
            family="Orchidaceae",
        )
        insect = Species.objects.create(
            type=Species.INSECT_TYPE,
            scientificNameWithoutAuthor="Aglais io",
            commonNames=["Peacock Butterfly"],
            genus="Aglais",
            family="Nymphalidae",
        )

        prompts = {}
        for sp in (bird, plant, insect):
            Observation.objects.create(
                user=self.user,
                species=sp,
                type=sp.type,
                organ="whole",
                image=SimpleUploadedFile(f"{sp.type}.jpg", _make_jpeg_bytes(), content_type="image/jpeg"),
            )
            mock_gen = MagicMock(return_value=_make_transparent_png_bytes())
            generate_user_illustration(mock_gen, self.user, sp)
            prompts[sp.type] = mock_gen.call_args.args[0]

        self.assertIn("plumage reference", prompts[Species.BIRD_TYPE])
        self.assertIn("feathers", prompts[Species.BIRD_TYPE])
        self.assertIn("perch", prompts[Species.BIRD_TYPE])

        self.assertNotIn("plumage", prompts[Species.PLANT_TYPE])
        self.assertNotIn("feathers", prompts[Species.PLANT_TYPE])
        self.assertIn("foliage and petals reference", prompts[Species.PLANT_TYPE])
        self.assertIn("leaves", prompts[Species.PLANT_TYPE])
        self.assertIn("stem", prompts[Species.PLANT_TYPE])

        self.assertNotIn("plumage", prompts[Species.INSECT_TYPE])
        self.assertNotIn("feathers", prompts[Species.INSECT_TYPE])
        self.assertIn("wings and markings reference", prompts[Species.INSECT_TYPE])
        self.assertIn("chitin and antennae", prompts[Species.INSECT_TYPE])
        self.assertIn("twig or leaf", prompts[Species.INSECT_TYPE])

    def test_rarity_prompt_calibration_anchors_and_schema(self):
        import json
        from generation.prompts.rarity_prompt import OBSERVATION_RARITY_PROMPT
        from generation.rarity_generation import (
            RarityRatingResponse,
            get_or_create_regional_rarity,
        )

        # No duplicate woodpecker entries across charisma levels
        self.assertEqual(OBSERVATION_RARITY_PROMPT.lower().count("woodpecker"), 1)
        # Includes insect anchors & plant habitat/bloom guidance
        self.assertIn("IMPORTANT FOR PLANTS", OBSERVATION_RARITY_PROMPT)
        self.assertIn("blooming", OBSERVATION_RARITY_PROMPT.lower())
        self.assertIn("stag beetles", OBSERVATION_RARITY_PROMPT.lower())
        self.assertIn("praying mantis", OBSERVATION_RARITY_PROMPT.lower())

        species = Species.objects.create(
            type=Species.INSECT_TYPE,
            scientificNameWithoutAuthor="Lucanus cervus",
            commonNames=["European Stag Beetle"],
            genus="Lucanus",
            family="Lucanidae",
        )
        captured = {}

        def fake_generate_text(contents, response_schema=None):
            captured["schema"] = response_schema
            return json.dumps({
                "local_scarcity": 3.5,
                "encounter_difficulty": 4.0,
                "charisma": 5.0,
                "is_vagrant": False,
                "reason": "An iconic twilight woodland beetle.",
            })

        rr = get_or_create_regional_rarity(
            species,
            location={"latitude": 48.85, "longitude": 2.35},
            generate_text_fn=fake_generate_text,
        )
        self.assertIsNotNone(rr)
        self.assertEqual(captured["schema"], RarityRatingResponse)


class BilingualGenerationTests(TestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    @patch("generation.utils.requests.get")
    @patch("generation.utils.wikipedia.set_lang")
    @patch("generation.utils.wikipedia.page")
    def test_wikipedia_lookup_fr_tries_french_then_falls_back_to_english(
        self, mock_page, mock_set_lang, mock_get
    ):
        import wikipedia
        from generation import utils as gen_utils

        fr_page = MagicMock(
            url="https://fr.wikipedia.org/wiki/Erithacus_rubecula",
            content="Le Rouge-gorge familier est un passereau.",
        )
        en_page = MagicMock(
            url="https://en.wikipedia.org/wiki/Erithacus_rubecula",
            content="The European robin is a small insectivorous passerine.",
        )

        # Case 1: French page found on first try
        mock_page.return_value = fr_page
        mock_get.return_value = MagicMock(
            text='<table class="infobox_v2"><tr><th>Classification</th><td>Règne Animalia</td></tr></table>'
        )
        content = gen_utils.get_wikipedia_species_page(
            "European Robin", "Erithacus rubecula", language="fr"
        )
        self.assertEqual(content, fr_page.content)
        self.assertEqual(mock_set_lang.call_args_list[0].args, ("fr",))
        self.assertEqual(mock_set_lang.call_args_list[-1].args, ("en",))

        # Case 2: French page missing -> falls back cleanly to English Wikipedia
        mock_set_lang.reset_mock()
        call_langs = []

        def fake_set_lang(lang):
            call_langs.append(lang)

        def fake_page(query, auto_suggest=False):
            if call_langs and call_langs[-1] == "fr":
                raise wikipedia.exceptions.PageError(query)
            return en_page

        mock_set_lang.side_effect = fake_set_lang
        mock_page.side_effect = fake_page
        mock_get.return_value = MagicMock(
            text='<table class="infobox"><a href="/wiki/Taxonomy">Scientific classification</a></table>'
        )

        fallback_content = gen_utils.get_wikipedia_species_page(
            "European Robin", "Erithacus rubecula", language="fr"
        )
        self.assertEqual(fallback_content, en_page.content)
        self.assertIn("fr", call_langs)
        self.assertIn("en", call_langs)
        self.assertEqual(call_langs[-1], "en")

    @patch("generation.description_generation.utils.get_wikipedia_species_page", return_value="")
    def test_generate_descriptions_fr_uses_french_prompt_and_returns_common_name(
        self, _mock_wiki
    ):
        import json
        from generation.description_generation import (
            LocalizedDescriptionResponse,
            extract_localized_common_name,
            generate_descriptions,
        )

        species = Species(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Erithacus rubecula",
            commonNames=["European Robin"],
            genus="Erithacus",
            family="Muscicapidae",
        )
        captured = {}

        def fake_generate_text(contents, response_schema=None):
            captured["prompt"] = contents[0]
            captured["schema"] = response_schema
            return json.dumps({
                "common_name": "Rouge-gorge familier",
                "paragraphs": [
                    "Aujourd'hui, j'ai remarqué son plastron roux près du sentier.",
                    "Son chant cristallin résonne même au cœur de l'hiver.",
                    "Il suit volontiers le jardinier pour saisir quelques vers.",
                ],
            })

        descriptions, raw = generate_descriptions(
            fake_generate_text, species, language="fr"
        )
        self.assertEqual(captured["schema"], LocalizedDescriptionResponse)
        self.assertIn("français naturel", captured["prompt"])
        self.assertIn("ornithologue", captured["prompt"])
        self.assertEqual(len(descriptions), 3)
        self.assertTrue(descriptions[0].startswith("[DATE], j'ai remarqué"))
        self.assertEqual(extract_localized_common_name(raw), "Rouge-gorge familier")

    def test_question_prompt_fr_few_shot_json_blocks_and_generation(self):
        import json
        import re
        from generation.prompts import question_prompt
        from generation.question_generation import generate_questions

        blocks = re.findall(
            r"```json\s*(.*?)\s*```", question_prompt.question_prompt_few_shot_fr, re.S
        )
        self.assertEqual(len(blocks), 2)
        for block in blocks:
            parsed = json.loads(block)
            self.assertEqual(len(parsed), 3)
            for item in parsed:
                self.assertIn(item["difficulty"], ("Easy", "Medium", "Hard"))
                self.assertTrue(0 <= item["correct_choice"] < len(item["choices"]))

        species = Species(
            type=Species.PLANT_TYPE,
            scientificNameWithoutAuthor="Bellis perennis",
            commonNames=["Common Daisy"],
            genus="Bellis",
            family="Asteraceae",
        )
        captured = {}

        def fake_generate_text(contents, response_schema=None):
            captured["prompt"] = contents[0]
            return json.dumps([
                {
                    "question": "Où pousse le plus souvent la pâquerette ?",
                    "choices": ["Dans les pelouses", "En haute mer", "Dans les grottes"],
                    "correct_choice": 0,
                    "paragraph_index": 0,
                    "difficulty": "Easy",
                }
            ])

        questions, _ = generate_questions(
            fake_generate_text,
            species,
            material="[Paragraph 0]\nLa pâquerette fleurit dans les pelouses.",
            language="fr",
        )
        self.assertIn("français naturel", captured["prompt"])
        self.assertEqual(len(questions), 1)
        self.assertEqual(questions[0]["question"], "Où pousse le plus souvent la pâquerette ?")

    @patch("generation.audio_description_generation.gemini.generate_audio")
    def test_generate_audio_description_fr_isolates_from_english(self, mock_gen_audio):
        from generation.audio_description_generation import (
            NATURALIST_STYLE_DIRECTION_FR,
            generate_audio_description,
        )
        from observation.models import SpeciesTranslation

        species = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Alcedo atthis",
            commonNames=["Common Kingfisher"],
            genus="Alcedo",
            family="Alcedinidae",
            descriptions=["English kingfisher note."],
        )
        translation = SpeciesTranslation.objects.create(
            species=species,
            language="fr",
            common_names=["Martin-pêcheur d'Europe"],
            descriptions=["Le [DATE], un éclair turquoise a rasé la rivière."],
        )
        mock_gen_audio.return_value = (b"ID3-fr-bytes", ".mp3")

        ok = generate_audio_description(species, language="fr")
        self.assertTrue(ok)
        call_args = mock_gen_audio.call_args
        self.assertEqual(call_args.kwargs["style"], NATURALIST_STYLE_DIRECTION_FR)
        self.assertEqual(call_args.kwargs["language_code"], "fr")
        self.assertIn("Martin-pêcheur d'Europe (Alcedo atthis)", call_args.args[0])
        self.assertNotIn("[DATE]", call_args.args[0])

        translation.refresh_from_db()
        species.refresh_from_db()
        self.assertTrue(translation.audio_description.name.endswith("_fr.mp3"))
        self.assertFalse(bool(species.audio_description))

    def test_rate_observation_rarity_fr_fresh_and_cached_translation(self):
        import json
        from django.contrib.auth import get_user_model
        from django.core.files.uploadedfile import SimpleUploadedFile
        from generation.rarity_generation import (
            BilingualRarityRatingResponse,
            TranslatedRarityReasonResponse,
            rate_observation_rarity,
        )
        from observation.models import Observation, RegionalRarity

        User = get_user_model()
        user = User.objects.create_user(username="rarity_fr_user", password="StrongPassword123!")
        species = Species.objects.create(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor="Upupa epops",
            commonNames=["Eurasian Hoopoe"],
            genus="Upupa",
            family="Upupidae",
        )
        obs = Observation.objects.create(
            user=user,
            species=species,
            type=Species.BIRD_TYPE,
            organ="whole",
            image=SimpleUploadedFile("h.jpg", b"img", content_type="image/jpeg"),
            location={"latitude": 48.85, "longitude": 2.35},
        )

        # Case 1: Fresh rating in FR populates both EN reason and FR translation
        schemas = []

        def fake_bilingual(prompt, response_schema=None):
            schemas.append(response_schema)
            return json.dumps({
                "local_scarcity": 3.5,
                "encounter_difficulty": 3.5,
                "charisma": 5.0,
                "is_vagrant": False,
                "reason": "A striking crested migrant seldom encountered this far north.",
                "reason_fr": "Un migrateur huppé spectaculaire, peu courant si haut vers le nord.",
            })

        rate_observation_rarity(obs, generate_text_fn=fake_bilingual, language="fr")
        obs.refresh_from_db()
        self.assertEqual(schemas[0], BilingualRarityRatingResponse)
        self.assertEqual(
            obs.regional_rarity.reason,
            "A striking crested migrant seldom encountered this far north.",
        )
        self.assertEqual(
            obs.get_rarity_reason("fr"),
            "Un migrateur huppé spectaculaire, peu courant si haut vers le nord.",
        )
        self.assertEqual(
            obs.get_rarity_reason("en"),
            "A striking crested migrant seldom encountered this far north.",
        )

        # Case 2: Existing English-only RegionalRarity gets FR translation without overwriting EN
        rr = obs.regional_rarity
        rr.reason_translations = {}
        rr.save(update_fields=["reason_translations"])

        schemas.clear()

        def fake_translate(prompt, response_schema=None):
            schemas.append(response_schema)
            return json.dumps({
                "reason": "Un oiseau huppé remarquable, rarement observé dans le nord.",
            })

        rate_observation_rarity(obs, generate_text_fn=fake_translate, language="fr")
        rr.refresh_from_db()
        self.assertEqual(schemas[0], TranslatedRarityReasonResponse)
        self.assertEqual(
            rr.reason,
            "A striking crested migrant seldom encountered this far north.",
        )
        self.assertEqual(
            rr.reason_translations.get("fr"),
            "Un oiseau huppé remarquable, rarement observé dans le nord.",
        )



