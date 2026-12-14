import ast
import json
import logging
from django.db import transaction
from django.db.models import Count, F, Min, Prefetch, Q
from drf_extra_fields.fields import Base64ImageField
from generation.audio_description_generation import generate_audio_description
from generation.description_generation import (
    extract_localized_common_name,
    generate_descriptions,
)
from generation.gemini import generate_image, generate_text
from generation.illustration_generation import (
    generate_illustration,
    generate_user_illustration,
)
from generation.rarity_generation import rate_observation_rarity
from identification import gemini, plantnet
from nature_go.i18n import get_request_language, get_user_language
from observation.models import (
    Observation,
    ObservationPhoto,
    Species,
    SpeciesTranslation,
    UserSpeciesIllustration,
)
from observation.permissions import IsAdminOrReadOnly, IsOwner
from observation.serializers import (
    ObservationSerializer,
    SpeciesListSerializer,
    SpeciesSearchSerializer,
    SpeciesSerializer,
    sanitize_observation_image,
    serialize_identification_response,
)
from rest_framework import filters, generics, pagination, permissions, status
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from user_profile.signals import xp_gained

logger = logging.getLogger(__name__)

MAX_EXTRA_PHOTOS = 4
VALID_ORGANS = frozenset(choice[0] for choice in Observation.ORGAN_CHOICES)
VALID_SPECIES_TYPES = frozenset(choice[0] for choice in Species.SPECIES_TYPE_CHOICES)


def _normalize_organ(raw_organ, field_name='organ'):
  if raw_organ in (None, ''):
    return Observation.WHOLE_ORGAN
  cleaned = str(raw_organ).strip().lower()
  if cleaned in ('', 'auto'):
    return Observation.WHOLE_ORGAN
  if cleaned not in VALID_ORGANS:
    raise serializers.ValidationError(
        {field_name: [f'Invalid organ "{raw_organ}".']}
    )
  return cleaned


def _parse_extra_photos(request):
  """Extract, validate, and sanitize up to MAX_EXTRA_PHOTOS extra images + organs."""
  if hasattr(request.data, 'getlist'):
    raw_images = [
        item for item in request.data.getlist('extra_images')
        if item not in (None, '')
    ]
    if not raw_images and hasattr(request.FILES, 'getlist'):
      raw_images = [
          item for item in request.FILES.getlist('extra_images')
          if item not in (None, '')
      ]
    if (
        len(raw_images) == 1
        and isinstance(raw_images[0], str)
        and raw_images[0].strip().startswith('[')
    ):
      try:
        parsed_images = json.loads(raw_images[0])
      except json.JSONDecodeError as exc:
        raise serializers.ValidationError(
            {'extra_images': ['Invalid JSON array for extra_images.']}
        ) from exc
      if not isinstance(parsed_images, list):
        raise serializers.ValidationError(
            {'extra_images': ['Expected a list of images.']}
        )
      raw_images = [item for item in parsed_images if item not in (None, '')]
  else:
    raw = request.data.get('extra_images')
    if raw in (None, ''):
      raw_images = []
    elif isinstance(raw, list):
      raw_images = [item for item in raw if item not in (None, '')]
    else:
      raise serializers.ValidationError(
          {'extra_images': ['Expected a list of images.']}
      )

  if not raw_images:
    return []

  if len(raw_images) > MAX_EXTRA_PHOTOS:
    raise serializers.ValidationError({
        'extra_images': [
            f'At most {MAX_EXTRA_PHOTOS} extra photos are allowed (5 photos'
            ' total).'
        ]
    })

  if hasattr(request.data, 'getlist'):
    raw_organs = request.data.getlist('extra_organs')
    if (
        len(raw_organs) == 1
        and isinstance(raw_organs[0], str)
        and raw_organs[0].strip().startswith('[')
    ):
      try:
        parsed_organs = json.loads(raw_organs[0])
      except json.JSONDecodeError as exc:
        raise serializers.ValidationError(
            {'extra_organs': ['Invalid JSON array for extra_organs.']}
        ) from exc
      if not isinstance(parsed_organs, list):
        raise serializers.ValidationError(
            {'extra_organs': ['Expected a list of organs.']}
        )
      raw_organs = parsed_organs
  else:
    raw_organs_val = request.data.get('extra_organs')
    if raw_organs_val in (None, ''):
      raw_organs = []
    elif isinstance(raw_organs_val, str) and raw_organs_val.strip().startswith(
        '['
    ):
      try:
        parsed_organs = json.loads(raw_organs_val)
      except json.JSONDecodeError as exc:
        raise serializers.ValidationError(
            {'extra_organs': ['Invalid JSON array for extra_organs.']}
        ) from exc
      if not isinstance(parsed_organs, list):
        raise serializers.ValidationError(
            {'extra_organs': ['Expected a list of organs.']}
        )
      raw_organs = parsed_organs
    elif isinstance(raw_organs_val, list):
      raw_organs = raw_organs_val
    else:
      raise serializers.ValidationError(
          {'extra_organs': ['Expected a list of organs.']}
      )

  base64_field = Base64ImageField()
  sanitized_pairs = []
  for idx, raw_item in enumerate(raw_images):
    organ = _normalize_organ(
        raw_organs[idx] if idx < len(raw_organs) else None,
        field_name='extra_organs',
    )
    if isinstance(raw_item, str):
      try:
        file_obj = base64_field.to_internal_value(raw_item)
      except serializers.ValidationError as exc:
        raise serializers.ValidationError({'extra_images': exc.detail}) from exc
    else:
      file_obj = raw_item

    try:
      sanitized_file = sanitize_observation_image(file_obj)
    except serializers.ValidationError as exc:
      raise serializers.ValidationError({'extra_images': exc.detail}) from exc
    sanitized_pairs.append((sanitized_file, organ))

  return sanitized_pairs


def _run_identification_for_observation(
    observation,
    request,
    species_type=None,
    organ=None,
):
  """Run PlantNet or Gemini identification using primary + extra photos."""
  target_type = species_type or observation.type
  target_organ = organ or observation.organ
  extra_photos = list(observation.extra_photos.all())

  if target_type == Species.PLANT_TYPE:
    extra_images = [
        (photo.image.path, photo.organ)
        for photo in extra_photos
        if photo.image
    ]
    if extra_images:
      response = plantnet.plantnet_identify(
          image_path=observation.image.path,
          organ=target_organ,
          extra_images=extra_images,
      )
    else:
      response = plantnet.plantnet_identify(
          image_path=observation.image.path,
          organ=target_organ,
      )
  elif target_type == Species.BIRD_TYPE:
    extra_paths = [photo.image.path for photo in extra_photos if photo.image]
    if extra_paths:
      response = gemini.gemini_identify_few_shot(
          image_path=observation.image.path,
          location=observation.location,
          observed_at=observation.datetime,
          extra_image_paths=extra_paths,
      )
    else:
      response = gemini.gemini_identify_few_shot(
          image_path=observation.image.path,
          location=observation.location,
          observed_at=observation.datetime,
      )
  elif target_type == Species.INSECT_TYPE:
    extra_paths = [photo.image.path for photo in extra_photos if photo.image]
    if extra_paths:
      response = gemini.gemini_identify_insect(
          image_path=observation.image.path,
          location=observation.location,
          observed_at=observation.datetime,
          extra_image_paths=extra_paths,
      )
    else:
      response = gemini.gemini_identify_insect(
          image_path=observation.image.path,
          location=observation.location,
          observed_at=observation.datetime,
      )
  else:
    raise ValueError(f'Unsupported observation type: {target_type}')

  return serialize_identification_response(response, request=request)


def _prefetch_user_illustrations(queryset, user):
  queryset = queryset.prefetch_related('translations')
  if not user or not user.is_authenticated:
    return queryset
  return queryset.prefetch_related(
      Prefetch(
          'user_illustrations',
          queryset=UserSpeciesIllustration.objects.filter(user=user),
          to_attr='_prefetched_user_illustrations',
      ),
      Prefetch(
          'observation_set',
          queryset=Observation.objects.filter(user=user)
          .select_related('regional_rarity')
          .only(
              'id',
              'species_id',
              'rarity',
              'rarity_reason',
              'datetime',
              'regional_rarity_id',
              'regional_rarity__is_vagrant',
              'regional_rarity__reason',
              'regional_rarity__reason_translations',
          ),
          to_attr='_prefetched_user_observations',
      ),
  )


class SpeciesList(generics.ListAPIView):
  serializer_class = SpeciesListSerializer

  def get_queryset(self):
    user = self.request.user
    queryset = Species.objects.filter(observation__user=user).distinct()
    ordered_queryset = queryset.annotate(
        discovery_datetime=Min('observation__datetime')
    ).order_by('-discovery_datetime')
    return _prefetch_user_illustrations(ordered_queryset, user)


class PlantSpeciesList(SpeciesList):

  def get_queryset(self):
    user = self.request.user
    queryset = Species.objects.filter(
        type=Species.PLANT_TYPE, observation__user=user
    ).distinct()
    ordered_queryset = queryset.annotate(
        discovery_datetime=Min('observation__datetime')
    ).order_by('-discovery_datetime')
    return _prefetch_user_illustrations(ordered_queryset, user)


class BirdSpeciesList(SpeciesList):

  def get_queryset(self):
    user = self.request.user
    queryset = Species.objects.filter(
        type=Species.BIRD_TYPE, observation__user=user
    ).distinct()
    ordered_queryset = queryset.annotate(
        discovery_datetime=Min('observation__datetime')
    ).order_by('-discovery_datetime')
    return _prefetch_user_illustrations(ordered_queryset, user)


class InsectSpeciesList(SpeciesList):

  def get_queryset(self):
    user = self.request.user
    queryset = Species.objects.filter(
        type=Species.INSECT_TYPE, observation__user=user
    ).distinct()
    ordered_queryset = queryset.annotate(
        discovery_datetime=Min('observation__datetime')
    ).order_by('-discovery_datetime')
    return _prefetch_user_illustrations(ordered_queryset, user)


class SpeciesAllList(generics.ListCreateAPIView):
  """This view should return a list of all the species in the database.

  It can be filtered, ordered, and paginated. For instance, to get the top-100
  species with no illustration and highest number of occurences, use
  /path/to/view/?illustration__exact=''&ordering=-occurences_cdf&limit=100
  """

  serializer_class = SpeciesSerializer
  permission_classes = [permissions.IsAdminUser]
  filter_backends = [filters.OrderingFilter]
  pagination_class = pagination.LimitOffsetPagination
  ordering_fields = ['occurences_cdf', 'rarity_gpt']
  ALLOWED_LOOKUPS = {
      'exact',
      'iexact',
      'contains',
      'icontains',
      'startswith',
      'istartswith',
      'endswith',
      'iendswith',
      'isnull',
      'gt',
      'gte',
      'lt',
      'lte',
      'in',
  }

  def get_queryset(self):
    queryset = Species.objects.all()
    valid_fields = {f.name for f in Species._meta.concrete_fields}
    query_filters = Q()
    for param, value in self.request.query_params.items():
      parts = param.split('__')
      if len(parts) == 1:
        if parts[0] not in valid_fields:
          continue
      elif len(parts) == 2:
        if parts[0] not in valid_fields or parts[1] not in self.ALLOWED_LOOKUPS:
          continue
      else:
        continue
      try:
        parsed_value = ast.literal_eval(value)
      except (ValueError, SyntaxError):
        parsed_value = value
      query_filters &= Q(**{param: parsed_value})
    queryset = queryset.filter(query_filters).annotate(
        _num_observations_total=Count('observation', distinct=True),
        _num_questions_total=Count('multiplechoicequestion', distinct=True),
    )
    return _prefetch_user_illustrations(queryset, self.request.user)


class SpeciesLabeledList(generics.ListCreateAPIView):
  """This view should return a list of labeled/unlabeled species in the database.

  ordered by number of observations and occurences.

  - Set desired species type with ?type=bird/plant
  - Change ordering by listing ordering params, e.g.:
    ?ordering=-observation_count&ordering=-rarity_gpt&ordering=-occurences_cdf
  - Filter by either illustration, descriptions, or multiplechoicequestions =
  True/False.
  - Paginate with limit=100.
  """

  serializer_class = SpeciesSerializer
  permission_classes = [permissions.IsAdminUser]
  pagination_class = pagination.LimitOffsetPagination
  ALLOWED_ORDERING_FIELDS = {
      'observation_count',
      '-observation_count',
      'occurences_cdf',
      '-occurences_cdf',
      'rarity_gpt',
      '-rarity_gpt',
      'id',
      '-id',
  }

  def get_queryset(self):
    queryset = Species.objects.all()
    if 'type' in self.request.query_params:
      queryset = queryset.filter(type=self.request.query_params['type'])
    if 'illustration' in self.request.query_params:
      filter = Q(illustration__isnull=True) | Q(illustration__exact='')
      if self.request.query_params['illustration'] == 'True':
        queryset = queryset.exclude(filter)
      else:
        queryset = queryset.filter(filter)
    if 'illustration_transparent' in self.request.query_params:
      filter = Q(illustration_transparent__isnull=True) | Q(
          illustration_transparent__exact=''
      )
      if self.request.query_params['illustration_transparent'] == 'True':
        queryset = queryset.exclude(filter)
      else:
        queryset = queryset.filter(filter)
    if 'descriptions' in self.request.query_params:
      filter = Q(descriptions__isnull=True) | Q(descriptions__exact=[])
      if self.request.query_params['descriptions'] == 'True':
        queryset = queryset.exclude(filter)
      else:
        queryset = queryset.filter(filter)
    if 'multiplechoicequestions' in self.request.query_params:
      has_questions = (
          self.request.query_params['multiplechoicequestions'] == 'True'
      )
      queryset = queryset.filter(
          Q(multiplechoicequestion__isnull=not has_questions)
      )

    raw_ordering = self.request.GET.getlist(
        'ordering', ['-observation_count', '-occurences_cdf']
    )
    ordering = [f for f in raw_ordering if f in self.ALLOWED_ORDERING_FIELDS]
    if not ordering:
      ordering = ['-observation_count', '-occurences_cdf']
    queryset = queryset.annotate(
        observation_count=Count('observation', distinct=True),
        _num_observations_total=Count('observation', distinct=True),
        _num_questions_total=Count('multiplechoicequestion', distinct=True),
    ).order_by(*ordering)

    return _prefetch_user_illustrations(queryset, self.request.user)


class SpeciesDetail(generics.RetrieveUpdateAPIView):
  queryset = Species.objects.all()
  serializer_class = SpeciesSerializer
  permission_classes = [IsAdminOrReadOnly]

  def get_queryset(self):
    queryset = Species.objects.annotate(
        _num_observations_total=Count('observation', distinct=True),
        _num_questions_total=Count('multiplechoicequestion', distinct=True),
    )
    return _prefetch_user_illustrations(queryset, self.request.user)

  def get_serializer_context(self):
    context = super().get_serializer_context()
    context.update({'request': self.request})
    return context


class SpeciesGenerateDescription(generics.GenericAPIView):
  queryset = Species.objects.all()
  serializer_class = SpeciesSerializer
  throttle_classes = [ScopedRateThrottle]
  throttle_scope = 'ai_generation'

  def post(self, request, *args, **kwargs):
    del args, kwargs
    lang = get_request_language(request)
    species = self.get_object()

    if lang == 'en':
      if not species.descriptions:
        species.descriptions, _ = generate_descriptions(
            generate_text=generate_text,
            species=species,
            material=None,
        )
        if species.descriptions:
          species.save(update_fields=['descriptions'])
    else:
      existing = SpeciesTranslation.objects.filter(
          species=species, language=lang
      ).first()
      if not existing or not existing.descriptions:
        descriptions, raw_response = generate_descriptions(
            generate_text=generate_text,
            species=species,
            material=None,
            language=lang,
        )
        if descriptions:
          localized_name = extract_localized_common_name(raw_response)
          existing_names = (
              list(existing.common_names)
              if existing and existing.common_names
              else []
          )
          common_names = [localized_name] if localized_name else existing_names
          SpeciesTranslation.objects.update_or_create(
              species=species,
              language=lang,
              defaults={
                  'descriptions': descriptions,
                  'common_names': common_names,
              },
          )
          if hasattr(species, '_prefetched_objects_cache'):
            species._prefetched_objects_cache.pop('translations', None)

    serializer = self.get_serializer(species)
    return Response(serializer.data)


class SpeciesObservationsList(generics.ListAPIView):
  serializer_class = ObservationSerializer

  def get_queryset(self):
    user = self.request.user
    species_id = self.kwargs['pk']
    return (
        Observation.objects.filter(user=user, species=species_id)
        .select_related('species', 'regional_rarity')
        .prefetch_related('extra_photos', 'species__translations')
        .order_by('-datetime')
    )


class SpeciesSearch(APIView):
  """Authenticated lightweight species search by common or scientific name."""

  permission_classes = [permissions.IsAuthenticated]
  MAX_RESULTS = 20

  def get(self, request, *args, **kwargs):
    lang = get_request_language(request)
    query = (request.query_params.get('q') or '').strip()
    species_type = (request.query_params.get('type') or '').strip().lower()

    if species_type and species_type not in VALID_SPECIES_TYPES:
      return Response(
          {'error': 'Invalid species type.'},
          status=status.HTTP_400_BAD_REQUEST,
      )

    if not query:
      return Response([], status=status.HTTP_200_OK)

    base_qs = Species.objects.all()
    if species_type:
      base_qs = base_qs.filter(type=species_type)

    # Pull prefix matches first plus a bounded substring pool ordered by popularity.
    prefix_candidates = list(
        base_qs.filter(scientificNameWithoutAuthor__istartswith=query)
        .prefetch_related('translations')
        .order_by(F('number_of_occurrences').desc(nulls_last=True), 'id')[:60]
    )
    substring_candidates = list(
        base_qs.filter(
            Q(scientificNameWithoutAuthor__icontains=query)
            | Q(commonNames__icontains=query)
            | Q(translations__common_names__icontains=query)
        )
        .distinct()
        .prefetch_related('translations')
        .order_by(F('number_of_occurrences').desc(nulls_last=True), 'id')[:200]
    )

    seen_ids = set()
    query_lower = query.lower()
    matched = []
    for species in prefix_candidates + substring_candidates:
      if species.id in seen_ids:
        continue
      seen_ids.add(species.id)
      sci_lower = (species.scientificNameWithoutAuthor or '').lower()

      # Gather all English + cached translated common names for matching
      all_common_names = [
          cn.strip()
          for cn in (species.commonNames or [])
          if isinstance(cn, str) and cn.strip()
      ]
      prefetched = getattr(species, '_prefetched_objects_cache', None)
      translations = (
          prefetched.get('translations', [])
          if prefetched and 'translations' in prefetched
          else list(species.translations.all())
      )
      for tr in translations:
        for cn in tr.common_names or []:
          if isinstance(cn, str) and cn.strip():
            all_common_names.append(cn.strip())

      common_lowers = [cn.lower() for cn in all_common_names]
      sci_match = query_lower in sci_lower
      common_match = any(query_lower in cn for cn in common_lowers)
      if not (sci_match or common_match):
        continue

      localized_names = species.get_common_names(lang)
      exact_match = (sci_lower == query_lower) or any(
          cn == query_lower for cn in common_lowers
      )
      common_prefix = any(cn.startswith(query_lower) for cn in common_lowers)
      sci_prefix = sci_lower.startswith(query_lower)
      has_common = bool(all_common_names)
      sort_key = (
          0 if exact_match else 1,
          0 if common_prefix else 1,
          0 if sci_prefix else 1,
          0 if has_common else 1,
          0 if common_match else 1,
          -(species.number_of_occurrences or 0),
          (localized_names[0] if localized_names else species.scientificNameWithoutAuthor).lower(),
      )
      matched.append((sort_key, species))

    matched.sort(key=lambda item: item[0])
    top_species = [species for _, species in matched[: self.MAX_RESULTS]]

    user_illustrations_by_species_id = {
        ui.species_id: ui
        for ui in UserSpeciesIllustration.objects.filter(
            user=request.user,
            species_id__in=[s.id for s in top_species],
        )
    }
    serializer = SpeciesSearchSerializer(
        top_species,
        many=True,
        context={
            'request': request,
            'user_illustrations_by_species_id': user_illustrations_by_species_id,
        },
    )
    return Response(serializer.data, status=status.HTTP_200_OK)


class ObservationListCreate(generics.ListCreateAPIView):
  serializer_class = ObservationSerializer
  throttle_scope = 'ai_generation'

  def get_throttles(self):
    if self.request.method == 'POST':
      return [ScopedRateThrottle()]
    return super().get_throttles()

  def get_queryset(self):
    user = self.request.user
    return (
        Observation.objects.filter(user=user, species__isnull=False)
        .select_related('species', 'regional_rarity')
        .prefetch_related('extra_photos', 'species__translations')
    )

  def create(self, request, *args, **kwargs):
    serializer = ObservationSerializer(
        data=request.data, context={'request': request}
    )
    try:
      serializer.is_valid(raise_exception=True)
      parsed_extra_photos = _parse_extra_photos(request)
    except serializers.ValidationError as e:
      logger.error(e)
      raise e

    # Save the serializer first so we can access the image
    observation = serializer.save(user=self.request.user)
    created_extra_photos = []

    # Save optional extra photos and run identification service
    try:
      for sanitized_file, extra_organ in parsed_extra_photos:
        created_extra_photos.append(
            ObservationPhoto.objects.create(
                observation=observation,
                image=sanitized_file,
                organ=extra_organ,
            )
        )
      observation.identification_response = _run_identification_for_observation(
          observation, request=request
      )
      observation.save(update_fields=['identification_response'])
    except Exception:
      logger.exception('Identification failed for observation %s', observation.pk)
      for extra_photo in created_extra_photos:
        if extra_photo.image:
          extra_photo.image.delete(save=False)
      if observation.image:
        observation.image.delete(save=False)
      observation.delete()
      return Response(
          {'error': 'Species identification failed. Please try again.'},
          status=status.HTTP_502_BAD_GATEWAY,
      )

    observation = (
        Observation.objects.select_related('species', 'regional_rarity')
        .prefetch_related('extra_photos', 'species__translations')
        .get(pk=observation.pk)
    )
    serializer = ObservationSerializer(
        instance=observation, context={'request': request}
    )
    return Response(serializer.data, status=status.HTTP_201_CREATED)


class ObservationUpdate(generics.RetrieveUpdateAPIView):
  serializer_class = ObservationSerializer
  queryset = Observation.objects.all()
  permission_classes = [permissions.IsAuthenticated, IsOwner]
  throttle_scope = 'ai_generation'

  def get_throttles(self):
    if self.request.method in ('PUT', 'PATCH'):
      return [ScopedRateThrottle()]
    return super().get_throttles()

  def update(self, request, *args, **kwargs):
    if 'species' not in request.data:
      return super().update(request, *args, **kwargs)
    obj = self.get_object()
    try:
      idx = int(request.data['species'])
    except (TypeError, ValueError):
      return Response(
          {'error': 'Invalid species candidate index.'},
          status=status.HTTP_400_BAD_REQUEST,
      )

    with transaction.atomic():
      instance = (
          Observation.objects.select_for_update()
          .select_related('species', 'regional_rarity')
          .get(pk=obj.pk)
      )
      results = (instance.identification_response or {}).get('results', [])
      if idx < 0 or idx >= len(results):
        return Response(
            {'error': 'Species candidate index out of range.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
      try:
        species_id = results[idx]['species']['id']
        selected_species = Species.objects.get(pk=species_id)
      except (KeyError, TypeError, Species.DoesNotExist):
        return Response(
            {'error': 'Selected species does not exist.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

      if instance.xp and instance.species_id is not None:
        if instance.species_id != selected_species.id:
          return Response(
              {
                  'error': (
                      'Cannot change species after observation has already been '
                      'confirmed and awarded XP.'
                  )
              },
              status=status.HTTP_400_BAD_REQUEST,
          )
        data = ObservationSerializer(instance, context={'request': request}).data
        return Response(data)

      instance.species = selected_species
      instance.save()

      lang = get_request_language(request)
      if instance.species:
        if lang == 'en':
          rate_observation_rarity(instance)
        else:
          rate_observation_rarity(instance, language=lang)

      achievements = {}
      created_notifications = []
      if not instance.xp and instance.species:
        achievements, created_notifications = self._compute_achievements(
            instance
        )

    data = ObservationSerializer(instance, context={'request': request}).data
    if achievements:
      data['achievements'] = achievements
    if created_notifications:
      data['notifications'] = created_notifications
    return Response(data)

  def _compute_achievements(self, instance):
    """Capture state before/after XP gain and compute achievement deltas."""
    from notifications.models import Notification
    from notifications.serializers import NotificationSerializer
    from notifications.services import (
        check_observation_milestones,
        notify_badge_unlocked,
        notify_new_species,
    )
    from poster.posters import POSTERS, get_poster_name
    from poster.views import calculate_level
    from user_profile.models import Profile

    user = instance.user
    lang = get_request_language(self.request)
    notif_lang = get_user_language(user, default=lang)

    # --- Snapshot BEFORE ---
    profile, _ = Profile.objects.select_for_update().get_or_create(user=user)
    old_level = profile.level
    last_notif = (
        Notification.objects.filter(user=user).order_by('-id').first()
    )
    last_notif_id = last_notif.id if last_notif else 0
    is_new_species = (
        Observation.objects.filter(user=user, species=instance.species).count()
        <= 1
    )

    # --- Trigger XP gain (also triggers level_up notification via signal) ---
    xp_gained.send(sender=instance.__class__, instance=instance)

    # --- Refresh and snapshot AFTER ---
    profile.refresh_from_db()
    instance.refresh_from_db()

    achievements = {}

    # New species?
    if is_new_species:
      species = instance.species
      # Build illustration URL for the reveal animation
      illustration_url = None
      request = self.request
      user_illustration = UserSpeciesIllustration.objects.filter(
          user=user, species=species
      ).first()
      if user_illustration and user_illustration.illustration:
        illustration_url = request.build_absolute_uri(
            user_illustration.illustration.url
        )
      elif species.illustration_transparent:
        illustration_url = request.build_absolute_uri(
            species.illustration_transparent.url
        )
      elif species.illustration:
        illustration_url = request.build_absolute_uri(species.illustration.url)
      obs_rarity = instance.effective_rarity
      is_vagrant = bool(
          instance.regional_rarity_id
          and instance.regional_rarity
          and instance.regional_rarity.is_vagrant
      )
      achievements['new_species'] = True
      achievements['species_name'] = species.get_display_name(lang)
      achievements['species_illustration_url'] = illustration_url
      achievements['species_rarity'] = obs_rarity
      achievements['species_is_vagrant'] = is_vagrant
      rarity_reason = instance.get_rarity_reason(lang)
      if rarity_reason:
        achievements['species_rarity_reason'] = rarity_reason
      notify_new_species(
          user,
          species,
          illustration_url=illustration_url,
          rarity=obs_rarity,
      )

    # Level up?
    if profile.level > old_level:
      achievements['level_up'] = {
          'old_level': old_level,
          'new_level': profile.level,
      }

    # Poster / Field Guide badge updates?
    poster_updates = []
    species_type = instance.species.type
    observed_sci_names = set(
        Species.objects.filter(
            observation__user=user,
            type=species_type,
        ).values_list('scientificNameWithoutAuthor', flat=True)
    )
    for poster_id, poster in POSTERS.items():
      if poster.get('type', 'bird') != species_type:
        continue
      # Check if observed species is in this poster
      core_species = poster['species']
      core_set = set(core_species)
      extended_only = set(poster.get('species_extended', [])) - core_set
      all_poster_species = core_set | extended_only
      if instance.species.scientificNameWithoutAuthor not in all_poster_species:
        continue
      # Compute old and new levels
      core_seen_new = len(observed_sci_names & core_set)
      extended_seen_new = len(observed_sci_names & extended_only)
      seen_count_new = core_seen_new + extended_seen_new
      # Old count is one less if this was a new observation of this species
      seen_count_old = seen_count_new - (1 if is_new_species else 0)
      total_core = len(core_species)
      total_count = total_core + extended_seen_new
      old_poster_level = calculate_level(seen_count_old, total_core)
      new_poster_level = calculate_level(seen_count_new, total_core)
      if new_poster_level != old_poster_level:
        localized_poster_name = get_poster_name(poster, lang)
        notif_poster_name = get_poster_name(poster, notif_lang)
        poster_updates.append({
            'poster_name': localized_poster_name,
            'poster_id': poster_id,
            'old_level': old_poster_level,
            'new_level': new_poster_level,
            'seen_count': seen_count_new,
            'total_count': total_count,
        })
        if new_poster_level:
          notify_badge_unlocked(
              user=user,
              poster_id=poster_id,
              poster_name=notif_poster_name,
              old_level=old_poster_level,
              new_level=new_poster_level,
              seen_count=seen_count_new,
              total_count=total_count,
          )
    if poster_updates:
      achievements['poster_updates'] = poster_updates

    # Observation milestones?
    milestone_notifs = check_observation_milestones(user)
    if milestone_notifs:
      achievements['milestones'] = [
          {
              'title': m.title,
              'message': m.message,
              'milestone_key': m.data.get('milestone_key'),
          }
          for m in milestone_notifs
      ]

    created_notifications = NotificationSerializer(
        Notification.objects.filter(
            user=user, id__gt=last_notif_id
        ).order_by('id'),
        many=True,
    ).data

    return achievements, created_notifications


class ObservationCorrect(generics.GenericAPIView):
  """Allow the owner of an observation to re-identify or reassign its species in place."""

  serializer_class = ObservationSerializer
  permission_classes = [permissions.IsAuthenticated, IsOwner]
  throttle_scope = 'ai_generation'

  def get_queryset(self):
    return (
        Observation.objects.filter(user=self.request.user)
        .select_related('species', 'regional_rarity')
        .prefetch_related('extra_photos')
    )

  def _is_reidentify_request(self):
    raw = self.request.data.get('reidentify', False)
    if isinstance(raw, bool):
      return raw
    if isinstance(raw, str):
      return raw.strip().lower() in ('true', '1', 'yes')
    return bool(raw)

  def get_throttles(self):
    if self.request.method == 'POST' and self._is_reidentify_request():
      return [ScopedRateThrottle()]
    return []

  def post(self, request, *args, **kwargs):
    observation = self.get_object()

    if self._is_reidentify_request():
      return self._handle_reidentify(request, observation)
    return self._handle_assign_species(request, observation)

  def _handle_reidentify(self, request, observation):
    raw_type = request.data.get('type')
    if raw_type not in (None, ''):
      target_type = str(raw_type).strip().lower()
      if target_type not in VALID_SPECIES_TYPES:
        return Response(
            {'error': 'Invalid species type.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    else:
      target_type = observation.type

    raw_organ = request.data.get('organ')
    if raw_organ not in (None, ''):
      try:
        target_organ = _normalize_organ(raw_organ, field_name='organ')
      except serializers.ValidationError:
        return Response(
            {'error': 'Invalid organ.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    else:
      target_organ = observation.organ

    if not observation.image:
      return Response(
          {'error': 'Observation has no image to identify.'},
          status=status.HTTP_400_BAD_REQUEST,
      )

    try:
      id_response = _run_identification_for_observation(
          observation,
          request=request,
          species_type=target_type,
          organ=target_organ,
      )
    except Exception:
      logger.exception(
          'Re-identification failed for observation %s', observation.pk
      )
      return Response(
          {'error': 'Species identification failed. Please try again.'},
          status=status.HTTP_502_BAD_GATEWAY,
      )

    observation.type = target_type
    observation.organ = target_organ
    observation.identification_response = id_response
    observation.save(update_fields=['type', 'organ', 'identification_response'])

    serializer = ObservationSerializer(
        instance=observation, context={'request': request}
    )
    return Response(serializer.data, status=status.HTTP_200_OK)

  def _handle_assign_species(self, request, observation):
    raw_candidate_index = request.data.get('candidate_index')
    raw_species_id = request.data.get('species_id')
    has_candidate = raw_candidate_index is not None
    has_species_id = raw_species_id is not None

    if has_candidate == has_species_id:
      return Response(
          {'error': 'Provide either candidate_index or species_id.'},
          status=status.HTTP_400_BAD_REQUEST,
      )

    with transaction.atomic():
      instance = (
          Observation.objects.select_for_update()
          .select_related('species', 'regional_rarity')
          .get(pk=observation.pk, user=request.user)
      )

      if has_candidate:
        if isinstance(raw_candidate_index, bool):
          return Response(
              {'error': 'Invalid species candidate index.'},
              status=status.HTTP_400_BAD_REQUEST,
          )
        try:
          idx = int(raw_candidate_index)
        except (TypeError, ValueError):
          return Response(
              {'error': 'Invalid species candidate index.'},
              status=status.HTTP_400_BAD_REQUEST,
          )
        results = (instance.identification_response or {}).get('results', [])
        if idx < 0 or idx >= len(results):
          return Response(
              {'error': 'Species candidate index out of range.'},
              status=status.HTTP_400_BAD_REQUEST,
          )
        try:
          species_id = results[idx]['species']['id']
          target_species = Species.objects.get(pk=species_id)
        except (KeyError, TypeError, Species.DoesNotExist):
          return Response(
              {'error': 'Selected species does not exist.'},
              status=status.HTTP_400_BAD_REQUEST,
          )
      else:
        if isinstance(raw_species_id, bool):
          return Response(
              {'error': 'Invalid species_id.'},
              status=status.HTTP_400_BAD_REQUEST,
          )
        try:
          species_id = int(raw_species_id)
        except (TypeError, ValueError):
          return Response(
              {'error': 'Invalid species_id.'},
              status=status.HTTP_400_BAD_REQUEST,
          )
        try:
          target_species = Species.objects.get(pk=species_id)
        except Species.DoesNotExist:
          return Response(
              {'error': 'Selected species does not exist.'},
              status=status.HTTP_400_BAD_REQUEST,
          )

      old_species = instance.species
      instance.species = target_species
      instance.type = target_species.type
      instance.save(update_fields=['species', 'type'])

      lang = get_request_language(request)
      if lang == 'en':
        rate_observation_rarity(instance)
      else:
        rate_observation_rarity(instance, language=lang)

      if old_species is not None and old_species.id != target_species.id:
        has_other_obs_of_old_species = Observation.objects.filter(
            user=request.user, species=old_species
        ).exists()
        if not has_other_obs_of_old_species:
          illustrations_to_remove = list(
              UserSpeciesIllustration.objects.filter(
                  user=request.user, species=old_species
              )
          )
        else:
          illustrations_to_remove = list(
              UserSpeciesIllustration.objects.filter(
                  user=request.user,
                  species=old_species,
                  source_observation=instance,
              )
          )
        for user_illustration in illustrations_to_remove:
          illustration_field = user_illustration.illustration
          user_illustration.delete()
          if illustration_field:
            illustration_field.delete(save=False)

    refreshed = (
        Observation.objects.select_related('species', 'regional_rarity')
        .prefetch_related('extra_photos', 'species__translations')
        .get(pk=observation.pk)
    )
    serializer = ObservationSerializer(
        instance=refreshed, context={'request': request}
    )
    return Response(serializer.data, status=status.HTTP_200_OK)


class ObservationDelete(generics.DestroyAPIView):
  """Allows the owner of an observation to delete it."""

  queryset = Observation.objects.all()
  serializer_class = ObservationSerializer
  permission_classes = [permissions.IsAuthenticated, IsOwner]

  def perform_destroy(self, instance):
    user = instance.user
    species = instance.species
    image_field = instance.image
    extra_image_fields = [
        photo.image for photo in instance.extra_photos.all() if photo.image
    ]
    super().perform_destroy(instance)
    if image_field:
      image_field.delete(save=False)
    for extra_image_field in extra_image_fields:
      extra_image_field.delete(save=False)
    if species is not None and not Observation.objects.filter(
        user=user, species=species
    ).exists():
      for user_illustration in UserSpeciesIllustration.objects.filter(
          user=user, species=species
      ):
        if user_illustration.illustration:
          user_illustration.illustration.delete(save=False)
        user_illustration.delete()


class GenerateIllustrationView(generics.GenericAPIView):
  queryset = Species.objects.all()
  serializer_class = SpeciesSerializer
  permission_classes = [permissions.IsAuthenticated]
  throttle_classes = [ScopedRateThrottle]
  throttle_scope = 'ai_generation'

  def post(self, request, *args, **kwargs):
    species = self.get_object()
    success = generate_illustration(
        generate_image=generate_image, species=species
    )
    if success:
      serializer = self.get_serializer(species)
      return Response(serializer.data, status=status.HTTP_200_OK)
    else:
      return Response(
          {'error': 'Failed to generate illustration'},
          status=status.HTTP_500_INTERNAL_SERVER_ERROR,
      )


class GenerateUserIllustrationView(generics.GenericAPIView):
  queryset = Species.objects.all()
  serializer_class = SpeciesSerializer
  permission_classes = [permissions.IsAuthenticated]
  throttle_classes = [ScopedRateThrottle]
  throttle_scope = 'ai_generation'

  def post(self, request, *args, **kwargs):
    species = self.get_object()
    observation = None
    observation_id = request.data.get('observation_id')
    raw_force = request.data.get('force', False)
    force = (
        raw_force.lower() in ('true', '1', 'yes')
        if isinstance(raw_force, str)
        else bool(raw_force)
    )

    if observation_id is not None:
      try:
        observation_id_int = int(observation_id)
      except (TypeError, ValueError):
        return Response(
            {'error': 'Invalid observation_id.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
      observation = Observation.objects.filter(
          pk=observation_id_int, user=request.user, species=species
      ).first()
      if observation is None:
        return Response(
            {'error': 'Observation not found for this species.'},
            status=status.HTTP_404_NOT_FOUND,
        )
      if not observation.image:
        return Response(
            {'error': 'Observation has no image to sketch from.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    else:
      has_observation = (
          Observation.objects.filter(user=request.user, species=species)
          .exclude(image='')
          .exists()
      )
      if not has_observation:
        return Response(
            {'error': 'No observation photo found for this species.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user_illustration = generate_user_illustration(
        generate_image=generate_image,
        user=request.user,
        species=species,
        observation=observation,
        force=force,
    )
    if user_illustration:
      serializer = self.get_serializer(species)
      return Response(serializer.data, status=status.HTTP_200_OK)
    return Response(
        {'error': 'Failed to generate personal illustration'},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


class GenerateAudioDescriptionView(generics.GenericAPIView):
  queryset = Species.objects.all()
  serializer_class = SpeciesSerializer
  permission_classes = [
      permissions.IsAuthenticated
  ]  # Or IsAuthenticated, based on actual requirements
  throttle_classes = [ScopedRateThrottle]
  throttle_scope = 'ai_generation'

  def post(self, request, *args, **kwargs):
    lang = get_request_language(request)
    species = self.get_object()

    if lang == 'en':
      success = generate_audio_description(species=species)
    else:
      success = generate_audio_description(species=species, language=lang)

    if success:
      if hasattr(species, '_prefetched_objects_cache'):
        species._prefetched_objects_cache.pop('translations', None)
      serializer = self.get_serializer(species)
      return Response(serializer.data, status=status.HTTP_200_OK)
    else:
      # Logger is already defined at module level
      logger.error(
          f'Failed to generate audio description for species ID {species.pk} in'
          ' view.'
      )
      return Response(
          {
              'error': (
                  f'Failed to generate audio description for {species.get_display_name(lang)}.'
              )
          },
          status=status.HTTP_500_INTERNAL_SERVER_ERROR,
      )
