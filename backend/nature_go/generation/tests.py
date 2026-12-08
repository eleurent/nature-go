from io import BytesIO
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from google.genai import types
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from generation import gemini as gemini_generation
from generation.illustration_generation import generate_illustration
from observation.models import Species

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
