from django.db import models
from django.db.models import Avg, Case, Count, F, Sum, When
from rest_framework import serializers
from .models import Profile

class ProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    xp = serializers.IntegerField(read_only=True)
    level = serializers.IntegerField(read_only=True)
    content_unlocked = serializers.JSONField(read_only=True)
    current_level_xp = serializers.SerializerMethodField()
    next_level_xp = serializers.SerializerMethodField()
    species_count = serializers.SerializerMethodField()
    observations_count = serializers.SerializerMethodField()
    quiz_count = serializers.SerializerMethodField()
    quiz_mean_score = serializers.SerializerMethodField()
    class Meta:
        model = Profile
        fields = [
             'username', 
             'avatar',
             'language',
             'xp', 
             'level', 
             'content_unlocked', 
             'current_level_xp', 
             'next_level_xp',
             'species_count',
             'observations_count',
             'quiz_count',
             'quiz_mean_score',
        ]
        lookup_field = 'username'

    def get_current_level_xp(self, instance):
         return instance.level_xp(instance.level)

    def get_next_level_xp(self, instance):
         return instance.level_xp(instance.level + 1)
    
    def get_species_count(self, instance):
        return (
            instance.user.observation_set.exclude(species=None)
            .values('species')
            .distinct()
            .count()
        )

    def get_observations_count(self, instance):
        return instance.user.observation_set.exclude(species=None).count()
    
    def get_quiz_count(self, instance):
        return instance.user.quiz_set.count()

    def get_quiz_mean_score(self, instance):
        answered_ids = list(
            instance.user.quiz_set.annotate(
                question_count=Count('multiple_choice_questions', distinct=True),
                answer_count=Count('multiplechoiceuseranswer__question_id', distinct=True),
            )
            .filter(question_count__gt=0, answer_count=F('question_count'))
            .values_list('id', flat=True)
        )
        if not answered_ids:
            return None

        return (
            instance.user.quiz_set.filter(id__in=answered_ids)
            .annotate(
                correct_answers=Sum(
                    Case(
                        When(
                            multiplechoiceuseranswer__user_answer=F(
                                'multiplechoiceuseranswer__question__correct_choice'
                            ),
                            then=1,
                        ),
                        default=0,
                        output_field=models.IntegerField(),
                    )
                )
            )
            .aggregate(Avg('correct_answers'))['correct_answers__avg']
        )