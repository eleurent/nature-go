from concurrent.futures import ThreadPoolExecutor, as_completed
import logging

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Min, Q

from generation.gemini import generate_image
from generation.illustration_generation import (
    generate_user_illustration,
    prepare_user_illustration_job,
    save_user_illustration_bytes,
)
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
        dry_run_planned = 0

        for user in users:
            if limit is not None:
                used = dry_run_planned if dry_run else total_generated
                if used >= limit:
                    break

            obs_qs = Observation.objects.filter(
                user=user, species__isnull=False
            ).exclude(image="")
            if species_type:
                obs_qs = obs_qs.filter(species__type=species_type)

            species_ids = obs_qs.values_list("species_id", flat=True).distinct()
            species_qs = (
                Species.objects.filter(id__in=species_ids)
                .annotate(
                    first_seen=Min(
                        "observation__datetime",
                        filter=Q(observation__user=user),
                    )
                )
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
            user_skipped = 0
            for sp in species_list:
                if not force and sp.id in existing_ids:
                    total_skipped += 1
                    user_skipped += 1
                    continue
                to_process.append(sp)

            if limit is not None:
                used = dry_run_planned if dry_run else total_generated
                remaining = max(0, limit - used)
                to_process = to_process[:remaining]

            self.stdout.write(
                f"User '{user.username}': {len(species_list)} observed species "
                f"({len(to_process)} to {'regenerate' if force else 'generate'}, "
                f"{user_skipped} skipped)."
            )

            if dry_run:
                for idx, sp in enumerate(to_process, start=1):
                    action = "Re-sketch" if sp.id in existing_ids else "Sketch"
                    self.stdout.write(
                        f"  [DRY RUN] [{idx}/{len(to_process)}] {action} {sp} ({sp.scientificNameWithoutAuthor})"
                    )
                dry_run_planned += len(to_process)
                continue

            if not to_process:
                continue

            if workers == 1 or len(to_process) <= 1:
                for idx, sp in enumerate(to_process, start=1):
                    self.stdout.write(
                        f"  [{idx}/{len(to_process)}] Generating sketch for {sp}..."
                    )
                    try:
                        result = generate_user_illustration(
                            generate_image,
                            user=user,
                            species=sp,
                            force=force,
                        )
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
                # Prepare all DB reads and prompts on the main thread; run only
                # Gemini image HTTP calls in worker threads; write SQLite sequentially
                # on the main thread.
                jobs = []
                for sp in to_process:
                    existing, resolved_obs, image_path, prompt_text = (
                        prepare_user_illustration_job(
                            user=user,
                            species=sp,
                            force=force,
                        )
                    )
                    if resolved_obs is None:
                        if existing is not None:
                            total_skipped += 1
                        else:
                            total_failed += 1
                            self.stdout.write(
                                self.style.WARNING(f"  Skipped (missing photo): {sp}")
                            )
                        continue
                    jobs.append((sp, existing, resolved_obs, image_path, prompt_text))

                if not jobs:
                    continue

                completed = 0
                with ThreadPoolExecutor(max_workers=workers) as executor:
                    futures = {
                        executor.submit(
                            generate_image,
                            prompt_text,
                            reference_image_path=image_path,
                        ): (sp, existing, resolved_obs)
                        for sp, existing, resolved_obs, image_path, prompt_text in jobs
                    }
                    for future in as_completed(futures):
                        sp, existing, resolved_obs = futures[future]
                        completed += 1
                        try:
                            raw_bytes = future.result()
                            if raw_bytes:
                                result = save_user_illustration_bytes(
                                    user=user,
                                    species=sp,
                                    observation=resolved_obs,
                                    raw_bytes=raw_bytes,
                                    existing=existing,
                                )
                            else:
                                result = None
                            if result:
                                total_generated += 1
                                self.stdout.write(
                                    self.style.SUCCESS(
                                        f"  [{completed}/{len(jobs)}] OK: {sp} -> {result.illustration.name}"
                                    )
                                )
                            else:
                                total_failed += 1
                                self.stdout.write(
                                    self.style.WARNING(
                                        f"  [{completed}/{len(jobs)}] Failed: {sp}"
                                    )
                                )
                        except Exception as e:
                            total_failed += 1
                            self.stdout.write(
                                self.style.ERROR(
                                    f"  [{completed}/{len(jobs)}] Error for {sp}: {e}"
                                )
                            )

        self.stdout.write(self.style.SUCCESS("User illustration generation complete!"))
        self.stdout.write(f"  Generated: {total_generated}")
        self.stdout.write(f"  Skipped:   {total_skipped}")
        self.stdout.write(f"  Failed:    {total_failed}")
