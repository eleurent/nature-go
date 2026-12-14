from io import BytesIO
import os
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
