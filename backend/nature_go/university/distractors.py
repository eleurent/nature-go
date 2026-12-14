from functools import lru_cache
import random
from typing import Optional

from django.db.models.functions import Lower

from nature_go.i18n import DEFAULT_LANGUAGE, normalize_language
from observation.models import Species
from poster.posters import POSTERS

from .models import MultipleChoiceQuestion

BROAD_COUNTRY_POSTER_SUFFIXES = ('_uk', '_france', '_us')

VISUAL_QUESTION_PROMPTS = {
    MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PLATE: (
        'Which species is this?'
    ),
    MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PHOTO: (
        'Which species is shown in this photo?'
    ),
}

VISUAL_QUESTION_PROMPTS_BY_LANG = {
    'en': VISUAL_QUESTION_PROMPTS,
    'fr': {
        MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PLATE: (
            'Quelle est cette espèce ?'
        ),
        MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PHOTO: (
            'Quelle espèce apparaît sur cette photo ?'
        ),
    },
}


def is_broad_country_poster(poster_id: str) -> bool:
    return poster_id.endswith(BROAD_COUNTRY_POSTER_SUFFIXES)


@lru_cache(maxsize=1)
def get_poster_indexes() -> tuple[dict[str, tuple[str, ...]], dict[str, frozenset[str]]]:
    """Build cached reverse index from scientific name (lowercase) -> poster IDs,
    preferring thematic/taxonomic posters before broad country posters, plus
    poster_id -> frozenset of lowercase scientific names.
    """
    thematic_by_sci: dict[str, list[str]] = {}
    broad_by_sci: dict[str, list[str]] = {}
    species_by_poster: dict[str, frozenset[str]] = {}

    for poster_id, config in POSTERS.items():
        names = []
        for field in ('species', 'species_extended'):
            for sci in config.get(field, ()):
                if isinstance(sci, str) and sci.strip():
                    names.append(sci.strip().lower())
        unique_names = frozenset(names)
        species_by_poster[poster_id] = unique_names

        target_map = broad_by_sci if is_broad_country_poster(poster_id) else thematic_by_sci
        for sci_lower in unique_names:
            target_map.setdefault(sci_lower, []).append(poster_id)

    all_sci = set(thematic_by_sci.keys()) | set(broad_by_sci.keys())
    sci_to_posters: dict[str, tuple[str, ...]] = {}
    for sci_lower in all_sci:
        ordered = thematic_by_sci.get(sci_lower, []) + broad_by_sci.get(sci_lower, [])
        sci_to_posters[sci_lower] = tuple(ordered)

    return sci_to_posters, species_by_poster


def _species_label(species: Species, language: str = DEFAULT_LANGUAGE) -> str:
    return species.get_display_name(language).strip()


def _pick_from_queryset(
    qs,
    *,
    needed: int,
    exclude_ids: set[int],
    used_labels: set[str],
    prefer_common_names: bool = False,
    language: str = DEFAULT_LANGUAGE,
) -> list[Species]:
    if needed <= 0:
        return []

    filtered_qs = qs.exclude(id__in=exclude_ids)
    sample_cap = max(needed * 6, 18)

    if prefer_common_names:
        with_common_ids = list(
            filtered_qs.exclude(commonNames=[])
            .exclude(commonNames__isnull=True)
            .values_list('id', flat=True)
        )
        random.shuffle(with_common_ids)
        sampled_ids = with_common_ids[:sample_cap]

        if len(sampled_ids) < sample_cap:
            other_ids = list(
                filtered_qs.exclude(id__in=sampled_ids).values_list('id', flat=True)
            )
            random.shuffle(other_ids)
            sampled_ids.extend(other_ids[: sample_cap - len(sampled_ids)])
    else:
        all_ids = list(filtered_qs.values_list('id', flat=True))
        if not all_ids:
            return []
        random.shuffle(all_ids)
        sampled_ids = all_ids[:sample_cap]

    if not sampled_ids:
        return []

    lang = normalize_language(language)
    fetch_qs = Species.objects.filter(id__in=sampled_ids).only(
        'id', 'type', 'scientificNameWithoutAuthor', 'commonNames', 'genus', 'family'
    )
    if lang != DEFAULT_LANGUAGE:
        fetch_qs = fetch_qs.prefetch_related('translations')
    by_id = {sp.id: sp for sp in fetch_qs}

    picked: list[Species] = []
    for sp_id in sampled_ids:
        sp = by_id.get(sp_id)
        if sp is None:
            continue
        label = _species_label(sp, lang)
        label_key = label.lower()
        if not label_key or label_key in used_labels:
            continue
        used_labels.add(label_key)
        exclude_ids.add(sp.id)
        picked.append(sp)
        if len(picked) >= needed:
            break
    return picked


def select_distractors(
    species: Species,
    count: int = 3,
    language: str = DEFAULT_LANGUAGE,
) -> tuple[list[Species], str]:
    """Select up to `count` distractors from the full Species catalog using a
    4-tier taxonomic/thematic fallback and return `(distractors, difficulty)`.

    Tiers:
      1. Same type + same genus -> Hard (20 XP)
      2. Same type + same family -> Hard (20 XP)
      3. Same thematic POSTERS group -> Medium (10 XP)
      4. Same type fallback (preferring non-empty commonNames) -> Easy (5 XP)
    """
    lang = normalize_language(language)
    exclude_ids = {species.id}
    used_labels = {_species_label(species, lang).lower()}
    picked: list[Species] = []
    tiers_used: list[int] = []

    base_qs = Species.objects.filter(type=species.type)

    # Tier 1: Same type + same genus
    genus = (species.genus or '').strip()
    if genus and len(picked) < count:
        t1 = _pick_from_queryset(
            base_qs.filter(genus__iexact=genus),
            needed=count - len(picked),
            exclude_ids=exclude_ids,
            used_labels=used_labels,
            language=lang,
        )
        picked.extend(t1)
        tiers_used.extend([1] * len(t1))

    # Tier 2: Same type + same family
    family = (species.family or '').strip()
    if family and len(picked) < count:
        t2 = _pick_from_queryset(
            base_qs.filter(family__iexact=family),
            needed=count - len(picked),
            exclude_ids=exclude_ids,
            used_labels=used_labels,
            language=lang,
        )
        picked.extend(t2)
        tiers_used.extend([2] * len(t2))

    # Tier 3: Same thematic POSTERS group (prefer thematic over broad country posters)
    if len(picked) < count:
        sci_to_posters, species_by_poster = get_poster_indexes()
        sci_lower = (species.scientificNameWithoutAuthor or '').strip().lower()
        poster_ids = sci_to_posters.get(sci_lower, ())
        thematic_posters = [pid for pid in poster_ids if not is_broad_country_poster(pid)]
        broad_posters = [pid for pid in poster_ids if is_broad_country_poster(pid)]

        def _poster_candidates(pids: list[str]) -> list[str]:
            names: set[str] = set()
            for pid in pids:
                names.update(species_by_poster.get(pid, frozenset()))
            names.discard(sci_lower)
            return list(names)

        thematic_names = _poster_candidates(thematic_posters)
        if thematic_names and len(picked) < count:
            t3_thematic = _pick_from_queryset(
                base_qs.annotate(
                    sci_lower=Lower('scientificNameWithoutAuthor')
                ).filter(sci_lower__in=thematic_names),
                needed=count - len(picked),
                exclude_ids=exclude_ids,
                used_labels=used_labels,
                language=lang,
            )
            picked.extend(t3_thematic)
            tiers_used.extend([3] * len(t3_thematic))

        # If thematic posters were insufficient, try broad country posters as secondary Tier 3
        if len(picked) < count and broad_posters:
            broad_names = _poster_candidates(broad_posters)
            if broad_names:
                t3_broad = _pick_from_queryset(
                    base_qs.annotate(
                        sci_lower=Lower('scientificNameWithoutAuthor')
                    ).filter(sci_lower__in=broad_names),
                    needed=count - len(picked),
                    exclude_ids=exclude_ids,
                    used_labels=used_labels,
                    language=lang,
                )
                picked.extend(t3_broad)
                tiers_used.extend([3] * len(t3_broad))

    # Tier 4: Same type fallback (preferring non-empty commonNames)
    if len(picked) < count:
        t4 = _pick_from_queryset(
            base_qs,
            needed=count - len(picked),
            exclude_ids=exclude_ids,
            used_labels=used_labels,
            prefer_common_names=True,
            language=lang,
        )
        picked.extend(t4)
        tiers_used.extend([4] * len(t4))

    difficulty = _compute_difficulty(tiers_used)
    return picked, difficulty


def _compute_difficulty(tiers_used: list[int]) -> str:
    if not tiers_used:
        return MultipleChoiceQuestion.DIFFICULTY_EASY
    total = len(tiers_used)
    hard_count = sum(1 for t in tiers_used if t in (1, 2))
    medium_or_hard_count = sum(1 for t in tiers_used if t in (1, 2, 3))

    threshold = 2 if total >= 2 else 1
    if hard_count >= threshold:
        return MultipleChoiceQuestion.DIFFICULTY_HARD
    if medium_or_hard_count >= threshold:
        return MultipleChoiceQuestion.DIFFICULTY_MEDIUM
    return MultipleChoiceQuestion.DIFFICULTY_EASY


def mint_visual_question(
    user,
    species: Species,
    question_type: str,
    source_observation=None,
    language: str = DEFAULT_LANGUAGE,
) -> Optional[MultipleChoiceQuestion]:
    """Mint a fresh per-user visual MultipleChoiceQuestion with freshly shuffled choices."""
    if question_type not in VISUAL_QUESTION_PROMPTS:
        raise ValueError(f'Unsupported visual question_type: {question_type}')

    lang = normalize_language(language)
    distractors, difficulty = select_distractors(species, count=3, language=lang)
    if not distractors:
        return None

    correct_label = _species_label(species, lang)
    choice_entries = [(correct_label, True)] + [
        (_species_label(d, lang), False) for d in distractors
    ]
    random.shuffle(choice_entries)

    choices = [label for label, _ in choice_entries]
    correct_index = next(idx for idx, (_, is_target) in enumerate(choice_entries) if is_target)

    prompts = VISUAL_QUESTION_PROMPTS_BY_LANG.get(lang, VISUAL_QUESTION_PROMPTS)

    return MultipleChoiceQuestion.objects.create(
        species=species,
        question=prompts[question_type],
        choices=choices,
        correct_choice=correct_index,
        question_type=question_type,
        difficulty=difficulty,
        language=lang,
        source_observation=source_observation,
        owner=user,
    )
