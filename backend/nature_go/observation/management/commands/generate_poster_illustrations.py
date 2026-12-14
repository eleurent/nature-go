import logging
from django.core.management import BaseCommand, CommandError
from generation.gemini import generate_image
from generation.illustration_generation import generate_illustration
from observation.models import Species
from poster.posters import POSTERS

logger = logging.getLogger(__name__)


class Command(BaseCommand):
  help = (
      "Pre-generates transparent illustrations for all species in a poster."
  )

  def add_arguments(self, parser):
    parser.add_argument(
        "poster_id",
        nargs="?",
        type=str,
        default=None,
        help=(
            "ID of the poster to generate illustrations for. If omitted,"
            " processes all posters sequentially. Available:"
            f' {", ".join(POSTERS.keys())}'
        ),
    )
    parser.add_argument(
        "--type",
        type=str,
        choices=[Species.PLANT_TYPE, Species.BIRD_TYPE, Species.INSECT_TYPE],
        help="Only process species of this type (bird, plant, or insect).",
    )
    parser.add_argument(
        "--include-extended",
        action="store_true",
        help=(
            "Also generate for extended species (bonus species), not just core."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "List species that would be processed without generating anything."
        ),
    )

  def handle(self, *args, **options):
    poster_id = options["poster_id"]
    species_type_filter = options.get("type")
    include_extended = options["include_extended"]
    dry_run = options["dry_run"]

    if poster_id:
      if poster_id not in POSTERS:
        raise CommandError(
            f"Poster '{poster_id}' not found. Available posters:"
            f" {', '.join(POSTERS.keys())}"
        )
      poster_ids = [poster_id]
    else:
      poster_ids = list(POSTERS.keys())
      # Filter by type if specified
      if species_type_filter:
        poster_ids = [
            pid
            for pid in poster_ids
            if POSTERS[pid].get("type", "bird") == species_type_filter
        ]
      self.stdout.write(
          f"No poster_id specified — processing all {len(poster_ids)} posters"
          " sequentially.\n"
      )

    total_ill = 0
    total_not_found = 0

    for idx, pid in enumerate(poster_ids, 1):
      self.stdout.write(
          self.style.HTTP_INFO(
              f"=== [{idx}/{len(poster_ids)}] Poster: {POSTERS[pid]['name']}"
              f" ({pid}) ==="
          )
      )
      ill, nf = self._process_poster(
          pid, species_type_filter, include_extended, dry_run
      )
      total_ill += ill
      total_not_found += nf
      self.stdout.write("")

    if len(poster_ids) > 1 and not dry_run:
      self.stdout.write(self.style.SUCCESS("All posters complete!"))
      self.stdout.write(f"  Total illustrations generated: {total_ill}")
      self.stdout.write(f"  Total species not found in DB: {total_not_found}")

  def _process_poster(
      self, poster_id, species_type_filter, include_extended, dry_run
  ):
    """Process a single poster.

    Returns (illustrations_generated, not_found).
    """
    poster = POSTERS[poster_id]

    # Collect scientific names
    species_names = list(poster["species"])
    if include_extended:
      species_names += poster.get("species_extended", [])

    self.stdout.write(
        f"Species to process: {len(species_names)}"
        f" ({'core + extended' if include_extended else 'core only'})"
    )
    if species_type_filter:
      self.stdout.write(f"Filtering by type: {species_type_filter}")
    if dry_run:
      self.stdout.write(
          self.style.WARNING("DRY RUN — no generation will occur.")
      )
    self.stdout.write("")

    illustrations_generated = 0
    skipped = 0
    not_found = 0

    for i, sci_name in enumerate(species_names, 1):
      # Look up species in DB
      qs = Species.objects.filter(scientificNameWithoutAuthor=sci_name)
      if species_type_filter:
        qs = qs.filter(type=species_type_filter)
      species = qs.first()

      if not species:
        self.stdout.write(
            self.style.WARNING(
                f"  [{i}/{len(species_names)}] {sci_name} — not found in"
                " database, skipping."
            )
        )
        not_found += 1
        continue

      display_name = f"{species} ({sci_name})"

      if dry_run:
        status = (
            "all done"
            if species.illustration_transparent
            else "needs illustration"
        )
        self.stdout.write(
            f"  [{i}/{len(species_names)}] {display_name} — {status}"
        )
        continue

      self.stdout.write(f"  [{i}/{len(species_names)}] {display_name}")

      # Generate transparent illustration directly if missing
      if not species.illustration_transparent:
        self.stdout.write(f"    Generating transparent illustration...")
        try:
          if generate_illustration(generate_image, species):
            illustrations_generated += 1
            self.stdout.write(
                self.style.SUCCESS(f"    ✓ Illustration generated.")
            )
          else:
            self.stdout.write(
                self.style.WARNING(f"    ✗ Illustration generation failed.")
            )
        except Exception as e:
          self.stdout.write(self.style.ERROR(f"    ✗ Error: {e}"))
      else:
        self.stdout.write(f"    Illustration already exists.")
        skipped += 1

      # Progress summary
      remaining = len(species_names) - i
      self.stdout.write(
          f"    --- Progress: {illustrations_generated} generated |"
          f" {skipped} skipped | {not_found} not found |"
          f" {remaining} remaining ---"
      )

    self.stdout.write("")
    if dry_run:
      self.stdout.write(self.style.SUCCESS("Dry run complete."))
    else:
      self.stdout.write(self.style.SUCCESS("Poster generation complete!"))
      self.stdout.write(f"  Illustrations generated: {illustrations_generated}")
      self.stdout.write(f"  Species not found in DB: {not_found}")

    return illustrations_generated, not_found
