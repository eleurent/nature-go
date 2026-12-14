import csv
import json
from pathlib import Path

from django.core.management import BaseCommand, CommandError
from identification import gbif
from observation.models import Species

DEFAULT_CSV_PATH = Path(__file__).resolve().parents[2] / 'data' / 'insect_species.csv'


def _parse_json_list(raw_value: str) -> list[str]:
    if not raw_value:
        return []
    parsed = json.loads(raw_value)
    if not isinstance(parsed, list):
        raise ValueError(f'Expected JSON list, got {type(parsed).__name__}')
    return [str(item).strip() for item in parsed if str(item).strip()]


def _parse_optional_float(raw_value: str) -> float | None:
    cleaned = (raw_value or '').strip()
    if not cleaned:
        return None
    return float(cleaned)


class Command(BaseCommand):
    help = 'Load an insect/arthropod species CSV file into the database.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--path',
            type=str,
            default=str(DEFAULT_CSV_PATH),
            help=f'Path to the insect species CSV file (default: {DEFAULT_CSV_PATH}).',
        )
        parser.add_argument(
            '-y',
            '--yes',
            action='store_true',
            help='Skip confirmation prompt and import immediately.',
        )
        parser.add_argument(
            '--enrich-gbif',
            action='store_true',
            help='Optionally query GBIF Backbone API to fill missing gbif_id and occurrence counts.',
        )

    def handle(self, *args, **options):
        csv_path = Path(options['path'])
        if not csv_path.exists():
            raise CommandError(f'CSV file not found: {csv_path}')

        with csv_path.open('r', encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))

        seen_names = set()
        duplicates = []
        for row in rows:
            sci_name = (row.get('scientificNameWithoutAuthor') or '').strip()
            if not sci_name:
                raise CommandError('Found row with empty scientificNameWithoutAuthor.')
            if sci_name in seen_names:
                duplicates.append(sci_name)
            seen_names.add(sci_name)

        if duplicates:
            self.stderr.write(f'Found duplicates: {", ".join(sorted(set(duplicates)))}')
            return

        existing_names = set(
            Species.objects.filter(
                scientificNameWithoutAuthor__in=seen_names
            ).values_list('scientificNameWithoutAuthor', flat=True)
        )

        species_create = []
        for row in rows:
            sci_name = row['scientificNameWithoutAuthor'].strip()
            if sci_name in existing_names:
                continue

            authorship = (row.get('scientificNameAuthorship') or '').strip()
            common_names = _parse_json_list(row.get('commonNames', ''))
            protonyms = _parse_json_list(row.get('protonyms', ''))
            genus = (row.get('genus') or sci_name.split()[0]).strip()
            family = (row.get('family') or '').strip()
            gbif_id = (row.get('gbif_id') or '').strip()
            rarity_gpt = _parse_optional_float(row.get('rarity_gpt', ''))
            body_length_cm = _parse_optional_float(row.get('body_length_cm', ''))
            number_of_occurrences = None

            if options['enrich_gbif']:
                match = gbif.match_arthropod_species(sci_name)
                if match and match.is_matched:
                    if not gbif_id and match.get('gbif_id'):
                        gbif_id = match['gbif_id']
                    if not authorship and match.get('authorship'):
                        authorship = match['authorship']
                    if not family and match.get('family'):
                        family = match['family']
                if gbif_id:
                    number_of_occurrences = gbif.get_occurrence_count(gbif_id)

            species_create.append(
                Species(
                    type=Species.INSECT_TYPE,
                    scientificNameWithoutAuthor=sci_name,
                    scientificNameAuthorship=authorship,
                    commonNames=common_names,
                    protonyms=protonyms,
                    genus=genus,
                    family=family,
                    gbif_id=gbif_id,
                    number_of_occurrences=number_of_occurrences,
                    rarity_gpt=rarity_gpt,
                    body_length_cm=body_length_cm,
                )
            )

        if not species_create:
            self.stdout.write(
                self.style.SUCCESS(
                    f'All {len(rows)} insect species from {csv_path.name} already exist in the database.'
                )
            )
            return

        if not options['yes']:
            self.stdout.write(
                f'Will create {len(species_create)} insect species out of {len(rows)} datapoints. Continue? [Y/n]'
            )
            choice = input().strip().lower()
            if choice not in {'yes', 'y', ''}:
                return

        Species.objects.bulk_create(species_create)
        self.stdout.write(
            self.style.SUCCESS(
                f'Successfully created {len(species_create)} insect species'
            )
        )
