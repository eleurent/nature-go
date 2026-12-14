"""Views for the poster feature."""

import logging
from nature_go.i18n import get_request_language
from observation.models import (
    Observation,
    RARITY_RANK,
    Species,
    UserSpeciesIllustration,
    normalize_rarity,
)
from poster.posters import (
    POSTERS,
    get_poster,
    get_poster_description,
    get_poster_name,
)
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger(__name__)

POSTER_TYPE_TO_SPECIES_TYPE = {
    "bird": Species.BIRD_TYPE,
    "plant": Species.PLANT_TYPE,
    "insect": Species.INSECT_TYPE,
}


def calculate_level(seen_count, total_count):
  """Calculate poster level based on progress percentage."""
  if total_count == 0:
    return None
  percentage = (seen_count / total_count) * 100
  if percentage >= 80:
    return "Gold"
  elif percentage >= 50:
    return "Silver"
  elif percentage >= 20:
    return "Bronze"
  return None


class PosterListView(APIView):
  """List all available posters with user progress."""

  permission_classes = [permissions.IsAuthenticated]

  def get(self, request):
    posters = []
    user = request.user
    lang = get_request_language(request)

    # Get all scientific names of species the user has observed grouped by type (once)
    observed_by_type = {}
    for s_type, sci_name in Species.objects.filter(
        observation__user=user,
    ).values_list("type", "scientificNameWithoutAuthor").distinct():
      observed_by_type.setdefault(s_type, set()).add(sci_name)

    for poster_id, poster in POSTERS.items():
      poster_type = poster.get("type", "bird")
      species_model_type = POSTER_TYPE_TO_SPECIES_TYPE.get(
          poster_type, Species.BIRD_TYPE
      )
      user_observed_sci_names = observed_by_type.get(species_model_type, set())

      core_species = poster["species"]
      extended_species = poster.get("species_extended", [])
      core_set = set(core_species)
      extended_only = set(extended_species) - core_set

      # Count seen from core + observed bonus extended species, matching PosterDataView
      core_seen = len(user_observed_sci_names & core_set)
      extended_seen = len(user_observed_sci_names & extended_only)
      seen_count = core_seen + extended_seen

      total_count = len(core_species) + extended_seen
      level = calculate_level(seen_count, len(core_species))

      posters.append({
          "id": poster_id,
          "name": get_poster_name(poster, lang),
          "description": get_poster_description(poster, lang),
          "icon": poster.get("icon", "🐦"),
          "type": poster_type,
          "seen_count": seen_count,
          "total_count": total_count,
          "level": level,
      })

    return Response(posters)


class PosterDataView(APIView):
  """Get poster data for a specific poster.

  Returns all species for the poster with size data and seen status.
  """

  permission_classes = [permissions.IsAuthenticated]

  def get(self, request, poster_id):
    poster = get_poster(poster_id)
    if not poster:
      return Response(
          {"error": f"Poster '{poster_id}' not found"},
          status=status.HTTP_404_NOT_FOUND,
      )

    lang = get_request_language(request)
    core_species = poster["species"]
    poster_type = poster.get("type", "bird")

    # Map poster type to Species model type
    species_model_type = POSTER_TYPE_TO_SPECIES_TYPE.get(
        poster_type, Species.BIRD_TYPE
    )

    # Get all user observations for this species type (including per-observation rarity)
    user_obs_rows = list(
        Observation.objects.filter(
            user=request.user, species__type=species_model_type
        ).values_list("species_id", "rarity")
    )
    user_observed_species = {species_id for species_id, _ in user_obs_rows}
    best_rarity_by_species_id = {}
    for species_id, obs_rarity in user_obs_rows:
      if not obs_rarity:
        continue
      normalized = normalize_rarity(obs_rarity)
      current = best_rarity_by_species_id.get(species_id)
      if current is None or RARITY_RANK.get(normalized, 0) > RARITY_RANK.get(
          current, 0
      ):
        best_rarity_by_species_id[species_id] = normalized

    # Also get scientific names of observed species for extended matching
    user_observed_sci_names = set(
        Species.objects.filter(id__in=user_observed_species).values_list(
            "scientificNameWithoutAuthor", flat=True
        )
    )

    # Bulk-fetch all core and observed extended species in a single query
    core_set = set(core_species)
    extended_species_list = poster.get("species_extended", [])
    observed_extended = (user_observed_sci_names & set(extended_species_list)) - core_set
    all_needed_names = core_set | observed_extended
    species_by_name = {
        s.scientificNameWithoutAuthor: s
        for s in Species.objects.filter(
            scientificNameWithoutAuthor__in=all_needed_names,
            type=species_model_type,
        ).prefetch_related("translations")
    }

    # Bulk-fetch the user's personal illustrations for species in this poster
    user_illustrations_by_species_id = {
        ui.species_id: ui
        for ui in UserSpeciesIllustration.objects.filter(
            user=request.user,
            species_id__in=[s.id for s in species_by_name.values()],
        ).exclude(illustration="")
    }

    # Only display core species in the poster
    poster_species = []
    for species_name in core_species:
      species = species_by_name.get(species_name)

      if species:
        is_seen = species.id in user_observed_species
        user_illustration = (
            user_illustrations_by_species_id.get(species.id)
            if is_seen
            else None
        )

        illustration_url = None
        if user_illustration and user_illustration.illustration:
          illustration_url = request.build_absolute_uri(
              user_illustration.illustration.url
          )
        elif species.illustration_transparent:
          illustration_url = request.build_absolute_uri(
              species.illustration_transparent.url
          )
        elif species.illustration:
          illustration_url = request.build_absolute_uri(
              species.illustration.url
          )

        poster_species.append({
            "id": species.id,
            "name": species.get_display_name(lang),
            "scientific_name": species.scientificNameWithoutAuthor,
            "body_length_cm": species.body_length_cm,
            "illustration_url": illustration_url,
            "has_illustration": bool(
                (user_illustration and user_illustration.illustration)
                or species.illustration_transparent
                or species.illustration
            ),
            "has_user_illustration": bool(
                user_illustration and user_illustration.illustration
            ),
            "is_seen": is_seen,
            "is_bonus": False,
            "rarity": (
                best_rarity_by_species_id.get(species.id) or species.rarity
                if is_seen
                else species.rarity
            ),
        })
      else:
        poster_species.append({
            "id": None,
            "name": species_name,
            "scientific_name": species_name,
            "body_length_cm": None,
            "illustration_url": None,
            "has_illustration": False,
            "has_user_illustration": False,
            "is_seen": False,
            "is_bonus": False,
            "rarity": None,
        })

    # Add observed extended species as bonus entries
    for species_name in observed_extended:
      species = species_by_name.get(species_name)

      if species:
        user_illustration = user_illustrations_by_species_id.get(species.id)
        illustration_url = None
        if user_illustration and user_illustration.illustration:
          illustration_url = request.build_absolute_uri(
              user_illustration.illustration.url
          )
        elif species.illustration_transparent:
          illustration_url = request.build_absolute_uri(
              species.illustration_transparent.url
          )
        elif species.illustration:
          illustration_url = request.build_absolute_uri(
              species.illustration.url
          )

        poster_species.append({
            "id": species.id,
            "name": species.get_display_name(lang),
            "scientific_name": species.scientificNameWithoutAuthor,
            "body_length_cm": species.body_length_cm,
            "illustration_url": illustration_url,
            "has_illustration": bool(
                (user_illustration and user_illustration.illustration)
                or species.illustration_transparent
                or species.illustration
            ),
            "has_user_illustration": bool(
                user_illustration and user_illustration.illustration
            ),
            "is_seen": True,
            "is_bonus": True,
            "rarity": best_rarity_by_species_id.get(species.id) or species.rarity,
        })

    poster_species.sort(key=lambda x: x["body_length_cm"] or 0, reverse=True)

    # Count observed bonus species
    observed_bonus_count = len(observed_extended)
    # Core seen + bonus seen
    seen_count = (
        len(user_observed_sci_names & set(core_species)) + observed_bonus_count
    )
    # Core total + observed bonus (total expands as you find bonus species)
    total_count = len(core_species) + observed_bonus_count

    return Response({
        "poster_id": poster_id,
        "poster_name": get_poster_name(poster, lang),
        "poster_description": get_poster_description(poster, lang),
        "level": calculate_level(seen_count, len(core_species)),
        "seen_count": seen_count,
        "total_count": total_count,
        "species": poster_species,
    })
