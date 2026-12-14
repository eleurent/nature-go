import ast
import logging
from django.db import transaction
from django.db.models import Count, Min, Prefetch, Q
from generation.audio_description_generation import generate_audio_description
from generation.description_generation import generate_descriptions
from generation.gemini import generate_image, generate_text
from generation.illustration_generation import (
    generate_illustration,
    generate_user_illustration,
)
from generation.rarity_generation import rate_observation_rarity
from identification import gemini, plantnet
from observation.models import Observation, Species, UserSpeciesIllustration
from observation.permissions import IsAdminOrReadOnly, IsOwner
from observation.serializers import ObservationSerializer, SpeciesListSerializer, SpeciesSerializer, serialize_identification_response
from rest_framework import filters, generics, pagination, permissions, status
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from user_profile.signals import xp_gained

logger = logging.getLogger(__name__)


def _prefetch_user_illustrations(queryset, user):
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
    del request, args, kwargs
    species = self.get_object()

    if not species.descriptions:
      species.descriptions, _ = generate_descriptions(
          generate_text=generate_text,
          species=species,
          material=None,
      )
      if species.descriptions:
        species.save(update_fields=['descriptions'])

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
        .order_by('-datetime')
    )


class ObservationListCreate(generics.ListCreateAPIView):
  serializer_class = ObservationSerializer
  throttle_scope = 'ai_generation'

  def get_throttles(self):
    if self.request.method == 'POST':
      return [ScopedRateThrottle()]
    return super().get_throttles()

  def get_queryset(self):
    user = self.request.user
    return Observation.objects.filter(
        user=user, species__isnull=False
    ).select_related('species', 'regional_rarity')

  def create(self, request, *args, **kwargs):
    serializer = ObservationSerializer(
        data=request.data, context={'request': request}
    )
    try:
      serializer.is_valid(raise_exception=True)
    except serializers.ValidationError as e:
      logger.error(e)
      raise e
    # Save the serializer first so we can access the image
    observation = serializer.save(user=self.request.user)

    # Run identification service
    try:
      if observation.type == Species.PLANT_TYPE:
        response = plantnet.plantnet_identify(
            image_path=observation.image.path, organ=observation.organ
        )
        observation.identification_response = serialize_identification_response(
            response, request=request
        )
        observation.save()
      elif observation.type == Species.BIRD_TYPE:
        response = gemini.gemini_identify_few_shot(
            image_path=observation.image.path,
            location=observation.location,
            observed_at=observation.datetime,
        )
        observation.identification_response = serialize_identification_response(
            response, request=request
        )
        observation.save()
      elif observation.type == Species.INSECT_TYPE:
        response = gemini.gemini_identify_insect(
            image_path=observation.image.path,
            location=observation.location,
            observed_at=observation.datetime,
        )
        observation.identification_response = serialize_identification_response(
            response, request=request
        )
        observation.save()
    except Exception as e:
      logger.exception('Identification failed for observation %s', observation.pk)
      if observation.image:
        observation.image.delete(save=False)
      observation.delete()
      return Response(
          {'error': 'Species identification failed. Please try again.'},
          status=status.HTTP_502_BAD_GATEWAY,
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

      if instance.species:
        rate_observation_rarity(instance)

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
    from poster.posters import POSTERS
    from poster.views import calculate_level
    from user_profile.models import Profile

    user = instance.user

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
      achievements['species_name'] = str(species)
      achievements['species_illustration_url'] = illustration_url
      achievements['species_rarity'] = obs_rarity
      achievements['species_is_vagrant'] = is_vagrant
      if instance.rarity_reason:
        achievements['species_rarity_reason'] = instance.rarity_reason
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
        poster_updates.append({
            'poster_name': poster['name'],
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
              poster_name=poster['name'],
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


class ObservationDelete(generics.DestroyAPIView):
  """Allows the owner of an observation to delete it."""

  queryset = Observation.objects.all()
  serializer_class = ObservationSerializer
  permission_classes = [permissions.IsAuthenticated, IsOwner]

  def perform_destroy(self, instance):
    user = instance.user
    species = instance.species
    image_field = instance.image
    super().perform_destroy(instance)
    if image_field:
      image_field.delete(save=False)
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
    species = self.get_object()

    success = generate_audio_description(species=species)

    if success:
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
                  f'Failed to generate audio description for {str(species)}.'
              )
          },
          status=status.HTTP_500_INTERNAL_SERVER_ERROR,
      )
