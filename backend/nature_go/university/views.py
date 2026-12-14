from datetime import timedelta
import random

from django.db.models import Prefetch
from django.utils import timezone
from generation.gemini import generate_text
from generation.question_generation import generate_questions
from observation.models import Observation, Species
from rest_framework import generics, permissions, serializers
from rest_framework.response import Response

from .models import MultipleChoiceQuestion, MultipleChoiceUserAnswer, Quiz
from .permissions import IsOwner
from .serializers import (
    AdminMultipleChoiceQuestionSerializer,
    MultipleChoiceQuestionSerializer,
    QuizSerializer,
)


def _quiz_queryset():
    return Quiz.objects.prefetch_related(
        Prefetch(
            'multiple_choice_questions',
            queryset=MultipleChoiceQuestion.objects.select_related('species'),
        ),
        Prefetch(
            'multiplechoiceuseranswer_set',
            queryset=MultipleChoiceUserAnswer.objects.select_related('question'),
        ),
    )


def _create_quiz_for_user(user, serializer):
    observed_species = Observation.objects.filter(user=user).values_list(
        'species__id', flat=True
    )
    question_ids = list(
        MultipleChoiceQuestion.objects.filter(species__id__in=observed_species)
        .values_list('id', flat=True)
    )
    if not question_ids:
        raise serializers.ValidationError(
            'Cannot create a quiz because no species with questions have been observed.'
        )
    sampled_ids = random.sample(question_ids, min(5, len(question_ids)))
    questions = list(
        MultipleChoiceQuestion.objects.filter(id__in=sampled_ids).select_related(
            'species'
        )
    )
    serializer.save(user=user, multiple_choice_questions=questions)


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
  permission_classes = [permissions.IsAdminUser]

  def post(self, request, *args, **kwargs):
    del request, args, kwargs
    species = self.get_object()
    questions_qs = species.multiplechoicequestion_set.select_related('species')
    if species.descriptions and not questions_qs.exists():
        material = '\n '.join(species.descriptions)
        generated, _ = generate_questions(
            generate_text=generate_text,
            species=species,
            material=material,
        )
        created = [
            MultipleChoiceQuestion(
                species=species,
                **q
            )
            for q in generated
        ]
        MultipleChoiceQuestion.objects.bulk_create(created)
        questions = created
    else:
        questions = questions_qs.all()

    serializer = self.get_serializer(questions, many=True)
    return Response(serializer.data)


class QuizCreateView(generics.CreateAPIView):
    queryset = _quiz_queryset()
    serializer_class = QuizSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def perform_create(self, serializer):
        _create_quiz_for_user(self.request.user, serializer)

    def get(self, request, *args, **kwargs):
        return self.create(request, *args, **kwargs)


class QuizGetOrCreateView(generics.RetrieveAPIView, generics.CreateAPIView):
    queryset = _quiz_queryset()
    serializer_class = QuizSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def perform_create(self, serializer):
        _create_quiz_for_user(self.request.user, serializer)

    def retrieve(self, request, *args, **kwargs):
        recent_quizzes = _quiz_queryset().filter(
            user=self.request.user,
            datetime__gte=timezone.now() - timedelta(hours=24),
        )
        quizzes = [quiz for quiz in recent_quizzes if not quiz.is_answered]

        if quizzes:
            serializer = self.get_serializer(quizzes[0])
            return Response(serializer.data)
        return self.create(request, *args, **kwargs)


class QuizRetrieveUpdateView(generics.RetrieveUpdateAPIView):
    queryset = _quiz_queryset()
    serializer_class = QuizSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwner]

