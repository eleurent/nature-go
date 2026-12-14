from django.core.management.base import BaseCommand
from django.db.models import Exists, OuterRef

from generation.gemini import generate_text
from generation.question_generation import (
    format_descriptions_material,
    generate_questions,
)
from observation.models import Species
from university.models import MultipleChoiceQuestion


class Command(BaseCommand):
    help = 'Generate missing text multiple-choice questions for species that have descriptions.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--species-type',
            choices=[Species.BIRD_TYPE, Species.PLANT_TYPE, Species.INSECT_TYPE],
            default=None,
            help='Optional species type filter (bird, plant, insect).',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=None,
            help='Maximum number of species to process.',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='List eligible species without calling Gemini or writing questions.',
        )

    def handle(self, *args, **options):
        has_text_q = MultipleChoiceQuestion.objects.filter(
            species=OuterRef('pk'),
            question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
            owner__isnull=True,
        )
        qs = (
            Species.objects.annotate(has_text_questions=Exists(has_text_q))
            .filter(has_text_questions=False)
            .exclude(descriptions=[])
            .exclude(descriptions__isnull=True)
            .order_by('id')
        )
        if options['species_type']:
            qs = qs.filter(type=options['species_type'])

        eligible = [sp for sp in qs if sp.descriptions and any(isinstance(p, str) and p.strip() for p in sp.descriptions)]
        if options['limit'] is not None:
            eligible = eligible[: max(0, options['limit'])]

        if options['dry_run']:
            self.stdout.write(
                self.style.NOTICE(f'[dry-run] {len(eligible)} species missing text questions.')
            )
            for sp in eligible:
                self.stdout.write(f'  - #{sp.id} {sp.scientificNameWithoutAuthor} ({sp.type})')
            return

        created_total = 0
        failed = 0
        for sp in eligible:
            material = format_descriptions_material(sp.descriptions)
            if not material:
                continue
            try:
                generated, _ = generate_questions(
                    generate_text=generate_text,
                    species=sp,
                    material=material,
                )
            except Exception as exc:
                failed += 1
                self.stderr.write(
                    self.style.WARNING(
                        f'Failed generating questions for {sp.scientificNameWithoutAuthor}: {exc}'
                    )
                )
                continue

            if not generated:
                failed += 1
                continue

            objs = [
                MultipleChoiceQuestion(
                    species=sp,
                    question=q['question'],
                    choices=q['choices'],
                    correct_choice=q['correct_choice'],
                    question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
                    difficulty=q.get('difficulty', MultipleChoiceQuestion.DIFFICULTY_MEDIUM),
                    paragraph_index=q.get('paragraph_index'),
                    owner=None,
                )
                for q in generated
            ]
            MultipleChoiceQuestion.objects.bulk_create(objs)
            created_total += len(objs)
            self.stdout.write(
                f'Created {len(objs)} text questions for {sp.scientificNameWithoutAuthor}'
            )

        self.stdout.write(
            self.style.SUCCESS(
                f'Done. Created {created_total} questions across {len(eligible) - failed} species ({failed} failed/empty).'
            )
        )
