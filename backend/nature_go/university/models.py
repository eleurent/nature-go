from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone

from nature_go.i18n import DEFAULT_LANGUAGE, LANGUAGE_CHOICES
import observation


class MultipleChoiceQuestion(models.Model):
    QUESTION_TYPE_TEXT = 'text'
    QUESTION_TYPE_VISUAL_PLATE = 'visual_plate'
    QUESTION_TYPE_VISUAL_PHOTO = 'visual_photo'
    QUESTION_TYPE_CHOICES = [
        (QUESTION_TYPE_TEXT, 'Text'),
        (QUESTION_TYPE_VISUAL_PLATE, 'Visual Plate'),
        (QUESTION_TYPE_VISUAL_PHOTO, 'Field Photo'),
    ]

    DIFFICULTY_EASY = 'Easy'
    DIFFICULTY_MEDIUM = 'Medium'
    DIFFICULTY_HARD = 'Hard'
    DIFFICULTY_CHOICES = [
        (DIFFICULTY_EASY, 'Easy'),
        (DIFFICULTY_MEDIUM, 'Medium'),
        (DIFFICULTY_HARD, 'Hard'),
    ]

    species = models.ForeignKey(observation.models.Species, on_delete=models.CASCADE)
    question = models.TextField()
    choices = models.JSONField(default=list)
    correct_choice = models.IntegerField()  # don't serialize ;)
    question_type = models.CharField(
        max_length=16,
        choices=QUESTION_TYPE_CHOICES,
        default=QUESTION_TYPE_TEXT,
    )
    difficulty = models.CharField(
        max_length=10,
        choices=DIFFICULTY_CHOICES,
        default=DIFFICULTY_MEDIUM,
    )
    language = models.CharField(
        max_length=8,
        choices=LANGUAGE_CHOICES,
        default=DEFAULT_LANGUAGE,
    )
    paragraph_index = models.PositiveSmallIntegerField(null=True, blank=True)
    source_observation = models.ForeignKey(
        'observation.Observation',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    owner = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )

    def get_card_key(self) -> str:
        if self.question_type == self.QUESTION_TYPE_VISUAL_PLATE:
            return f'visual_plate:{self.species_id}'
        if self.question_type == self.QUESTION_TYPE_VISUAL_PHOTO:
            return f'visual_photo:{self.species_id}'
        return f'text:{self.id}'

    def __str__(self):
        return f'{self.species.scientificNameWithoutAuthor} - {self.question}'


class Quiz(models.Model):
    MODE_MIXED = 'mixed'
    MODE_VISUAL = 'visual'
    MODE_TEXT = 'text'
    MODE_CHOICES = [
        (MODE_MIXED, 'Mixed'),
        (MODE_VISUAL, 'Visual'),
        (MODE_TEXT, 'Text'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    multiple_choice_questions = models.ManyToManyField(MultipleChoiceQuestion)
    datetime = models.DateTimeField(auto_now_add=True, blank=True)
    xp = models.JSONField(default=dict, blank=True, null=True)
    mode = models.CharField(
        max_length=16,
        choices=MODE_CHOICES,
        default=MODE_MIXED,
    )

    class Meta:
        verbose_name_plural = 'Quizzes'

    @property
    def is_answered(self):
        question_count = self.multiple_choice_questions.count()
        if question_count == 0:
            return False
        return (
            self.multiplechoiceuseranswer_set.values('question_id')
            .distinct()
            .count()
            == question_count
        )


class MultipleChoiceUserAnswer(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE)
    question = models.ForeignKey(MultipleChoiceQuestion, on_delete=models.CASCADE)
    user_answer = models.IntegerField()

    @property
    def is_correct(self):
        return self.user_answer == self.question.correct_choice


class SpacedRepetitionCard(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='spaced_repetition_cards',
    )
    species = models.ForeignKey(
        'observation.Species',
        on_delete=models.CASCADE,
        related_name='spaced_repetition_cards',
    )
    card_key = models.CharField(max_length=64)
    box = models.PositiveSmallIntegerField(default=0)
    ease_factor = models.FloatField(default=2.5)
    interval_days = models.FloatField(default=0.0)
    repetitions = models.PositiveIntegerField(default=0)
    lapses = models.PositiveIntegerField(default=0)
    due_at = models.DateTimeField(default=timezone.now)
    last_reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'card_key'],
                name='unique_user_card_key',
            ),
        ]
        indexes = [
            models.Index(
                fields=['user', 'due_at'],
                name='sr_card_user_due_idx',
            ),
        ]

    def __str__(self):
        return f'{self.user.username} - {self.card_key} (box {self.box})'

