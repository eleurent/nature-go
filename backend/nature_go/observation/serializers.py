from io import BytesIO
import os

from django.core.files.base import ContentFile, File as DjangoFile
from PIL import Image, ImageOps, features as pil_features
from rest_framework import serializers
from drf_extra_fields.fields import Base64ImageField

from nature_go.i18n import get_request_language, normalize_language
from observation.models import (
    Observation,
    ObservationPhoto,
    RARITY_RANK,
    Species,
    UserSpeciesIllustration,
    IdentificationResponse,
    IdentificationCandidate,
    normalize_rarity,
)

MAX_OBSERVATION_IMAGE_DIM = 1600


def _get_serializer_lang(serializer) -> str:
    if 'language' in serializer.context:
        return normalize_language(serializer.context['language'])
    return get_request_language(serializer.context.get('request'))


def sanitize_observation_image(image_file, max_dim=MAX_OBSERVATION_IMAGE_DIM):
    """EXIF-transpose, strip metadata, and downscale oversized observation uploads."""
    if not image_file:
        return image_file
    try:
        image_file.seek(0)
        with Image.open(image_file) as img:
            img = ImageOps.exif_transpose(img)
            if img.width > max_dim or img.height > max_dim:
                img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

            has_alpha = img.mode in ('RGBA', 'LA') or (
                img.mode == 'P' and 'transparency' in img.info
            )
            if has_alpha and pil_features.check('webp'):
                converted = img.convert('RGBA')
                clean_img = Image.new('RGBA', converted.size)
                clean_img.paste(converted)
                out_format = 'WEBP'
                ext = '.webp'
                save_kwargs = {'quality': 85, 'method': 4}
            else:
                if has_alpha:
                    rgba = img.convert('RGBA')
                    clean_img = Image.new('RGB', rgba.size, (255, 255, 255))
                    clean_img.paste(rgba, mask=rgba.split()[3])
                else:
                    converted = img.convert('RGB') if img.mode != 'RGB' else img
                    clean_img = Image.new('RGB', converted.size)
                    clean_img.paste(converted)
                out_format = 'JPEG'
                ext = '.jpg'
                save_kwargs = {'quality': 85, 'optimize': True}

            buffer = BytesIO()
            clean_img.save(buffer, format=out_format, **save_kwargs)
    except Exception as exc:
        raise serializers.ValidationError('Invalid image file.') from exc

    raw_name = getattr(image_file, 'name', '') or 'observation'
    base_name = os.path.splitext(os.path.basename(raw_name))[0] or 'observation'
    return ContentFile(buffer.getvalue(), name=f'{base_name}{ext}')


class FlexibleImageField(Base64ImageField):
    """Accepts either an uploaded image File or a base64/data-URL string."""

    def to_internal_value(self, data):
        if isinstance(data, DjangoFile):
            return serializers.ImageField.to_internal_value(self, data)
        return super().to_internal_value(data)


class ObservationPhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ObservationPhoto
        fields = ['id', 'image', 'organ']
        read_only_fields = ['id', 'image', 'organ']


class ObservationSerializer(serializers.ModelSerializer):
    user = serializers.ReadOnlyField(source='user.username')
    identification_response = serializers.ReadOnlyField()
    image = FlexibleImageField(required=False)
    extra_photos = ObservationPhotoSerializer(many=True, read_only=True)
    species_display_name = serializers.SerializerMethodField()
    rarity = serializers.SerializerMethodField()
    rarity_reason = serializers.SerializerMethodField()
    is_vagrant = serializers.SerializerMethodField()

    class Meta:
        model = Observation
        fields = [
            'id',
            'user',
            'image',
            'extra_photos',
            'type',
            'organ',
            'species',
            'species_display_name',
            'location',
            'datetime',
            'identification_response',
            'xp',
            'rarity',
            'rarity_reason',
            'is_vagrant',
        ]
        read_only_fields = ['species', 'xp']

    def validate_image(self, value):
        if not value:
            return value
        return sanitize_observation_image(value)

    def validate(self, attrs):
        if self.instance is None and not attrs.get('image'):
            raise serializers.ValidationError(
                {'image': ['This field is required.']}
            )
        return attrs

    def get_species_display_name(self, obj):
        if not obj.species:
            return ''
        return obj.species.get_display_name(_get_serializer_lang(self))

    def get_rarity(self, obj):
        return obj.effective_rarity

    def get_rarity_reason(self, obj):
        return obj.get_rarity_reason(_get_serializer_lang(self))

    def get_is_vagrant(self, obj):
        return bool(obj.regional_rarity_id and obj.regional_rarity and obj.regional_rarity.is_vagrant)


class SpeciesSmallSerializer(serializers.ModelSerializer):
    illustration_url = serializers.SerializerMethodField()
    display_name = serializers.SerializerMethodField()
    
    class Meta:
        model = Species
        fields = [
            'id',
            'scientificNameWithoutAuthor',
            'illustration_url',
            'display_name',
        ]

    def _get_user_illustration(self, obj):
        request = self.context.get('request')
        user = getattr(request, 'user', None) if request is not None else None
        if not user or not user.is_authenticated:
            return None

        cache = getattr(self, '_user_illustration_cache', None)
        if cache is None:
            cache = self._user_illustration_cache = {}
        cache_key = (obj.pk, user.pk)
        if cache_key in cache:
            return cache[cache_key]

        if hasattr(obj, '_prefetched_user_illustrations'):
            matches = obj._prefetched_user_illustrations
            user_illustration = matches[0] if matches else None
        elif 'user_illustrations_by_species_id' in self.context:
            user_illustration = self.context['user_illustrations_by_species_id'].get(obj.id)
        else:
            user_illustration = UserSpeciesIllustration.objects.filter(
                user=user, species=obj
            ).first()

        result = user_illustration if (user_illustration and bool(user_illustration.illustration)) else None
        cache[cache_key] = result
        return result

    def get_illustration_url(self, obj):
        request = self.context.get('request')
        if request is None:
            return None

        user_illustration = self._get_user_illustration(obj)
        if user_illustration:
            return request.build_absolute_uri(user_illustration.illustration.url)

        if bool(obj.illustration_transparent):
            return request.build_absolute_uri(obj.illustration_transparent.url)
        elif bool(obj.illustration):
            return request.build_absolute_uri(obj.illustration.url)
        else:
            return None
    
    def _get_best_user_observation(self, obj):
        request = self.context.get('request')
        user = getattr(request, 'user', None) if request is not None else None
        if not user or not user.is_authenticated:
            return None

        cache = getattr(self, '_best_user_observation_cache', None)
        if cache is None:
            cache = self._best_user_observation_cache = {}
        cache_key = (obj.pk, user.pk)
        if cache_key in cache:
            return cache[cache_key]

        if hasattr(obj, '_prefetched_user_observations'):
            observations = [o for o in obj._prefetched_user_observations if o.rarity]
        else:
            observations = list(
                Observation.objects.filter(user=user, species=obj)
                .exclude(rarity='')
                .select_related('regional_rarity')
                .only(
                    'id',
                    'rarity',
                    'rarity_reason',
                    'datetime',
                    'regional_rarity_id',
                    'regional_rarity__is_vagrant',
                    'regional_rarity__reason',
                    'regional_rarity__reason_translations',
                )
            )
        if not observations:
            cache[cache_key] = None
            return None

        best = max(
            observations,
            key=lambda o: (
                RARITY_RANK.get(normalize_rarity(o.rarity), 0),
                1 if o.rarity_reason else 0,
                o.datetime.timestamp() if o.datetime else 0,
            ),
        )
        cache[cache_key] = best
        return best

    def get_display_name(self, obj):
        return obj.get_display_name(_get_serializer_lang(self))


class SpeciesListSerializer(SpeciesSmallSerializer):
    rarity = serializers.SerializerMethodField()

    class Meta:
        model = Species
        fields = [
            'id',
            'scientificNameWithoutAuthor',
            'illustration_url',
            'display_name',
            'rarity',
        ]

    def get_rarity(self, obj):
        best_obs = self._get_best_user_observation(obj)
        if best_obs is not None:
            return normalize_rarity(best_obs.rarity)
        return obj.rarity


class SpeciesSearchSerializer(SpeciesSmallSerializer):
    commonNames = serializers.SerializerMethodField()

    class Meta:
        model = Species
        fields = [
            'id',
            'commonNames',
            'scientificNameWithoutAuthor',
            'type',
            'illustration_url',
        ]

    def get_commonNames(self, obj):
        return obj.get_common_names(_get_serializer_lang(self))


class SpeciesSerializer(SpeciesSmallSerializer):
    illustration = Base64ImageField()
    illustration_transparent = Base64ImageField()
    illustration_reference = Base64ImageField()
    illustration_reference_transparent = Base64ImageField()
    illustration_url = serializers.SerializerMethodField()
    has_user_illustration = serializers.SerializerMethodField()
    user_illustration_observation_id = serializers.SerializerMethodField()
    display_name = serializers.SerializerMethodField()
    num_observations_total = serializers.SerializerMethodField()
    num_questions_total = serializers.SerializerMethodField()
    rarity = serializers.SerializerMethodField()
    rarity_reason = serializers.SerializerMethodField()
    is_vagrant = serializers.SerializerMethodField()
    audio_description_url = serializers.SerializerMethodField()
    
    class Meta:
        model = Species
        fields = [
            'id',
            'type',
            'scientificNameWithoutAuthor',
            'commonNames',
            'genus',
            'family',
            'gbif_id',
            'powo_id',
            'wikipedia_word_count',
            'number_of_occurrences',
            'occurences_cdf',
            'rarity_gpt',
            'descriptions',
            'illustration',
            'illustration_transparent',
            'illustration_reference',
            'illustration_reference_transparent',
            'reference_image_url',
            'rarity',
            'rarity_reason',
            'is_vagrant',
            'illustration_url',
            'has_user_illustration',
            'user_illustration_observation_id',
            'display_name',
            'num_observations_total',
            'num_questions_total',
            'audio_description',
            'audio_description_url',
        ]

    def _build_file_url(self, file_field):
        if not file_field or not bool(file_field):
            return None
        url = file_field.url
        request = self.context.get('request')
        if request is not None:
            return request.build_absolute_uri(url)
        return url

    def get_audio_description_url(self, obj):
        lang = _get_serializer_lang(self)
        return self._build_file_url(obj.get_audio_description(lang))

    def to_representation(self, instance):
        data = super().to_representation(instance)
        lang = _get_serializer_lang(self)
        data['commonNames'] = instance.get_common_names(lang)
        data['descriptions'] = instance.get_descriptions(lang)
        audio_url = self._build_file_url(instance.get_audio_description(lang))
        data['audio_description'] = audio_url
        data['audio_description_url'] = audio_url
        return data

    def get_rarity(self, obj):
        best_obs = self._get_best_user_observation(obj)
        if best_obs is not None:
            return normalize_rarity(best_obs.rarity)
        return obj.rarity

    def get_rarity_reason(self, obj):
        best_obs = self._get_best_user_observation(obj)
        if best_obs is not None:
            return best_obs.get_rarity_reason(_get_serializer_lang(self))
        return ''

    def get_is_vagrant(self, obj):
        best_obs = self._get_best_user_observation(obj)
        if best_obs is not None and best_obs.regional_rarity_id and best_obs.regional_rarity:
            return bool(best_obs.regional_rarity.is_vagrant)
        return False

    def get_has_user_illustration(self, obj):
        return self._get_user_illustration(obj) is not None

    def get_user_illustration_observation_id(self, obj):
        user_illustration = self._get_user_illustration(obj)
        return user_illustration.source_observation_id if user_illustration else None

    def get_num_observations_total(self, obj):
        if hasattr(obj, '_num_observations_total'):
            return obj._num_observations_total
        return obj.observation_set.count()

    def get_num_questions_total(self, obj):
        if hasattr(obj, '_num_questions_total'):
            return obj._num_questions_total
        return obj.multiplechoicequestion_set.count()



def serialize_identification_response(response: IdentificationResponse, request=None):
    return {
        'results': [
            serialize_identification_candidate(candidate, request=request)
            for candidate in response.candidates
        ],
        'raw_response': response.raw_response,
    }


def serialize_identification_candidate(candidate: IdentificationCandidate, request=None):
    context = {'request': request} if request is not None else {}
    return {
        'confidence': candidate.confidence,
        'species': SpeciesSerializer(instance=candidate.species, context=context).data,
    }