from datetime import timedelta
import logging

from django.db.models import Exists, OuterRef, Prefetch
from django.utils import timezone
from generation.gemini import generate_text
from generation.question_generation import (
    format_descriptions_material,
    generate_questions,
)
from observation.models import Observation, Species
from rest_framework import generics, permissions, serializers
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import MultipleChoiceQuestion, MultipleChoiceUserAnswer, Quiz
from .permissions import IsAdminOrObservedSpecies, IsOwner
from .serializers import (
    AdminMultipleChoiceQuestionSerializer,
    MultipleChoiceQuestionSerializer,
    QuizSerializer,
)
from .spaced_repetition import assemble_quiz_questions, get_user_stats

logger = logging.getLogger(__name__)

VALID_MODES = {choice[0] for choice in Quiz.MODE_CHOICES}
VALID_SPECIES_TYPES = {choice[0] for choice in Species.SPECIES_TYPE_CHOICES}
LAZY_BACKFILL_MAX_SPECIES = 2


def _quiz_queryset():
    return Quiz.objects.prefetch_related(
        Prefetch(
            'multiple_choice_questions',
            queryset=MultipleChoiceQuestion.objects.select_related(
                'species', 'source_observation', 'owner'
            ),
        ),
        Prefetch(
            'multiplechoiceuseranswer_set',
            queryset=MultipleChoiceUserAnswer.objects.select_related(
                'question', 'question__species'
            ),
        ),
    )


def _create_text_questions_for_species(species: Species) -> list[MultipleChoiceQuestion]:
    material = format_descriptions_material(species.descriptions or [])
    if not material:
        return []
    generated, _ = generate_questions(
        generate_text=generate_text,
        species=species,
        material=material,
    )
    if not generated:
        return []
    created = [
        MultipleChoiceQuestion(
            species=species,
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
    MultipleChoiceQuestion.objects.bulk_create(created)
    return created


def _backfill_missing_text_questions(
    user,
    species_type=None,
    max_species: int = LAZY_BACKFILL_MAX_SPECIES,
) -> int:
    """Best-effort lazy backfill of shared text questions for up to `max_species`
    observed species that have descriptions but 0 shared text questions.
    Never raises if Gemini is unavailable.
    """
    obs_qs = Observation.objects.filter(user=user, species__isnull=False)
    if species_type:
        obs_qs = obs_qs.filter(species__type=species_type)
    observed_ids = list(obs_qs.values_list('species_id', flat=True).distinct())
    if not observed_ids:
        return 0

    has_text_q = MultipleChoiceQuestion.objects.filter(
        species=OuterRef('pk'),
        question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
        owner__isnull=True,
    )
    candidates = (
        Species.objects.filter(id__in=observed_ids)
        .annotate(has_text=Exists(has_text_q))
        .filter(has_text=False)
        .exclude(descriptions=[])
        .exclude(descriptions__isnull=True)
        .order_by('id')
    )

    created_count = 0
    processed = 0
    for species in candidates:
        if processed >= max_species:
            break
        if not species.descriptions or not any(
            isinstance(p, str) and p.strip() for p in species.descriptions
        ):
            continue
        processed += 1
        try:
            created = _create_text_questions_for_species(species)
            created_count += len(created)
        except Exception as exc:
            logger.warning(
                'Lazy question backfill failed for species %s: %s',
                species.id,
                exc,
            )
    return created_count


def _parse_bool(value, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ('true', '1', 'yes'):
            return True
        if lowered in ('false', '0', 'no'):
            return False
    return bool(value)


def _parse_quiz_options(request, *, is_post: bool):
    source = request.data if is_post else request.query_params
    raw_mode = source.get('mode') if hasattr(source, 'get') else None
    raw_species_type = source.get('species_type') if hasattr(source, 'get') else None
    has_force_new = hasattr(source, '__contains__') and ('force_new' in source)
    raw_force_new = source.get('force_new') if has_force_new else None

    explicit_mode = None
    if raw_mode not in (None, ''):
        if raw_mode not in VALID_MODES:
            raise serializers.ValidationError(
                {'mode': f"Invalid mode '{raw_mode}'. Must be one of: mixed, visual, text."}
            )
        explicit_mode = raw_mode

    species_type = None
    if raw_species_type not in (None, '', 'all'):
        if raw_species_type not in VALID_SPECIES_TYPES:
            raise serializers.ValidationError(
                {
                    'species_type': (
                        f"Invalid species_type '{raw_species_type}'. "
                        "Must be one of: bird, plant, insect."
                    )
                }
            )
        species_type = raw_species_type

    if is_post:
        force_new = _parse_bool(raw_force_new, default=True) if has_force_new else True
    else:
        force_new = _parse_bool(raw_force_new, default=False) if has_force_new else False

    return explicit_mode, species_type, force_new


def _find_active_unfinished_quiz(user, mode=None, species_type=None):
    qs = (
        _quiz_queryset()
        .filter(
            user=user,
            datetime__gte=timezone.now() - timedelta(hours=24),
        )
        .order_by('-datetime', '-id')
    )
    if mode is not None:
        qs = qs.filter(mode=mode)

    for quiz in qs:
        if quiz.is_answered:
            continue
        if species_type is not None:
            questions = list(quiz.multiple_choice_questions.all())
            if not questions or any(q.species.type != species_type for q in questions):
                continue
        return quiz
    return None


def _create_quiz_for_user(
    user,
    serializer,
    *,
    mode: str = Quiz.MODE_MIXED,
    species_type=None,
):
    if mode in (Quiz.MODE_MIXED, Quiz.MODE_TEXT):
        _backfill_missing_text_questions(user, species_type=species_type)

    questions = assemble_quiz_questions(
        user=user,
        mode=mode,
        species_type=species_type,
        target_count=5,
    )
    if not questions:
        raise serializers.ValidationError(
            'Cannot create a quiz because no eligible species with questions have been observed.'
        )
    serializer.save(user=user, mode=mode, multiple_choice_questions=questions)


class MultipleChoiceQuestionListCreate(generics.ListCreateAPIView):
    queryset = MultipleChoiceQuestion.objects.select_related('species').all()
    serializer_class = AdminMultipleChoiceQuestionSerializer
    permission_classes = [permissions.IsAdminUser]


class MultipleChoiceQuestionRetrieveUpdateDestroy(generics.RetrieveUpdateDestroyAPIView):
    queryset = MultipleChoiceQuestion.objects.select_related('species').all()
    serializer_class = AdminMultipleChoiceQuestionSerializer
    permission_classes = [permissions.IsAdminUser]


class MultipleChoiceQuestionGeneration(generics.GenericAPIView):
    queryset = Species.objects.all()
    serializer_class = MultipleChoiceQuestionSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrObservedSpecies]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'ai_generation'

    def post(self, request, *args, **kwargs):
        del request, args, kwargs
        species = self.get_object()
        questions_qs = species.multiplechoicequestion_set.filter(
            question_type=MultipleChoiceQuestion.QUESTION_TYPE_TEXT,
            owner__isnull=True,
        ).select_related('species')
        if species.descriptions and not questions_qs.exists():
            questions = _create_text_questions_for_species(species)
        else:
            questions = questions_qs.all()

        serializer = self.get_serializer(questions, many=True)
        return Response(serializer.data)


class QuizCreateView(generics.CreateAPIView):
    queryset = _quiz_queryset()
    serializer_class = QuizSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def perform_create(self, serializer):
        explicit_mode, species_type, _ = _parse_quiz_options(
            self.request, is_post=self.request.method == 'POST'
        )
        _create_quiz_for_user(
            self.request.user,
            serializer,
            mode=explicit_mode or Quiz.MODE_MIXED,
            species_type=species_type,
        )

    def get(self, request, *args, **kwargs):
        return self.create(request, *args, **kwargs)


class QuizGetOrCreateView(generics.RetrieveAPIView, generics.CreateAPIView):
    queryset = _quiz_queryset()
    serializer_class = QuizSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def perform_create(self, serializer):
        explicit_mode, species_type, _ = _parse_quiz_options(
            self.request, is_post=self.request.method == 'POST'
        )
        _create_quiz_for_user(
            self.request.user,
            serializer,
            mode=explicit_mode or Quiz.MODE_MIXED,
            species_type=species_type,
        )

    def retrieve(self, request, *args, **kwargs):
        explicit_mode, species_type, force_new = _parse_quiz_options(
            request, is_post=False
        )
        if not force_new:
            existing = _find_active_unfinished_quiz(
                request.user, mode=explicit_mode, species_type=species_type
            )
            if existing is not None:
                serializer = self.get_serializer(existing)
                return Response(serializer.data)
        return self.create(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        if request.method == 'POST':
            explicit_mode, species_type, force_new = _parse_quiz_options(
                request, is_post=True
            )
            if not force_new:
                existing = _find_active_unfinished_quiz(
                    request.user,
                    mode=explicit_mode or Quiz.MODE_MIXED,
                    species_type=species_type,
                )
                if existing is not None:
                    serializer = self.get_serializer(existing)
                    return Response(serializer.data)
        return super().create(request, *args, **kwargs)


class QuizRetrieveUpdateView(generics.RetrieveUpdateAPIView):
    queryset = _quiz_queryset()
    serializer_class = QuizSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwner]


class UniversityStatsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(get_user_stats(request.user))


