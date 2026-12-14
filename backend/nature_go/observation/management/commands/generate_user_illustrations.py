from concurrent.futures import ThreadPoolExecutor, as_completed
import logging

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Min

from generation.gemini import generate_image
from generation.illustration_generation import generate_user_illustration
from observation.models import Observation, Species, UserSpeciesIllustration

logger = logging.getLogger(__name__)
User = get_user_model()


class Command(BaseCommand):
    help = (
        "Generates (or regenerates) per-user photo-anchored illustrations "
        "for observed species."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--user",
            type=str,
            help="Username to generate personal illustrations for.",
        )
        parser.add_argument(
            "--all-users",
            action="store_true",
            help="Generate personal illustrations for all users with observations.",
        )
        parser.add_argument(
            "--type",
            choices=[Species.BIRD_TYPE, Species.PLANT_TYPE, Species.INSECT_TYPE],
            help="Optionally restrict to a single species type (bird, plant, or insect).",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Regenerate illustrations even if the user already has one.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="List what would be generated without calling the image API.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=None,
            help="Maximum number of illustrations to generate in this run.",
        )
        parser.add_argument(
            "--workers",
            type=int,
            default=1,
            help="Number of concurrent generation workers (default: 1).",
        )

    def handle(self, *args, **options):
        username = options["user"]
        all_users = options["all_users"]
        species_type = options["type"]
        force = options["force"]
        dry_run = options["dry_run"]
        limit = options["limit"]
        workers = max(1, options["workers"] or 1)

        if not username and not all_users:
            raise CommandError("Specify either --user <username> or --all-users.")
        if username and all_users:
            raise CommandError("Use either --user or --all-users, not both.")

        if username:
            try:
                users = [User.objects.get(username=username)]
            except User.DoesNotExist as exc:
                raise CommandError(f"User '{username}' does not exist.") from exc
        else:
            user_ids = (
                Observation.objects.filter(species__isnull=False)
                .exclude(image="")
                .values_list("user_id", flat=True)
                .distinct()
            )
            users = list(User.objects.filter(id__in=user_ids).order_by("id"))

        if not users:
            self.stdout.write(self.style.WARNING("No users with observations found."))
            return

        total_generated = 0
        total_skipped = 0
        total_failed = 0

        for user in users:
            obs_qs = Observation.objects.filter(
                user=user, species__isnull=False
            ).exclude(image="")
            if species_type:
                obs_qs = obs_qs.filter(species__type=species_type)

            species_ids = obs_qs.values_list("species_id", flat=True).distinct()
            species_qs = (
                Species.objects.filter(id__in=species_ids)
                .annotate(first_seen=Min("observation__datetime"))
                .order_by("-first_seen", "id")
            )
            species_list = list(species_qs)

            existing_ids = set(
                UserSpeciesIllustration.objects.filter(
                    user=user, species_id__in=[s.id for s in species_list]
                )
                .exclude(illustration="")
                .values_list("species_id", flat=True)
            )

            to_process = []
            for sp in species_list:
                if not force and sp.id in existing_ids:
                    total_skipped += 1
                    continue
                to_process.append(sp)

            if limit is not None:
                remaining = max(0, limit - total_generated)
                to_process = to_process[:remaining]

            self.stdout.write(
                f"User '{user.username}': {len(species_list)} observed species "
                f"({len(to_process)} to {'regenerate' if force else 'generate'}, "
                f"{len(species_list) - len(to_process) if limit is None else len(existing_ids) if not force else 0} skipped)."
            )

            if dry_run:
                for idx, sp in enumerate(to_process, start=1):
                    action = "Re-sketch" if sp.id in existing_ids else "Sketch"
                    self.stdout.write(
                        f"  [DRY RUN] [{idx}/{len(to_process)}] {action} {sp} ({sp.scientificNameWithoutAuthor})"
                    )
                continue

            if not to_process:
                continue

            def _run_one(sp):
                return sp, generate_user_illustration(
                    generate_image,
                    user=user,
                    species=sp,
                    force=force,
                )

            if workers == 1:
                for idx, sp in enumerate(to_process, start=1):
                    self.stdout.write(
                        f"  [{idx}/{len(to_process)}] Generating sketch for {sp}..."
                    )
                    try:
                        _, result = _run_one(sp)
                        if result:
                            total_generated += 1
                            self.stdout.write(
                                self.style.SUCCESS(f"    OK: {result.illustration.name}")
                            )
                        else:
                            total_failed += 1
                            self.stdout.write(
                                self.style.WARNING(f"    Failed for {sp}.")
                            )
                    except Exception as e:
                        total_failed += 1
                        self.stdout.write(
                            self.style.ERROR(f"    Error for {sp}: {e}")
                        )
            else:
                completed = 0
                with ThreadPoolExecutor(max_workers=workers) as executor:
                    futures = {executor.submit(_run_one, sp): sp for sp in to_process}
                    for future in as_completed(futures):
                        sp = futures[future]
                        completed += 1
                        try:
                            _, result = future.result()
                            if result:
                                total_generated += 1
                                self.stdout.write(
                                    self.style.SUCCESS(
                                        f"  [{completed}/{len(to_process)}] OK: {sp} -> {result.illustration.name}"
                                    )
                                )
                            else:
                                total_failed += 1
                                self.stdout.write(
                                    self.style.WARNING(
                                        f"  [{completed}/{len(to_process)}] Failed: {sp}"
                                    )
                                )
                        except Exception as e:
                            total_failed += 1
                            self.stdout.write(
                                self.style.ERROR(
                                    f"  [{completed}/{len(to_process)}] Error for {sp}: {e}"
                                )
                            )

        self.stdout.write(self.style.SUCCESS("User illustration generation complete!"))
        self.stdout.write(f"  Generated: {total_generated}")
        self.stdout.write(f"  Skipped:   {total_skipped}")
        self.stdout.write(f"  Failed:    {total_failed}")
