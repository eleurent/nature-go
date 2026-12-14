from dataclasses import dataclass
from datetime import timedelta
import random
from typing import Optional

from django.db.models import Count, Q
from django.utils import timezone

from nature_go.i18n import DEFAULT_LANGUAGE, normalize_language
from observation.models import Observation, Species, UserSpeciesIllustration

from .distractors import mint_visual_question
from .models import MultipleChoiceQuestion, Quiz, SpacedRepetitionCard

MASTERED_BOX_THRESHOLD = 4
DEFAULT_QUIZ_SIZE = 5
MIXED_VISUAL_TARGET = 3
MIXED_TEXT_TARGET = 2


@dataclass
class _Candidate:
    card_key: str
    species: Species
    modality: str  # 'text' or 'visual'
    question_type: str  # 'text', 'visual_plate', 'visual_photo'
    question: Optional[MultipleChoiceQuestion] = None
    observations: Optional[list] = None


def record_answer(
    user,
    question: MultipleChoiceQuestion,
    is_correct: bool,
    now=None,
) -> SpacedRepetitionCard:
    """Update (or create) the user's canonical SpacedRepetitionCard using SM-2 / Leitner."""
    now = now or timezone.now()
    card_key = question.get_card_key()

    card, _ = SpacedRepetitionCard.objects.select_for_update().get_or_create(
        user=user,
        card_key=card_key,
        defaults={
            'species': question.species,
            'due_at': now,
        },
    )

    if is_correct:
        card.repetitions += 1
        if card.repetitions == 1:
            card.interval_days = 1.0
        elif card.repetitions == 2:
            card.interval_days = 3.0
        else:
            card.interval_days = min(90.0, round(card.interval_days * card.ease_factor, 1))
        card.ease_factor = round(min(3.0, card.ease_factor + 0.1), 4)
        card.box = min(5, card.box + 1)
    else:
        card.repetitions = 0
        card.lapses += 1
        card.interval_days = 0.25
        card.ease_factor = round(max(1.3, card.ease_factor - 0.2), 4)
        card.box = max(0, card.box - 1)

    card.last_reviewed_at = now
    card.due_at = now + timedelta(days=card.interval_days)
    card.save()
    return card


def get_user_stats(user, now=None) -> dict:
    """Compute mastery ledger statistics for the user across all disciplines."""
    now = now or timezone.now()
    rows = (
        SpacedRepetitionCard.objects.filter(user=user)
        .values('species__type')
        .annotate(
            total_cards=Count('id'),
            due_count=Count('id', filter=Q(due_at__lte=now)),
            mastered_count=Count('id', filter=Q(box__gte=MASTERED_BOX_THRESHOLD)),
        )
    )

    by_type = {
        Species.BIRD_TYPE: {'due_count': 0, 'mastered_count': 0, 'total_cards': 0},
        Species.PLANT_TYPE: {'due_count': 0, 'mastered_count': 0, 'total_cards': 0},
        Species.INSECT_TYPE: {'due_count': 0, 'mastered_count': 0, 'total_cards': 0},
    }

    total_due = 0
    total_mastered = 0
    total_cards = 0

    for row in rows:
        stype = row['species__type']
        due = int(row['due_count'] or 0)
        mastered = int(row['mastered_count'] or 0)
        total = int(row['total_cards'] or 0)
        total_due += due
        total_mastered += mastered
        total_cards += total
        if stype in by_type:
            by_type[stype] = {
                'due_count': due,
                'mastered_count': mastered,
                'total_cards': total,
            }

    return {
        'due_count': total_due,
        'mastered_count': total_mastered,
        'total_cards': total_cards,
        'by_type': by_type,
    }


def _species_has_plate(species: Species, user_sketch_species_ids: set[int]) -> bool:
    return (
        species.id in user_sketch_species_ids
        or bool(species.illustration_transparent)
        or bool(species.illustration)
    )


def _gather_eligible_candidates(
    user,
    mode: str = Quiz.MODE_MIXED,
    species_type: Optional[str] = None,
    language: str = DEFAULT_LANGUAGE,
) -> list[_Candidate]:
    lang = normalize_language(language)
    obs_qs = (
        Observation.objects.filter(user=user, species__isnull=False)
        .select_related('species')
        .prefetch_related('species__translations')
    )
    if species_type:
        obs_qs = obs_qs.filter(species__type=species_type)

    obs_count_by_species: dict[int, int] = {}
    species_by_id: dict[int, Species] = {}
    photo_obs_by_species: dict[int, list[Observation]] = {}

    for obs in obs_qs:
        sp = obs.species
        if sp is None:
            continue
        species_by_id[sp.id] = sp
        obs_count_by_species[sp.id] = obs_count_by_species.get(sp.id, 0) + 1
        if bool(obs.image):
            photo_obs_by_species.setdefault(sp.id, []).append(obs)

    if not species_by_id:
        return []

    observed_ids = list(species_by_id.keys())
    candidates: list[_Candidate] = []

    # Text candidates (shared text questions unlocked by observation count)
    if mode in (Quiz.MODE_MIXED, Quiz.MODE_TEXT):
        text_questions = MultipleChoiceQuestion.objects.filter(
            species_id__in=observed_ids,
            question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
            owner__isnull=True,
            language=lang,
        ).select_related('species').prefetch_related('species__translations')
        for q in text_questions:
            obs_count = obs_count_by_species.get(q.species_id, 0)
            if q.paragraph_index is not None and q.paragraph_index >= obs_count:
                continue
            candidates.append(
                _Candidate(
                    card_key=f'text:{q.id}',
                    species=q.species,
                    modality='text',
                    question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
                    question=q,
                )
            )

    # Visual candidates (plate & field photo)
    if mode in (Quiz.MODE_MIXED, Quiz.MODE_VISUAL):
        # Check which species types have >= 2 species in the catalog so distractors exist
        observed_types = {sp.type for sp in species_by_id.values()}
        type_counts = dict(
            Species.objects.filter(type__in=observed_types)
            .values('type')
            .annotate(c=Count('id'))
            .values_list('type', 'c')
        )

        user_sketch_species_ids = set(
            UserSpeciesIllustration.objects.filter(
                user=user,
                species_id__in=observed_ids,
            )
            .exclude(illustration='')
            .values_list('species_id', flat=True)
        )

        for sp_id, sp in species_by_id.items():
            if type_counts.get(sp.type, 0) < 2:
                continue

            if _species_has_plate(sp, user_sketch_species_ids):
                candidates.append(
                    _Candidate(
                        card_key=f'visual_plate:{sp_id}',
                        species=sp,
                        modality='visual',
                        question_type=MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PLATE,
                    )
                )

            photos = photo_obs_by_species.get(sp_id)
            if photos:
                candidates.append(
                    _Candidate(
                        card_key=f'visual_photo:{sp_id}',
                        species=sp,
                        modality='visual',
                        question_type=MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PHOTO,
                        observations=photos,
                    )
                )

    return candidates


def _interleave_for_mixed(items: list[_Candidate]) -> list[_Candidate]:
    """Order unseen candidates to favor ~3 visual + 2 text in mixed mode."""
    visuals = [c for c in items if c.modality == 'visual']
    texts = [c for c in items if c.modality == 'text']
    random.shuffle(visuals)
    random.shuffle(texts)

    result: list[_Candidate] = []
    v_idx = 0
    t_idx = 0
    # Pattern: V, T, V, T, V ... then remaining
    pattern = ('visual', 'text', 'visual', 'text', 'visual')
    for slot in pattern:
        if slot == 'visual' and v_idx < len(visuals):
            result.append(visuals[v_idx])
            v_idx += 1
        elif slot == 'text' and t_idx < len(texts):
            result.append(texts[t_idx])
            t_idx += 1
    result.extend(visuals[v_idx:])
    result.extend(texts[t_idx:])
    return result


def assemble_quiz_questions(
    user,
    mode: str = Quiz.MODE_MIXED,
    species_type: Optional[str] = None,
    target_count: int = DEFAULT_QUIZ_SIZE,
    now=None,
    language: str = DEFAULT_LANGUAGE,
) -> list[MultipleChoiceQuestion]:
    """Assemble up to `target_count` questions for an exam sitting:
      1. Overdue / lapsed cards (earliest due_at / highest lapses first)
      2. Unseen eligible cards (in mixed mode, targeting ~3 visual + 2 text)
      3. Review-ahead fallback (soonest due_at first)

    Enforces max 1 question per species when >= `target_count` distinct species
    are available in the eligible candidate pool.
    """
    now = now or timezone.now()
    lang = normalize_language(language)
    candidates = _gather_eligible_candidates(
        user, mode=mode, species_type=species_type, language=lang
    )
    if not candidates:
        return []

    candidate_keys = [c.card_key for c in candidates]
    cards_by_key = {
        card.card_key: card
        for card in SpacedRepetitionCard.objects.filter(
            user=user, card_key__in=candidate_keys
        )
    }

    overdue: list[_Candidate] = []
    unseen: list[_Candidate] = []
    review_ahead: list[_Candidate] = []

    for cand in candidates:
        card = cards_by_key.get(cand.card_key)
        if card is None:
            unseen.append(cand)
        elif card.due_at <= now:
            overdue.append(cand)
        else:
            review_ahead.append(cand)

    overdue.sort(
        key=lambda c: (
            cards_by_key[c.card_key].due_at,
            -cards_by_key[c.card_key].lapses,
        )
    )
    if mode == Quiz.MODE_MIXED:
        unseen = _interleave_for_mixed(unseen)
    else:
        random.shuffle(unseen)

    review_ahead.sort(key=lambda c: cards_by_key[c.card_key].due_at)

    ordered_buckets = [overdue, unseen, review_ahead]

    selected_candidates: list[_Candidate] = []
    used_card_keys: set[str] = set()
    used_species_ids: set[int] = set()
    modality_counts = {'visual': 0, 'text': 0}

    def _can_take(cand: _Candidate, enforce_unique_species: bool, enforce_mixed_quota: bool) -> bool:
        if cand.card_key in used_card_keys:
            return False
        if enforce_unique_species and cand.species.id in used_species_ids:
            return False
        if enforce_mixed_quota and mode == Quiz.MODE_MIXED:
            if cand.modality == 'visual' and modality_counts['visual'] >= MIXED_VISUAL_TARGET:
                return False
            if cand.modality == 'text' and modality_counts['text'] >= MIXED_TEXT_TARGET:
                return False
        return True

    def _pick_pass(enforce_unique_species: bool, enforce_mixed_quota: bool) -> None:
        for bucket in ordered_buckets:
            for cand in bucket:
                if len(selected_candidates) >= target_count:
                    return
                if not _can_take(cand, enforce_unique_species, enforce_mixed_quota):
                    continue
                selected_candidates.append(cand)
                used_card_keys.add(cand.card_key)
                used_species_ids.add(cand.species.id)
                modality_counts[cand.modality] += 1

    # Pass 1: unique species + mixed quota (if mixed) — respects overdue -> unseen -> review_ahead
    # Note: for overdue cards specifically, always honor overdue priority before quota if needed,
    # so we run overdue with unique species first, then unseen/review_ahead with quota.
    if mode == Quiz.MODE_MIXED:
        # Take overdue first (unique species)
        for cand in overdue:
            if len(selected_candidates) >= target_count:
                break
            if cand.card_key in used_card_keys or cand.species.id in used_species_ids:
                continue
            selected_candidates.append(cand)
            used_card_keys.add(cand.card_key)
            used_species_ids.add(cand.species.id)
            modality_counts[cand.modality] += 1

        # Fill remaining with unique species + ~3 visual / 2 text target
        _pick_pass(enforce_unique_species=True, enforce_mixed_quota=True)
        # Relax mixed quota while still enforcing unique species
        _pick_pass(enforce_unique_species=True, enforce_mixed_quota=False)
        # If fewer than target_count distinct species exist, relax unique species (try quota first)
        _pick_pass(enforce_unique_species=False, enforce_mixed_quota=True)
        _pick_pass(enforce_unique_species=False, enforce_mixed_quota=False)
    else:
        _pick_pass(enforce_unique_species=True, enforce_mixed_quota=False)
        _pick_pass(enforce_unique_species=False, enforce_mixed_quota=False)

    # Materialize selected candidates into MultipleChoiceQuestion objects
    questions: list[MultipleChoiceQuestion] = []
    for cand in selected_candidates:
        if cand.question_type == MultipleChoiceQuestion.QUESTION_TYPE_TEXT:
            if cand.question is not None:
                questions.append(cand.question)
        elif cand.question_type == MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PLATE:
            q = mint_visual_question(
                user=user,
                species=cand.species,
                question_type=MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PLATE,
                language=lang,
            )
            if q is not None:
                questions.append(q)
        elif cand.question_type == MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PHOTO:
            obs = random.choice(cand.observations) if cand.observations else None
            if obs is None:
                continue
            q = mint_visual_question(
                user=user,
                species=cand.species,
                question_type=MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PHOTO,
                source_observation=obs,
                language=lang,
            )
            if q is not None:
                questions.append(q)

    return questions
