from django.db import transaction
from rest_framework import serializers

from nature_go.i18n import get_request_language, normalize_language
from observation.models import Observation, UserSpeciesIllustration
from user_profile.signals import xp_gained

from .models import MultipleChoiceQuestion, Quiz, MultipleChoiceUserAnswer
from .spaced_repetition import record_answer


class MultipleChoiceQuestionSerializer(serializers.ModelSerializer):
    species_name = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = MultipleChoiceQuestion
        fields = [
            'id',
            'species',
            'question',
            'choices',
            'species_name',
            'question_type',
            'difficulty',
            'image_url',
        ]

    def get_species_name(self, obj):
        if obj.question_type != MultipleChoiceQuestion.QUESTION_TYPE_TEXT:
            return ''
        request = self.context.get('request')
        lang = get_request_language(request) if request is not None else normalize_language(getattr(obj, 'language', 'en'))
        return obj.species.get_display_name(lang)

    def _build_media_url(self, file_field):
        if not file_field:
            return None
        url = file_field.url
        request = self.context.get('request')
        if request is not None:
            return request.build_absolute_uri(url)
        return url

    def _get_user_illustration(self, user, species_id):
        if not user or not user.is_authenticated:
            return None
        cache = getattr(self, '_user_illustration_cache', None)
        if cache is None:
            cache = self._user_illustration_cache = {}
        key = (user.pk, species_id)
        if key not in cache:
            ui = (
                UserSpeciesIllustration.objects.filter(
                    user=user, species_id=species_id
                )
                .exclude(illustration='')
                .first()
            )
            cache[key] = ui if (ui and bool(ui.illustration)) else None
        return cache[key]

    def get_image_url(self, obj):
        if obj.question_type == MultipleChoiceQuestion.QUESTION_TYPE_TEXT:
            return None

        request = self.context.get('request')
        user = obj.owner or (
            getattr(request, 'user', None) if request is not None else None
        )

        if obj.question_type == MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PLATE:
            user_illustration = self._get_user_illustration(user, obj.species_id)
            if user_illustration:
                return self._build_media_url(user_illustration.illustration)
            if bool(obj.species.illustration_transparent):
                return self._build_media_url(obj.species.illustration_transparent)
            if bool(obj.species.illustration):
                return self._build_media_url(obj.species.illustration)
            return None

        if obj.question_type == MultipleChoiceQuestion.QUESTION_TYPE_VISUAL_PHOTO:
            if (
                obj.source_observation_id
                and obj.source_observation
                and bool(obj.source_observation.image)
            ):
                return self._build_media_url(obj.source_observation.image)
            if user and user.is_authenticated:
                fallback_obs = (
                    Observation.objects.filter(user=user, species_id=obj.species_id)
                    .exclude(image='')
                    .order_by('-datetime', '-id')
                    .first()
                )
                if fallback_obs and bool(fallback_obs.image):
                    return self._build_media_url(fallback_obs.image)
            return None

        return None


class AdminMultipleChoiceQuestionSerializer(MultipleChoiceQuestionSerializer):
    # Same with added admin-only fields
    class Meta:
        model = MultipleChoiceQuestion
        fields = [
            'id',
            'species',
            'question',
            'choices',
            'species_name',
            'question_type',
            'difficulty',
            'paragraph_index',
            'image_url',
            'correct_choice',
        ]


class MultipleChoiceUserAnswerSerializer(serializers.ModelSerializer):
    is_correct = serializers.ReadOnlyField()
    correct_choice = serializers.IntegerField(
        source='question.correct_choice', read_only=True
    )
    species_id = serializers.IntegerField(
        source='question.species_id', read_only=True
    )
    species_name = serializers.SerializerMethodField()
    scientific_name = serializers.CharField(
        source='question.species.scientificNameWithoutAuthor', read_only=True
    )

    class Meta:
        model = MultipleChoiceUserAnswer
        fields = [
            'id',
            'quiz',
            'question',
            'user_answer',
            'is_correct',
            'correct_choice',
            'species_id',
            'species_name',
            'scientific_name',
        ]

    def get_species_name(self, obj):
        request = self.context.get('request')
        lang = (
            get_request_language(request)
            if request is not None
            else normalize_language(getattr(obj.question, 'language', 'en'))
        )
        return obj.question.species.get_display_name(lang)


class QuizSerializer(serializers.ModelSerializer):
    multiple_choice_questions = MultipleChoiceQuestionSerializer(many=True, read_only=True)
    multiplechoiceuseranswer_set = MultipleChoiceUserAnswerSerializer(many=True, required=False)

    class Meta:
        model = Quiz
        fields = [
            'id',
            'user',
            'mode',
            'multiple_choice_questions',
            'datetime',
            'multiplechoiceuseranswer_set',
            'xp',
        ]
        read_only_fields = ('user', 'mode', 'multiple_choice_questions', 'datetime', 'xp')

    def update(self, instance, validated_data):
        # the serializer can only append new user answers; submitted answers are immutable
        answers = validated_data.get('multiplechoiceuseranswer_set')

        with transaction.atomic():
            instance = Quiz.objects.select_for_update().get(pk=instance.pk)
            if instance.xp:
                raise serializers.ValidationError(
                    'This quiz has already been completed and graded.'
                )

            if answers is not None:
                valid_question_ids = set(
                    instance.multiple_choice_questions.values_list('id', flat=True)
                )
                existing_by_qid = {
                    ua.question_id: ua
                    for ua in instance.multiplechoiceuseranswer_set.all()
                }
                seen_question_ids = set()
                new_answers = []
                for answer in answers:
                    q_id = answer['question'].id
                    if q_id not in valid_question_ids:
                        raise serializers.ValidationError(
                            'Question does not belong to this quiz.'
                        )
                    if q_id in seen_question_ids:
                        raise serializers.ValidationError(
                            'Duplicate answers for the same question are not allowed.'
                        )
                    seen_question_ids.add(q_id)
                    if q_id in existing_by_qid:
                        if existing_by_qid[q_id].user_answer != answer['user_answer']:
                            raise serializers.ValidationError(
                                'Cannot modify an already submitted answer.'
                            )
                        continue
                    new_answer = dict(answer)
                    new_answer['quiz'] = instance
                    new_answers.append(new_answer)

                for answer in new_answers:
                    created_answer = MultipleChoiceUserAnswer.objects.create(**answer)
                    record_answer(
                        user=instance.user,
                        question=created_answer.question,
                        is_correct=created_answer.is_correct,
                    )

            if not instance.xp and instance.is_answered:
                from notifications.models import Notification
                from notifications.serializers import NotificationSerializer
                from notifications.services import notify_quiz_completed
                from user_profile.models import Profile

                profile, _ = Profile.objects.select_for_update().get_or_create(
                    user=instance.user
                )
                old_level = profile.level
                last_notif = (
                    Notification.objects.filter(user=instance.user)
                    .order_by('-id')
                    .first()
                )
                last_notif_id = last_notif.id if last_notif else 0

                xp_gained.send(sender=instance.__class__, instance=instance)
                instance.refresh_from_db()
                profile.refresh_from_db()

                xp_total = int((instance.xp or {}).get('total', 0))
                user_answers = list(
                    instance.multiplechoiceuseranswer_set.select_related('question')
                )
                correct_count = sum(1 for a in user_answers if a.is_correct)
                total_count = instance.multiple_choice_questions.count()
                notify_quiz_completed(
                    user=instance.user,
                    quiz=instance,
                    xp_total=xp_total,
                    correct_count=correct_count,
                    total_count=total_count,
                )

                achievements = {}
                if profile.level > old_level:
                    achievements['level_up'] = {
                        'old_level': old_level,
                        'new_level': profile.level,
                    }
                if achievements:
                    instance._achievements = achievements

                created_notifs = Notification.objects.filter(
                    user=instance.user, id__gt=last_notif_id
                ).order_by('id')
                if created_notifs.exists():
                    instance._notifications = NotificationSerializer(
                        created_notifs, many=True
                    ).data

        return instance

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if hasattr(instance, '_achievements'):
            data['achievements'] = instance._achievements
        if hasattr(instance, '_notifications'):
            data['notifications'] = instance._notifications
        return data
