from io import StringIO
import tempfile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.contrib.auth.models import User
from observation.models import Species, Observation, UserSpeciesIllustration
from university.models import MultipleChoiceQuestion
from unittest.mock import patch, MagicMock, ANY, call
from django.core.files.base import ContentFile
from PIL import Image
from io import BytesIO

# Helper function to create species with specific content for testing
def create_species_with_content(name, has_illustration=False, has_illustration_transparent=False, has_description=False, has_quiz=False, type=Species.PLANT_TYPE):
    species = Species.objects.create(
        scientificNameWithoutAuthor=f"{name} scientific",
        commonNames=[name],
        type=type
    )

    if has_illustration:
        img = Image.new('RGB', (60, 30), color='red')
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        species.illustration.save(f'{name}_dummy.png', ContentFile(buffer.getvalue()), save=False)

    if has_illustration_transparent:
        img_trans = Image.new('RGBA', (60, 30), color=(0, 255, 0, 0)) # Transparent green
        buffer_trans = BytesIO()
        img_trans.save(buffer_trans, format='PNG')
        species.illustration_transparent.save(f'{name}_dummy_transparent.png', ContentFile(buffer_trans.getvalue()), save=False)

    if has_description:
        species.descriptions = ['Test description for ' + name]
        # To test audio description deletion as well, one could add:
        # species.audio_description.save('dummy_audio.mp3', ContentFile(b"dummy audio data"), save=False)

    species.save() # Save once after all file/field manipulations that don't auto-save

    if has_quiz:
        MultipleChoiceQuestion.objects.create(
            species=species,
            question=f"What is {name}?",
            choices=["Choice A", "Choice B"],
            correct_choice=0
        )
    return species


class DeleteContentCommandTests(TestCase):
    def test_delete_all_no_flags(self):
        species = create_species_with_content("TestSpecies1", has_illustration=True, has_illustration_transparent=True, has_description=True, has_quiz=True)
        # Ensure an observation exists if the command filters by observed species (delete_content does not, but good practice)
        user = User.objects.create_user(username='del_test_user_1', password='password')
        Observation.objects.create(user=user, species=species, image='obs1.jpg', datetime='2023-01-01T00:00:00Z')

        call_command('delete_content')
        species.refresh_from_db()
        self.assertFalse(species.illustration)
        self.assertFalse(species.illustration_transparent)
        self.assertEqual(species.descriptions, [])
        # self.assertFalse(species.audio_description) # If testing audio description
        self.assertFalse(MultipleChoiceQuestion.objects.filter(species=species).exists())

    def test_delete_illustrations_only(self):
        species = create_species_with_content("TestSpecies2", has_illustration=True, has_illustration_transparent=True, has_description=True, has_quiz=True)
        call_command('delete_content', '--illustrations')
        species.refresh_from_db()
        self.assertFalse(species.illustration)
        self.assertFalse(species.illustration_transparent)
        self.assertTrue(species.descriptions)
        self.assertTrue(MultipleChoiceQuestion.objects.filter(species=species).exists())

    def test_delete_illustrations_dry_run(self):
        species = create_species_with_content("TestSpeciesDryRun", has_illustration=True, has_illustration_transparent=True, has_description=True, has_quiz=True)
        out = StringIO()
        call_command('delete_content', '--illustrations', '--dry-run', stdout=out)
        species.refresh_from_db()
        self.assertTrue(species.illustration)
        self.assertTrue(species.illustration_transparent)
        self.assertTrue(species.descriptions)
        self.assertTrue(MultipleChoiceQuestion.objects.filter(species=species).exists())
        output = out.getvalue()
        self.assertIn("[DRY RUN]", output)

    def test_delete_illustrations_transparent_only(self):
        species = create_species_with_content("TestSpecies3", has_illustration=True, has_illustration_transparent=True, has_description=True, has_quiz=True)
        call_command('delete_content', '--illustrations-transparent')
        species.refresh_from_db()
        self.assertTrue(species.illustration)
        self.assertFalse(species.illustration_transparent)
        self.assertTrue(species.descriptions)
        self.assertTrue(MultipleChoiceQuestion.objects.filter(species=species).exists())

    def test_delete_descriptions_only(self):
        species = create_species_with_content("TestSpecies4", has_illustration=True, has_illustration_transparent=True, has_description=True, has_quiz=True)
        call_command('delete_content', '--descriptions')
        species.refresh_from_db()
        self.assertTrue(species.illustration)
        self.assertTrue(species.illustration_transparent)
        self.assertEqual(species.descriptions, [])
        self.assertTrue(MultipleChoiceQuestion.objects.filter(species=species).exists())

    def test_delete_quiz_only(self):
        species = create_species_with_content("TestSpecies5", has_illustration=True, has_illustration_transparent=True, has_description=True, has_quiz=True)
        call_command('delete_content', '--quiz')
        species.refresh_from_db()
        self.assertTrue(species.illustration)
        self.assertTrue(species.illustration_transparent)
        self.assertTrue(species.descriptions)
        self.assertFalse(MultipleChoiceQuestion.objects.filter(species=species).exists())

    def test_delete_multiple_flags(self):
        species = create_species_with_content("TestSpecies6", has_illustration=True, has_illustration_transparent=True, has_description=True, has_quiz=True)
        call_command('delete_content', '--illustrations', '--quiz')
        species.refresh_from_db()
        self.assertFalse(species.illustration)
        self.assertFalse(species.illustration_transparent)
        self.assertTrue(species.descriptions)
        self.assertFalse(MultipleChoiceQuestion.objects.filter(species=species).exists())

    def test_delete_non_existent_content(self):
        species = create_species_with_content("TestSpecies7", has_illustration=False, has_illustration_transparent=False, has_description=False, has_quiz=False)
        out = StringIO()
        call_command('delete_content', '--illustrations', '--descriptions', '--quiz', '--illustrations-transparent', stdout=out)
        species.refresh_from_db()
        self.assertFalse(species.illustration)
        self.assertFalse(species.illustration_transparent)
        self.assertEqual(species.descriptions, [])
        self.assertFalse(MultipleChoiceQuestion.objects.filter(species=species).exists())

        output = out.getvalue()
        self.assertIn("No illustrations found to delete.", output)
        self.assertIn("No transparent illustrations found to delete.", output)
        self.assertIn("No descriptions found to delete.", output)
        self.assertIn("No quiz questions found to delete.", output)


class GenerateContentCommandTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='gentestuser', password='password')
        self.observed_species = Species.objects.create(
            scientificNameWithoutAuthor='Generatorus testus',
            commonNames=['Generator Test Species'],
            type=Species.PLANT_TYPE,
        )
        Observation.objects.create(user=self.user, species=self.observed_species, image='gen_test.jpg', datetime='2023-01-01T00:00:00Z')

    def _get_dummy_image_bytes(self, color=(0, 255, 0, 128)):
        img = Image.new('RGBA', (60, 30), color=color)
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        return buffer.getvalue()

    @patch('observation.management.commands.generate_content.generate_questions')
    @patch('observation.management.commands.generate_content.generate_descriptions')
    @patch('observation.management.commands.generate_content.generate_illustration')
    @patch('observation.management.commands.generate_content.gemini_generate_text_func')
    @patch('observation.management.commands.generate_content.generate_image')
    def test_generate_all_no_flags(self, mock_util_generate_image, mock_util_gemini_text,
                                   mock_svc_generate_illustration,
                                   mock_svc_generate_descriptions, mock_svc_generate_questions):
        def save_illustration_effect(*args):
            species_arg = args[1]
            species_arg.illustration_transparent.save("mock_trans_ill.png", ContentFile(self._get_dummy_image_bytes()), save=True)
            return True

        mock_svc_generate_illustration.side_effect = save_illustration_effect
        mock_svc_generate_descriptions.return_value = (["Generated Description"], None)
        mock_svc_generate_questions.return_value = ([{"question": "Q Gen?", "choices": ["A", "B"], "correct_choice": 0}], None)

        call_command('generate_content')

        mock_svc_generate_illustration.assert_called_once_with(mock_util_generate_image, self.observed_species)
        mock_svc_generate_descriptions.assert_called_once_with(mock_util_gemini_text, self.observed_species)
        mock_svc_generate_questions.assert_called_once_with(mock_util_gemini_text, self.observed_species)

        self.observed_species.refresh_from_db()
        self.assertTrue(self.observed_species.illustration_transparent.name)
        self.assertEqual(self.observed_species.descriptions, ["Generated Description"])
        self.assertTrue(MultipleChoiceQuestion.objects.filter(species=self.observed_species, question="Q Gen?").exists())

    @patch('observation.management.commands.generate_content.generate_questions')
    @patch('observation.management.commands.generate_content.generate_descriptions')
    @patch('observation.management.commands.generate_content.generate_illustration')
    def test_generate_illustrations_only(self, mock_svc_generate_illustration,
                                         mock_svc_generate_descriptions, mock_svc_generate_questions):
        def save_illustration_effect(*args):
            args[1].illustration_transparent.save("mock_trans_ill.png", ContentFile(self._get_dummy_image_bytes()), save=True)
            return True
        mock_svc_generate_illustration.side_effect = save_illustration_effect

        call_command('generate_content', '--illustrations')

        mock_svc_generate_illustration.assert_called_once_with(ANY, self.observed_species)
        mock_svc_generate_descriptions.assert_not_called()
        mock_svc_generate_questions.assert_not_called()

        self.observed_species.refresh_from_db()
        self.assertTrue(self.observed_species.illustration_transparent.name)
        self.assertEqual(self.observed_species.descriptions, [])
        self.assertFalse(MultipleChoiceQuestion.objects.filter(species=self.observed_species).exists())

    @patch('observation.management.commands.generate_content.generate_questions')
    @patch('observation.management.commands.generate_content.generate_descriptions')
    @patch('observation.management.commands.generate_content.generate_illustration')
    def test_generate_skip_existing_content(self, mock_svc_generate_illustration,
                                            mock_svc_generate_descriptions, mock_svc_generate_questions):
        self.observed_species.delete()
        User.objects.filter(username='gentestuser').delete()

        user_for_skip_test = User.objects.create_user(username='skipuser', password='password')

        fully_loaded_species = create_species_with_content(
            name="FullyLoadedObserved",
            has_illustration=False,
            has_illustration_transparent=True,
            has_description=True,
            has_quiz=True
        )
        Observation.objects.create(user=user_for_skip_test, species=fully_loaded_species, image='fully_loaded.jpg', datetime='2023-01-01T00:00:00Z')

        call_command('generate_content')

        mock_svc_generate_illustration.assert_not_called()
        mock_svc_generate_descriptions.assert_not_called()
        mock_svc_generate_questions.assert_not_called()

        fully_loaded_species.refresh_from_db()
        self.assertTrue(fully_loaded_species.illustration_transparent.name)
        self.assertTrue(fully_loaded_species.descriptions)
        self.assertTrue(MultipleChoiceQuestion.objects.filter(species=fully_loaded_species).exists())


class GenerateUserIllustrationsCommandTests(TestCase):
    def setUp(self):
        self._tmp_media = tempfile.TemporaryDirectory()
        self._media_override = override_settings(MEDIA_ROOT=self._tmp_media.name)
        self._media_override.enable()

        self.user = User.objects.create_user(username='sketcher', password='password')
        self.bird = Species.objects.create(
            scientificNameWithoutAuthor='Coloeus monedula',
            commonNames=['Eurasian Jackdaw'],
            type=Species.BIRD_TYPE,
        )
        self.plant = Species.objects.create(
            scientificNameWithoutAuthor='Bellis perennis',
            commonNames=['Common Daisy'],
            type=Species.PLANT_TYPE,
        )
        img_buf = BytesIO()
        Image.new('RGB', (32, 32), color=(10, 20, 30)).save(img_buf, format='JPEG')
        self.bird_obs = Observation.objects.create(
            user=self.user,
            species=self.bird,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=ContentFile(img_buf.getvalue(), name='bird.jpg'),
        )
        self.plant_obs = Observation.objects.create(
            user=self.user,
            species=self.plant,
            type=Species.PLANT_TYPE,
            organ='flower',
            image=ContentFile(img_buf.getvalue(), name='plant.jpg'),
        )

    def tearDown(self):
        self._media_override.disable()
        self._tmp_media.cleanup()

    def test_requires_user_or_all_users(self):
        with self.assertRaises(CommandError):
            call_command('generate_user_illustrations')

    def test_unknown_user_raises_command_error(self):
        with self.assertRaises(CommandError):
            call_command('generate_user_illustrations', '--user', 'nonexistent')

    @patch('observation.management.commands.generate_user_illustrations.generate_user_illustration')
    def test_dry_run_lists_species_without_calling_generator(self, mock_gen):
        out = StringIO()
        call_command('generate_user_illustrations', '--user', 'sketcher', '--dry-run', stdout=out)
        mock_gen.assert_not_called()
        output = out.getvalue()
        self.assertIn('[DRY RUN]', output)
        self.assertIn('Eurasian Jackdaw', output)
        self.assertIn('Common Daisy', output)

    @patch('observation.management.commands.generate_user_illustrations.generate_user_illustration')
    def test_type_filter_skip_existing_and_force(self, mock_gen):
        png_buf = BytesIO()
        Image.new('RGBA', (16, 16), color=(0, 0, 0, 0)).save(png_buf, format='PNG')
        existing = UserSpeciesIllustration.objects.create(
            user=self.user,
            species=self.bird,
            source_observation=self.bird_obs,
        )
        existing.illustration.save('existing.png', ContentFile(png_buf.getvalue()), save=True)
        mock_gen.return_value = existing

        # Without --force, bird is skipped when filtering --type bird
        call_command('generate_user_illustrations', '--user', 'sketcher', '--type', 'bird')
        mock_gen.assert_not_called()

        # With --force, bird is regenerated
        call_command('generate_user_illustrations', '--user', 'sketcher', '--type', 'bird', '--force')
        mock_gen.assert_called_once_with(ANY, user=self.user, species=self.bird, force=True)

    @patch('observation.management.commands.generate_user_illustrations.generate_user_illustration')
    def test_limit_caps_generated_count(self, mock_gen):
        mock_ui = MagicMock()
        mock_ui.illustration.name = 'generated.png'
        mock_gen.return_value = mock_ui

        call_command('generate_user_illustrations', '--user', 'sketcher', '--limit', '1')
        self.assertEqual(mock_gen.call_count, 1)

    def test_first_seen_ordering_is_scoped_per_user(self):
        from datetime import datetime, timezone

        user_b = User.objects.create_user(username='sketcher_b', password='password')
        img_buf = BytesIO()
        Image.new('RGB', (32, 32), color=(40, 50, 60)).save(img_buf, format='JPEG')

        # Make bird older globally via user A, but NEWER for user B than plant
        self.bird_obs.datetime = datetime(2020, 1, 1, tzinfo=timezone.utc)
        self.bird_obs.save(update_fields=['datetime'])
        self.plant_obs.datetime = datetime(2025, 1, 1, tzinfo=timezone.utc)
        self.plant_obs.save(update_fields=['datetime'])

        Observation.objects.create(
            user=user_b,
            species=self.plant,
            type=Species.PLANT_TYPE,
            organ='flower',
            image=ContentFile(img_buf.getvalue(), name='b_plant.jpg'),
            datetime=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        Observation.objects.create(
            user=user_b,
            species=self.bird,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=ContentFile(img_buf.getvalue(), name='b_bird.jpg'),
            datetime=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )

        out = StringIO()
        call_command(
            'generate_user_illustrations',
            '--user',
            'sketcher_b',
            '--dry-run',
            stdout=out,
        )
        output = out.getvalue()
        # For user B, bird (2026-06) was seen more recently than plant (2026-01)
        self.assertLess(output.index('Eurasian Jackdaw'), output.index('Common Daisy'))

    def test_all_users_limit_caps_dry_run_and_stops_skipped_counting(self):
        user_b = User.objects.create_user(username='sketcher_b2', password='password')
        img_buf = BytesIO()
        Image.new('RGB', (32, 32), color=(40, 50, 60)).save(img_buf, format='JPEG')
        obs_b = Observation.objects.create(
            user=user_b,
            species=self.bird,
            type=Species.BIRD_TYPE,
            organ='whole',
            image=ContentFile(img_buf.getvalue(), name='b2_bird.jpg'),
        )
        png_buf = BytesIO()
        Image.new('RGBA', (16, 16), color=(0, 0, 0, 0)).save(png_buf, format='PNG')
        existing_b = UserSpeciesIllustration.objects.create(
            user=user_b,
            species=self.bird,
            source_observation=obs_b,
        )
        existing_b.illustration.save('b2_existing.png', ContentFile(png_buf.getvalue()), save=True)
        Observation.objects.create(
            user=user_b,
            species=self.plant,
            type=Species.PLANT_TYPE,
            organ='flower',
            image=ContentFile(img_buf.getvalue(), name='b2_plant.jpg'),
        )

        # --all-users --limit 2 --dry-run must list at most 2 items total across users
        out_dry = StringIO()
        call_command(
            'generate_user_illustrations',
            '--all-users',
            '--limit',
            '2',
            '--dry-run',
            stdout=out_dry,
        )
        self.assertEqual(out_dry.getvalue().count('[DRY RUN]'), 2)

        # Without --dry-run, once limit=2 is reached on user 1, user 2's existing item must NOT inflate Skipped
        out_real = StringIO()
        with patch(
            'observation.management.commands.generate_user_illustrations.generate_user_illustration'
        ) as mock_gen:
            mock_ui = MagicMock()
            mock_ui.illustration.name = 'gen.png'
            mock_gen.return_value = mock_ui
            call_command(
                'generate_user_illustrations',
                '--all-users',
                '--limit',
                '2',
                stdout=out_real,
            )
        self.assertEqual(mock_gen.call_count, 2)
        self.assertIn('Generated: 2', out_real.getvalue())
        self.assertIn('Skipped:   0', out_real.getvalue())

    @patch('observation.management.commands.generate_user_illustrations.generate_image')
    def test_workers_writes_on_main_thread_and_survives_single_failure(self, mock_gen_img):
        png_buf = BytesIO()
        Image.new('RGBA', (16, 16), color=(20, 80, 120, 255)).save(png_buf, format='PNG')
        png_bytes = png_buf.getvalue()

        def fake_gen(prompt_text, reference_image_path=None):
            if 'Bellis perennis' in prompt_text:
                raise RuntimeError('Simulated image API failure')
            return png_bytes

        mock_gen_img.side_effect = fake_gen

        out = StringIO()
        call_command(
            'generate_user_illustrations',
            '--user',
            'sketcher',
            '--workers',
            '2',
            stdout=out,
        )
        self.assertTrue(
            UserSpeciesIllustration.objects.filter(user=self.user, species=self.bird).exists()
        )
        self.assertFalse(
            UserSpeciesIllustration.objects.filter(user=self.user, species=self.plant).exists()
        )
        self.assertIn('Generated: 1', out.getvalue())
        self.assertIn('Failed:    1', out.getvalue())
