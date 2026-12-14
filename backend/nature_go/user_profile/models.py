import math
from django.db import models
from django.contrib.auth.models import User

from nature_go.i18n import DEFAULT_LANGUAGE, LANGUAGE_CHOICES
from university.models import MultipleChoiceUserAnswer, Quiz
from observation.models import Observation


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True)
    avatar = models.CharField(max_length=20, default='', blank=True)
    language = models.CharField(
        max_length=8,
        choices=LANGUAGE_CHOICES,
        default=DEFAULT_LANGUAGE,
    )
    xp = models.IntegerField(default=0)
    level = models.IntegerField(default=1)
    content_unlocked = models.JSONField(default=dict)

    def __str__(self):
        return self.user.username
    
    def level_xp(self, level):
        return 10 * level ** 3 - 10

    def gain_xp_from(self, instance):
        if hasattr(instance, 'xp') and instance.xp: return
        if isinstance(instance, Quiz):
            instance.xp = compute_quiz_xp(instance)
        elif isinstance(instance, Observation):
            instance.xp = compute_observation_xp(instance)
        else:
            raise ValueError(f'Unkown XP source: {instance}')
        instance.save()
        old_level = self.level
        self.xp += int(instance.xp['total'])
        while self.xp >= self.level_xp(self.level + 1):
            self.level += 1
        self.save()
        if self.level > old_level:
            from .signals import level_up
            level_up.send(
                sender=self.__class__,
                user=self.user,
                old_level=old_level,
                new_level=self.level,
            )


def compute_observation_xp(obs: Observation) -> dict:
    if obs.species is None:
        return {'total': 0, 'breakdown': []}
    rarity_xp_values = {
        'Very Common': 5,
        'Common': 5,
        'Uncommon': 10,
        'Rare': 20,
        'Legendary': 40,
    }
    rarity_reason = obs.effective_rarity

    rarity_xp = {
        'value': rarity_xp_values.get(rarity_reason, 5),
        'reason': {'Rarity': rarity_reason}
    }

    familiarity_xp_values = {
        'New' : 50,
        'Unfamiliar': 10,
        'Expert': 5
    }
    n_observations = Observation.objects.filter(user=obs.user, species=obs.species).count()
    familiarity_reason = (
        'New' if n_observations <= 1 else
        'Unfamiliar' if n_observations <= 3 else
        'Expert' 
    )
    familiarity_xp = {
        'value': familiarity_xp_values[familiarity_reason],
        'reason': {'Familiarity': familiarity_reason}
    }
    total = sum([xp['value'] for xp in [rarity_xp, familiarity_xp]])
    return {
        'total': total,
        'breakdown': [rarity_xp, familiarity_xp]
    }


def compute_quiz_xp(quiz: Quiz) -> dict:
    answers = quiz.multiplechoiceuseranswer_set.select_related('question').all()
    per_question_xp = [compute_user_answer_xp(mcua) for mcua in answers]
    return {
        'total': int(round(sum(q['total'] for q in per_question_xp))),
        'breakdown': per_question_xp
    }


def compute_user_answer_xp(user_answer) -> dict:
    difficulty_xp_values = {
        'Easy': 5,
        'Medium': 10,
        'Hard': 20,
    }
    raw_difficulty = getattr(user_answer.question, 'difficulty', None) or 'Medium'
    difficulty_reason = raw_difficulty if raw_difficulty in difficulty_xp_values else 'Medium'
    difficulty_xp = {
        'value': difficulty_xp_values[difficulty_reason],
        'reason': {'Difficulty': difficulty_reason}
    }

    question = user_answer.question
    question_type = getattr(question, 'question_type', 'text') or 'text'
    if question_type == 'text':
        n_correct_answers = MultipleChoiceUserAnswer.objects.filter(
            quiz__user=user_answer.quiz.user,
            question=question,
            user_answer=question.correct_choice,
        ).count()
    else:
        n_correct_answers = MultipleChoiceUserAnswer.objects.filter(
            quiz__user=user_answer.quiz.user,
            question__question_type=question_type,
            question__species=question.species,
            user_answer=models.F('question__correct_choice'),
        ).count()
    familiarity_reason = (
        'Unfamiliar' if n_correct_answers <= 3 else
        'Familiar' if n_correct_answers <= 6 else
        'Expert'
    )
    familiarity_xp = {
        'value': float(math.exp((1 - n_correct_answers) / 3)),
        'reason': {'Familiarity ratio': familiarity_reason}
    }

    correctness_xp = {
        'value': bool(user_answer.is_correct),
        'reason': {'Correctness': bool(user_answer.is_correct)}
    }

    total = int(round(difficulty_xp['value'] * familiarity_xp['value'] * (1 if correctness_xp['value'] else 0)))
    return {
        'total': total,
        'breakdown': [difficulty_xp, familiarity_xp, correctness_xp]
    }