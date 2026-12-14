from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import logging

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from generation.rarity_generation import (
    bucket_location,
    build_rarity_prompt,
    compute_rarity_tier,
    fetch_rarity_scores,
    get_or_create_regional_rarity,
    get_season,
    parse_coordinates,
    save_regional_rarity,
)
from observation.models import (
    Observation,
    RARITY_COMMON,
    RARITY_LEGENDARY,
    RARITY_RANK,
    RARITY_RARE,
    RARITY_UNCOMMON,
    RegionalRarity,
    Species,
    normalize_rarity,
)

logger = logging.getLogger(__name__)
User = get_user_model()

TIER_ORDER = [RARITY_COMMON, RARITY_UNCOMMON, RARITY_RARE, RARITY_LEGENDARY]


def _format_distribution(counts: Counter) -> str:
    total = sum(counts.values())
    if total == 0:
        return "none (0)"
    parts = []
    for tier in TIER_ORDER:
        n = counts.get(tier, 0)
        pct = (100.0 * n / total) if total else 0.0
        parts.append(f"{tier}: {n} ({pct:.1f}%)")
    return f"total={total} | " + ", ".join(parts)


def _species_distribution(observations) -> Counter:
    best_by_species = {}
    for obs in observations:
        if obs.species_id is None:
            continue
        r = obs.effective_rarity
        cur = best_by_species.get(obs.species_id)
        if cur is None or RARITY_RANK.get(r, 0) > RARITY_RANK.get(cur, 0):
            best_by_species[obs.species_id] = r
    return Counter(best_by_species.values())


class Command(BaseCommand):
    help = (
        "Scores observations with context-aware Gemini rarities (cached by "
        "species/region/season), or recomputes tiers from cached sub-scores."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--user",
            type=str,
            help="Username to backfill observation rarities for.",
        )
        parser.add_argument(
            "--all-users",
            action="store_true",
            help="Backfill observation rarities for all users.",
        )
        parser.add_argument(
            "--type",
            choices=[Species.BIRD_TYPE, Species.PLANT_TYPE, Species.INSECT_TYPE],
            help="Optionally restrict to bird, plant, or insect observations.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Re-score via Gemini even if a cached/saved rarity already exists.",
        )
        parser.add_argument(
            "--recompute-only",
            action="store_true",
            help=(
                "Do not call Gemini; recompute tiers from stored RegionalRarity "
                "sub-scores and sync linked observations."
            ),
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview what would be scored without calling Gemini or saving.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=None,
            help="Maximum number of unique (species, region, season) keys to score.",
        )
        parser.add_argument(
            "--workers",
            type=int,
            default=1,
            help="Number of concurrent workers for Gemini scoring (default: 1).",
        )

    def handle(self, *args, **options):
        username = options["user"]
        all_users = options["all_users"]
        species_type = options["type"]
        force = options["force"]
        recompute_only = options["recompute_only"]
        dry_run = options["dry_run"]
        limit = options["limit"]
        workers = max(1, options["workers"] or 1)

        if username and all_users:
            raise CommandError("Use either --user or --all-users, not both.")

        if recompute_only:
            self._handle_recompute_only(
                dry_run=dry_run,
                species_type=species_type,
                username=username,
            )
            return

        if not username and not all_users:
            raise CommandError(
                "Specify --user <username>, --all-users, or --recompute-only."
            )

        obs_qs = Observation.objects.filter(species__isnull=False).select_related(
            "species", "regional_rarity", "user"
        )
        if username:
            try:
                user = User.objects.get(username=username)
            except User.DoesNotExist as exc:
                raise CommandError(f"User '{username}' does not exist.") from exc
            obs_qs = obs_qs.filter(user=user)
        if species_type:
            obs_qs = obs_qs.filter(species__type=species_type)

        observations = list(obs_qs.order_by("id"))
        if not observations:
            self.stdout.write(self.style.WARNING("No matching observations found."))
            return

        before_obs_counts = Counter(obs.effective_rarity for obs in observations)
        before_species_counts = _species_distribution(observations)
        self.stdout.write(
            f"Before (observations): {_format_distribution(before_obs_counts)}"
        )
        self.stdout.write(
            f"Before (species):      {_format_distribution(before_species_counts)}"
        )

        # Group target observations by deduplicated (species_id, region_key, season)
        buckets = {}
        skipped_existing = 0
        for obs in observations:
            if not force and obs.rarity and obs.regional_rarity_id is not None:
                skipped_existing += 1
                continue
            coords = parse_coordinates(obs.location)
            region_key, bucket_coords = bucket_location(obs.location)
            lat = coords[0] if coords is not None else None
            season = get_season(obs.datetime, latitude=lat)
            key = (obs.species_id, region_key, season)
            if key not in buckets:
                buckets[key] = {
                    "species": obs.species,
                    "location": obs.location,
                    "bucket_coords": bucket_coords,
                    "datetime": obs.datetime,
                    "region_key": region_key,
                    "season": season,
                    "observations": [],
                }
            buckets[key]["observations"].append(obs)

        bucket_items = list(buckets.items())
        if limit is not None:
            bucket_items = bucket_items[: max(0, limit)]

        if dry_run:
            self.stdout.write(
                f"[DRY RUN] Would score {len(bucket_items)} unique "
                f"(species, region, season) bucket(s) covering "
                f"{sum(len(b['observations']) for _, b in bucket_items)} observation(s) "
                f"(skipped existing={skipped_existing})."
            )
            for _, entry in bucket_items[:25]:
                self.stdout.write(
                    f"  - {entry['species']} ({entry['species'].type}) | "
                    f"{entry['region_key']} / {entry['season']} "
                    f"({len(entry['observations'])} obs)"
                )
            if len(bucket_items) > 25:
                self.stdout.write(f"  ... and {len(bucket_items) - 25} more.")
            return

        scored_buckets = 0
        failed_buckets = 0
        updated_observations = 0

        def _apply_bucket_result(entry, rr):
            nonlocal scored_buckets, failed_buckets, updated_observations
            if rr is None:
                failed_buckets += 1
                self.stderr.write(
                    self.style.WARNING(
                        f"Failed to score {entry['species']} "
                        f"({entry['region_key']}, {entry['season']})"
                    )
                )
                return

            scored_buckets += 1
            obs_ids = [o.id for o in entry["observations"]]
            Observation.objects.filter(id__in=obs_ids).update(
                rarity=rr.rarity,
                rarity_reason=rr.reason,
                regional_rarity=rr,
            )
            for obs in entry["observations"]:
                obs.rarity = rr.rarity
                obs.rarity_reason = rr.reason
                obs.regional_rarity = rr
            updated_observations += len(obs_ids)

        if workers > 1 and len(bucket_items) > 1:
            # Resolve DB cache and build prompts sequentially on the main thread;
            # run only Gemini HTTP calls in worker threads; write SQLite on main thread.
            to_fetch = []
            for _, entry in bucket_items:
                if not force:
                    cached = RegionalRarity.objects.filter(
                        species=entry["species"],
                        region_key=entry["region_key"],
                        season=entry["season"],
                    ).first()
                    if cached is not None:
                        _apply_bucket_result(entry, cached)
                        continue
                prompt = build_rarity_prompt(
                    entry["species"],
                    entry["bucket_coords"],
                    entry["season"],
                )
                label = f"{entry['species']} ({entry['region_key']}, {entry['season']})"
                to_fetch.append((entry, prompt, label))

            if to_fetch:
                with ThreadPoolExecutor(max_workers=workers) as executor:
                    future_to_entry = {
                        executor.submit(fetch_rarity_scores, prompt, None, label): entry
                        for entry, prompt, label in to_fetch
                    }
                    for future in as_completed(future_to_entry):
                        entry = future_to_entry[future]
                        try:
                            parsed = future.result()
                        except Exception as exc:
                            failed_buckets += 1
                            self.stderr.write(
                                self.style.WARNING(
                                    f"Error scoring {entry['species']} "
                                    f"({entry['region_key']}, {entry['season']}): {exc}"
                                )
                            )
                            continue
                        if parsed is None:
                            _apply_bucket_result(entry, None)
                            continue
                        rr = save_regional_rarity(
                            species=entry["species"],
                            region_key=entry["region_key"],
                            season=entry["season"],
                            parsed=parsed,
                        )
                        _apply_bucket_result(entry, rr)
        else:
            for _, entry in bucket_items:
                try:
                    rr = get_or_create_regional_rarity(
                        species=entry["species"],
                        location=entry["location"],
                        dt=entry["datetime"],
                        force=force,
                    )
                except Exception as exc:
                    failed_buckets += 1
                    self.stderr.write(
                        self.style.WARNING(
                            f"Error scoring {entry['species']} "
                            f"({entry['region_key']}, {entry['season']}): {exc}"
                        )
                    )
                    continue
                _apply_bucket_result(entry, rr)

        after_obs_counts = Counter(obs.effective_rarity for obs in observations)
        after_species_counts = _species_distribution(observations)

        self.stdout.write(
            self.style.SUCCESS(
                f"Done: scored_buckets={scored_buckets}, "
                f"updated_observations={updated_observations}, "
                f"skipped_existing={skipped_existing}, "
                f"failed_buckets={failed_buckets}"
            )
        )
        self.stdout.write(
            f"After  (observations): {_format_distribution(after_obs_counts)}"
        )
        self.stdout.write(
            f"After  (species):      {_format_distribution(after_species_counts)}"
        )

    def _handle_recompute_only(
        self,
        dry_run: bool,
        species_type: str | None,
        username: str | None = None,
    ):
        user = None
        if username:
            try:
                user = User.objects.get(username=username)
            except User.DoesNotExist as exc:
                raise CommandError(f"User '{username}' does not exist.") from exc

        rr_qs = RegionalRarity.objects.select_related("species").all()
        if user is not None:
            rr_qs = rr_qs.filter(observations__user=user).distinct()
        if species_type:
            rr_qs = rr_qs.filter(species__type=species_type)

        rr_list = list(rr_qs)
        if not rr_list:
            self.stdout.write(
                self.style.WARNING("No cached RegionalRarity records found.")
            )
            return

        before_counts = Counter(normalize_rarity(rr.rarity) for rr in rr_list)
        after_counts = Counter()
        changed_rr = 0
        synced_obs = 0

        for rr in rr_list:
            new_tier = compute_rarity_tier(
                local_scarcity=rr.local_scarcity,
                encounter_difficulty=rr.encounter_difficulty,
                charisma=rr.charisma,
                is_vagrant=rr.is_vagrant,
            )
            after_counts[new_tier] += 1
            if rr.rarity != new_tier:
                changed_rr += 1
                if not dry_run:
                    rr.rarity = new_tier
                    rr.save(update_fields=["rarity", "updated_at"])
            if not dry_run:
                obs_sync_qs = Observation.objects.filter(regional_rarity=rr)
                if user is not None:
                    obs_sync_qs = obs_sync_qs.filter(user=user)
                synced_obs += obs_sync_qs.exclude(rarity=new_tier).update(
                    rarity=new_tier
                )

        prefix = "[DRY RUN] " if dry_run else ""
        self.stdout.write(
            f"{prefix}RegionalRarity before: {_format_distribution(before_counts)}"
        )
        self.stdout.write(
            f"{prefix}RegionalRarity after:  {_format_distribution(after_counts)}"
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"{prefix}Recomputed {len(rr_list)} cached records "
                f"(changed={changed_rr}, observations_synced={synced_obs})."
            )
        )
