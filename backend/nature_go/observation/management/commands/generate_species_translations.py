from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import logging

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from generation.audio_description_generation import generate_audio_description
from generation.description_generation import (
    extract_localized_common_name,
    generate_descriptions,
)
from generation.gemini import generate_text
from generation.question_generation import (
    format_descriptions_material,
    generate_questions,
)
from nature_go.i18n import (
    DEFAULT_LANGUAGE,
    SUPPORTED_LANGUAGES,
    normalize_language,
    parse_supported_language,
)
from observation.models import Observation, Species, SpeciesTranslation
from university.models import MultipleChoiceQuestion

logger = logging.getLogger(__name__)
User = get_user_model()

TRANSLATION_LANGUAGES = tuple(
    lang for lang in SUPPORTED_LANGUAGES if lang != DEFAULT_LANGUAGE
)


@dataclass
class _SpeciesPlan:
    species: Species
    needs_descriptions: bool
    needs_audio: bool
    needs_questions: bool
    has_descriptions: bool
    has_audio: bool
    has_questions: bool

    def planned_actions(self, *, force: bool) -> list[str]:
        verb = "regenerate" if force else "generate"
        actions = []
        if self.needs_descriptions:
            actions.append(
                f"{verb if self.has_descriptions else 'generate'} descriptions"
            )
        if self.needs_audio:
            actions.append(f"{verb if self.has_audio else 'generate'} audio")
        if self.needs_questions:
            actions.append(
                f"{verb if self.has_questions else 'generate'} questions"
            )
        return actions


def _set_prefetched_translation(species: Species, translation: SpeciesTranslation | None) -> None:
    prefetched = getattr(species, "_prefetched_objects_cache", None)
    if prefetched is None:
        species._prefetched_objects_cache = {}
        prefetched = species._prefetched_objects_cache
    prefetched["translations"] = [translation] if translation is not None else []


def _save_descriptions_translation(
    species: Species,
    language: str,
    descriptions: list[str],
    raw_response: str,
) -> SpeciesTranslation:
    existing = SpeciesTranslation.objects.filter(
        species=species, language=language
    ).first()
    localized_name = extract_localized_common_name(raw_response)
    existing_names = (
        list(existing.common_names)
        if existing and existing.common_names
        else []
    )
    common_names = [localized_name] if localized_name else existing_names
    translation, _ = SpeciesTranslation.objects.update_or_create(
        species=species,
        language=language,
        defaults={
            "descriptions": descriptions,
            "common_names": common_names,
        },
    )
    _set_prefetched_translation(species, translation)
    return translation


def _save_localized_questions(
    species: Species,
    language: str,
    generated_questions: list[dict],
    *,
    force: bool,
) -> list[MultipleChoiceQuestion]:
    with transaction.atomic():
        if force:
            MultipleChoiceQuestion.objects.filter(
                species=species,
                question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
                owner__isnull=True,
                language=language,
            ).delete()
        created = [
            MultipleChoiceQuestion(
                species=species,
                question=q["question"],
                choices=q["choices"],
                correct_choice=q["correct_choice"],
                question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
                difficulty=q.get(
                    "difficulty", MultipleChoiceQuestion.DIFFICULTY_MEDIUM
                ),
                language=language,
                paragraph_index=q.get("paragraph_index"),
                owner=None,
            )
            for q in generated_questions
        ]
        MultipleChoiceQuestion.objects.bulk_create(created)
    return created


class Command(BaseCommand):
    help = (
        "Warm-generates localized species content (common name, descriptions, "
        "TTS audio, and optionally quiz questions) for observed species."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--language",
            type=str,
            default="fr",
            help=(
                "Target translation language (default: 'fr'; supported: "
                + ", ".join(TRANSLATION_LANGUAGES)
                + ")."
            ),
        )
        parser.add_argument(
            "--user",
            type=str,
            default=None,
            help="Filter to species observed by a specific username.",
        )
        parser.add_argument(
            "--all-species",
            action="store_true",
            help="Include unobserved species as well (default: observed species only).",
        )
        parser.add_argument(
            "--type",
            choices=[Species.BIRD_TYPE, Species.PLANT_TYPE, Species.INSECT_TYPE],
            default=None,
            help="Optionally restrict to a single species type (bird, plant, or insect).",
        )
        parser.add_argument(
            "--species-id",
            type=int,
            action="append",
            default=None,
            help="Optionally restrict to one or more specific species IDs (repeatable).",
        )
        parser.add_argument(
            "--skip-descriptions",
            action="store_true",
            help="Skip generating localized descriptions and common names.",
        )
        parser.add_argument(
            "--skip-audio",
            action="store_true",
            help="Skip generating localized TTS audio descriptions.",
        )
        parser.add_argument(
            "--with-questions",
            action="store_true",
            help="Also warm-generate localized MultipleChoiceQuestion records.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Regenerate even if localized descriptions, audio, or questions already exist.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=None,
            help="Maximum number of species to process in this run.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview what would be generated without calling Gemini or writing to the database.",
        )
        parser.add_argument(
            "--workers",
            type=int,
            default=1,
            help="Number of concurrent workers for LLM calls (default: 1; DB writes stay on main thread).",
        )

    def handle(self, *args, **options):
        raw_language = options["language"]
        username = options["user"]
        all_species = options["all_species"]
        species_type = options["type"]
        raw_species_ids = options["species_id"]
        skip_descriptions = options["skip_descriptions"]
        skip_audio = options["skip_audio"]
        with_questions = options["with_questions"]
        force = options["force"]
        limit = options["limit"]
        dry_run = options["dry_run"]
        workers = max(1, options["workers"] or 1)

        parsed_language = parse_supported_language(raw_language)
        if parsed_language is None:
            raise CommandError(
                f"Unsupported language '{raw_language}'. "
                f"Supported translation languages: {', '.join(TRANSLATION_LANGUAGES)}."
            )
        language = normalize_language(parsed_language)
        if language == DEFAULT_LANGUAGE:
            raise CommandError(
                f"Language '{DEFAULT_LANGUAGE}' is stored directly on Species. "
                f"Specify a translation language: {', '.join(TRANSLATION_LANGUAGES)}."
            )

        if username and all_species:
            raise CommandError("Use either --user or --all-species, not both.")

        if limit is not None and limit < 0:
            raise CommandError("--limit must be a non-negative integer.")

        if skip_descriptions and skip_audio and not with_questions:
            raise CommandError(
                "Nothing to generate: --skip-descriptions and --skip-audio are both set "
                "without --with-questions."
            )

        user = None
        if username:
            try:
                user = User.objects.get(username=username)
            except User.DoesNotExist as exc:
                raise CommandError(f"User '{username}' does not exist.") from exc

        if all_species:
            species_qs = Species.objects.all()
        elif user is not None:
            observed_ids = (
                Observation.objects.filter(user=user, species__isnull=False)
                .values_list("species_id", flat=True)
                .distinct()
            )
            species_qs = Species.objects.filter(id__in=observed_ids)
        else:
            observed_ids = (
                Observation.objects.filter(species__isnull=False)
                .values_list("species_id", flat=True)
                .distinct()
            )
            species_qs = Species.objects.filter(id__in=observed_ids)

        if species_type:
            species_qs = species_qs.filter(type=species_type)

        if raw_species_ids is not None:
            species_ids = (
                [raw_species_ids]
                if isinstance(raw_species_ids, int)
                else list(raw_species_ids)
            )
            species_qs = species_qs.filter(id__in=species_ids)

        species_list = list(species_qs.order_by("id"))
        if not species_list:
            self.stdout.write(self.style.WARNING("No matching species found."))
            return

        candidate_ids = [sp.id for sp in species_list]
        translations_by_species_id = {
            tr.species_id: tr
            for tr in SpeciesTranslation.objects.filter(
                species_id__in=candidate_ids,
                language=language,
            )
        }
        for sp in species_list:
            _set_prefetched_translation(sp, translations_by_species_id.get(sp.id))

        existing_question_species_ids: set[int] = set()
        if with_questions:
            existing_question_species_ids = set(
                MultipleChoiceQuestion.objects.filter(
                    species_id__in=candidate_ids,
                    question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
                    owner__isnull=True,
                    language=language,
                )
                .values_list("species_id", flat=True)
                .distinct()
            )

        plans: list[_SpeciesPlan] = []
        species_skipped = 0
        audio_missing_descriptions_skipped = 0

        for sp in species_list:
            tr = translations_by_species_id.get(sp.id)
            has_desc = bool(
                tr
                and tr.descriptions
                and any(isinstance(p, str) and p.strip() for p in tr.descriptions)
            )
            has_audio = bool(tr and tr.audio_description)
            has_questions = sp.id in existing_question_species_ids

            needs_desc = (not skip_descriptions) and (force or not has_desc)
            wants_audio = (not skip_audio) and (force or not has_audio)
            can_have_desc = has_desc or needs_desc
            needs_audio = wants_audio and can_have_desc
            needs_questions = with_questions and (force or not has_questions)

            if wants_audio and not can_have_desc:
                audio_missing_descriptions_skipped += 1
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipping audio for {sp} (ID: {sp.id}): "
                        f"no '{language}' descriptions available and --skip-descriptions is set."
                    )
                )

            if not (needs_desc or needs_audio or needs_questions):
                species_skipped += 1
                continue

            plans.append(
                _SpeciesPlan(
                    species=sp,
                    needs_descriptions=needs_desc,
                    needs_audio=needs_audio,
                    needs_questions=needs_questions,
                    has_descriptions=has_desc,
                    has_audio=has_audio,
                    has_questions=has_questions,
                )
            )

        if limit is not None:
            plans = plans[:limit]

        scope_label = (
            "all species"
            if all_species
            else (f"user '{user.username}'" if user is not None else "observed species")
        )
        self.stdout.write(
            f"Target language '{language}' ({scope_label}): "
            f"{len(species_list)} matched, {len(plans)} to process, "
            f"{species_skipped} already up-to-date."
        )

        if dry_run:
            for idx, plan in enumerate(plans, start=1):
                actions = ", ".join(plan.planned_actions(force=force))
                self.stdout.write(
                    f"  [DRY RUN] [{idx}/{len(plans)}] "
                    f"{plan.species} ({plan.species.scientificNameWithoutAuthor}, ID: {plan.species.id}): "
                    f"{actions}"
                )
            self.stdout.write(
                self.style.SUCCESS(
                    f"[DRY RUN] Would process {len(plans)} species "
                    f"(skipped={species_skipped})."
                )
            )
            return

        if not plans:
            self.stdout.write(
                self.style.SUCCESS(
                    f"All matching species already have '{language}' translations "
                    f"(skipped={species_skipped})."
                )
            )
            return

        stats = {
            "descriptions_generated": 0,
            "descriptions_failed": 0,
            "audio_generated": 0,
            "audio_skipped": audio_missing_descriptions_skipped,
            "audio_failed": 0,
            "questions_species_generated": 0,
            "questions_created": 0,
            "questions_failed": 0,
        }

        if workers == 1 or len(plans) <= 1:
            self._run_sequential(plans, language=language, force=force, stats=stats)
        else:
            self._run_concurrent(
                plans,
                language=language,
                force=force,
                workers=workers,
                stats=stats,
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Translation warming complete for language '{language}'!"
            )
        )
        self.stdout.write(f"  Species processed:      {len(plans)}")
        self.stdout.write(f"  Species skipped:        {species_skipped}")
        self.stdout.write(
            f"  Descriptions generated: {stats['descriptions_generated']} "
            f"(failed: {stats['descriptions_failed']})"
        )
        self.stdout.write(
            f"  Audio generated:        {stats['audio_generated']} "
            f"(skipped: {stats['audio_skipped']}, failed: {stats['audio_failed']})"
        )
        if with_questions:
            self.stdout.write(
                f"  Questions generated:    {stats['questions_created']} across "
                f"{stats['questions_species_generated']} species "
                f"(failed: {stats['questions_failed']})"
            )

    def _generate_audio_for_plan(
        self,
        plan: _SpeciesPlan,
        *,
        language: str,
        force: bool,
        stats: dict,
    ) -> None:
        species = plan.species
        translation = SpeciesTranslation.objects.filter(
            species=species, language=language
        ).first()
        if not translation or not translation.descriptions:
            stats["audio_skipped"] += 1
            self.stdout.write(
                self.style.WARNING(
                    f"    Audio skipped for {species}: no '{language}' descriptions available."
                )
            )
            return

        old_audio_name = (
            translation.audio_description.name
            if translation.audio_description
            else ""
        )
        cleared_for_force = False
        if force and old_audio_name:
            translation.audio_description = ""
            translation.save(update_fields=["audio_description", "updated_at"])
            cleared_for_force = True

        try:
            ok = generate_audio_description(species, language=language)
        except Exception as exc:
            ok = False
            self.stdout.write(
                self.style.ERROR(f"    Audio error for {species}: {exc}")
            )
            logger.exception(
                "Error generating %s audio description for %s",
                language,
                species.scientificNameWithoutAuthor,
            )

        if ok:
            stats["audio_generated"] += 1
            translation.refresh_from_db()
            if (
                cleared_for_force
                and old_audio_name
                and translation.audio_description
                and translation.audio_description.name != old_audio_name
            ):
                try:
                    translation.audio_description.storage.delete(old_audio_name)
                except Exception as cleanup_exc:
                    logger.warning(
                        "Failed to clean up replaced audio file %s: %s",
                        old_audio_name,
                        cleanup_exc,
                    )
            _set_prefetched_translation(species, translation)
            audio_name = (
                translation.audio_description.name
                if translation.audio_description
                else "(generated)"
            )
            self.stdout.write(self.style.SUCCESS(f"    Audio OK: {audio_name}"))
        else:
            stats["audio_failed"] += 1
            if cleared_for_force and old_audio_name:
                translation.refresh_from_db()
                if not translation.audio_description:
                    translation.audio_description = old_audio_name
                    translation.save(
                        update_fields=["audio_description", "updated_at"]
                    )
                    _set_prefetched_translation(species, translation)
            self.stdout.write(
                self.style.WARNING(f"    Audio failed for {species}.")
            )

    def _run_sequential(
        self,
        plans: list[_SpeciesPlan],
        *,
        language: str,
        force: bool,
        stats: dict,
    ) -> None:
        total = len(plans)
        for idx, plan in enumerate(plans, start=1):
            sp = plan.species
            self.stdout.write(
                f"  [{idx}/{total}] Processing {sp} "
                f"({sp.scientificNameWithoutAuthor}, ID: {sp.id})..."
            )

            if plan.needs_descriptions:
                try:
                    descriptions, raw_response = generate_descriptions(
                        generate_text=generate_text,
                        species=sp,
                        material=None,
                        language=language,
                    )
                    if descriptions:
                        translation = _save_descriptions_translation(
                            sp, language, descriptions, raw_response
                        )
                        stats["descriptions_generated"] += 1
                        common_label = (
                            translation.common_names[0]
                            if translation.common_names
                            else sp.scientificNameWithoutAuthor
                        )
                        self.stdout.write(
                            self.style.SUCCESS(
                                f"    Descriptions OK ({len(descriptions)} paragraphs, name='{common_label}')"
                            )
                        )
                    else:
                        stats["descriptions_failed"] += 1
                        self.stdout.write(
                            self.style.WARNING(
                                f"    Descriptions failed for {sp} (empty result)."
                            )
                        )
                except Exception as exc:
                    stats["descriptions_failed"] += 1
                    self.stdout.write(
                        self.style.ERROR(f"    Descriptions error for {sp}: {exc}")
                    )
                    logger.exception(
                        "Error generating %s descriptions for %s",
                        language,
                        sp.scientificNameWithoutAuthor,
                    )

            if plan.needs_audio:
                self._generate_audio_for_plan(
                    plan, language=language, force=force, stats=stats
                )

            if plan.needs_questions:
                try:
                    descriptions = sp.get_descriptions(language)
                    material = format_descriptions_material(descriptions) or None
                    questions, _ = generate_questions(
                        generate_text=generate_text,
                        species=sp,
                        material=material,
                        language=language,
                    )
                    if questions:
                        created = _save_localized_questions(
                            sp, language, questions, force=force
                        )
                        stats["questions_species_generated"] += 1
                        stats["questions_created"] += len(created)
                        self.stdout.write(
                            self.style.SUCCESS(
                                f"    Questions OK ({len(created)} created)"
                            )
                        )
                    else:
                        stats["questions_failed"] += 1
                        self.stdout.write(
                            self.style.WARNING(
                                f"    Questions failed for {sp} (empty result)."
                            )
                        )
                except Exception as exc:
                    stats["questions_failed"] += 1
                    self.stdout.write(
                        self.style.ERROR(f"    Questions error for {sp}: {exc}")
                    )
                    logger.exception(
                        "Error generating %s questions for %s",
                        language,
                        sp.scientificNameWithoutAuthor,
                    )

    def _run_concurrent(
        self,
        plans: list[_SpeciesPlan],
        *,
        language: str,
        force: bool,
        workers: int,
        stats: dict,
    ) -> None:
        # Stage 1: Generate descriptions concurrently (LLM + Wikipedia only in workers;
        # all SQLite writes happen sequentially on the main thread).
        desc_plans = [p for p in plans if p.needs_descriptions]
        if desc_plans:
            self.stdout.write(
                f"Stage 1: Generating '{language}' descriptions for "
                f"{len(desc_plans)} species with {workers} workers..."
            )
            completed = 0
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = {
                    executor.submit(
                        generate_descriptions,
                        generate_text=generate_text,
                        species=plan.species,
                        material=None,
                        language=language,
                    ): plan
                    for plan in desc_plans
                }
                for future in as_completed(futures):
                    plan = futures[future]
                    sp = plan.species
                    completed += 1
                    try:
                        descriptions, raw_response = future.result()
                    except Exception as exc:
                        stats["descriptions_failed"] += 1
                        self.stdout.write(
                            self.style.ERROR(
                                f"  [{completed}/{len(desc_plans)}] Descriptions error for {sp}: {exc}"
                            )
                        )
                        logger.exception(
                            "Error generating %s descriptions for %s",
                            language,
                            sp.scientificNameWithoutAuthor,
                        )
                        continue

                    if descriptions:
                        translation = _save_descriptions_translation(
                            sp, language, descriptions, raw_response
                        )
                        stats["descriptions_generated"] += 1
                        common_label = (
                            translation.common_names[0]
                            if translation.common_names
                            else sp.scientificNameWithoutAuthor
                        )
                        self.stdout.write(
                            self.style.SUCCESS(
                                f"  [{completed}/{len(desc_plans)}] Descriptions OK: {sp} -> '{common_label}'"
                            )
                        )
                    else:
                        stats["descriptions_failed"] += 1
                        self.stdout.write(
                            self.style.WARNING(
                                f"  [{completed}/{len(desc_plans)}] Descriptions failed: {sp} (empty result)"
                            )
                        )

        # Stage 2: Audio descriptions run sequentially on the main thread because
        # generate_audio_description reads/writes SQLite directly.
        audio_plans = [p for p in plans if p.needs_audio]
        if audio_plans:
            self.stdout.write(
                f"Stage 2: Generating '{language}' audio descriptions for "
                f"{len(audio_plans)} species..."
            )
            for idx, plan in enumerate(audio_plans, start=1):
                self.stdout.write(
                    f"  [{idx}/{len(audio_plans)}] Audio for {plan.species}..."
                )
                self._generate_audio_for_plan(
                    plan, language=language, force=force, stats=stats
                )

        # Stage 3: Generate localized quiz questions concurrently; write SQLite on main thread.
        question_plans = [p for p in plans if p.needs_questions]
        if question_plans:
            self.stdout.write(
                f"Stage 3: Generating '{language}' quiz questions for "
                f"{len(question_plans)} species with {workers} workers..."
            )
            prepared = []
            for plan in question_plans:
                descriptions = plan.species.get_descriptions(language)
                material = format_descriptions_material(descriptions) or None
                prepared.append((plan, material))

            completed = 0
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = {
                    executor.submit(
                        generate_questions,
                        generate_text=generate_text,
                        species=plan.species,
                        material=material,
                        language=language,
                    ): plan
                    for plan, material in prepared
                }
                for future in as_completed(futures):
                    plan = futures[future]
                    sp = plan.species
                    completed += 1
                    try:
                        questions, _ = future.result()
                    except Exception as exc:
                        stats["questions_failed"] += 1
                        self.stdout.write(
                            self.style.ERROR(
                                f"  [{completed}/{len(question_plans)}] Questions error for {sp}: {exc}"
                            )
                        )
                        logger.exception(
                            "Error generating %s questions for %s",
                            language,
                            sp.scientificNameWithoutAuthor,
                        )
                        continue

                    if questions:
                        created = _save_localized_questions(
                            sp, language, questions, force=force
                        )
                        stats["questions_species_generated"] += 1
                        stats["questions_created"] += len(created)
                        self.stdout.write(
                            self.style.SUCCESS(
                                f"  [{completed}/{len(question_plans)}] Questions OK: {sp} ({len(created)} created)"
                            )
                        )
                    else:
                        stats["questions_failed"] += 1
                        self.stdout.write(
                            self.style.WARNING(
                                f"  [{completed}/{len(question_plans)}] Questions failed: {sp} (empty result)"
                            )
                        )
