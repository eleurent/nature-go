import json
import logging
import typing as tp
import PIL.Image
from google import genai
from django.db.models import Q
from pydantic import BaseModel

from identification import gbif
from observation.models import (
    IdentificationCandidate as ModelIdentificationCandidate,
    IdentificationResponse,
    Species,
)

logger = logging.getLogger(__name__)

client = None


class IdentificationCandidate(BaseModel):
    commonName: str
    scientificName: str
    confidence: float


class InsectIdentificationCandidate(BaseModel):
    commonName: str
    scientificName: str
    genus: str
    family: str
    rarityScore: float
    bodyLengthCm: float
    confidence: float


PROMPT_PREFIX = """Identify the species in the picture, along with a confidence score in (0, 1), taking metadata into account.

Be comprehensive. Return an empty list if there are no species.

"""

INSECT_PROMPT_PREFIX = """Identify the insect, arachnid, or terrestrial arthropod species in the picture (including butterflies, moths, beetles, bees, wasps, ants, flies, dragonflies, damselflies, grasshoppers, crickets, mantises, true bugs, spiders, harvestmen, millipedes, centipedes, and woodlice), taking location metadata into account.

Return up to 5 likely species-level candidates ordered by confidence score in (0, 1). Return an empty list if there is no insect, arachnid, or terrestrial arthropod in the image.

For each candidate, provide:
- commonName: the widely recognized English common name (e.g. "Seven-spot ladybird", "European garden spider").
- scientificName: the canonical binomial Latin species name without authorship (e.g. "Coccinella septempunctata", "Araneus diadematus").
- genus: the taxonomic genus (e.g. "Coccinella").
- family: the taxonomic family (e.g. "Coccinellidae").
- rarityScore: a float from 1.0 to 5.0 estimating how rare this species is to encounter in the wild:
  1.0-2.8 = Very Common (abundant backyard/garden species),
  2.9-3.4 = Common (regularly seen in suitable habitat),
  3.5-3.8 = Uncommon (localized or seasonal),
  3.9-4.6 = Rare (scarce or specialist habitat),
  4.7-5.0 = Legendary (very rare, endangered, or extraordinary find).
- bodyLengthCm: approximate typical adult body length in centimeters (or wingspan in cm for butterflies and moths), e.g. 0.7 for a ladybird, 5.5 for a peacock butterfly.
- confidence: confidence score in (0, 1).

"""


def _normalize_binomial(name: str) -> str:
    """Normalize a scientific binomial name to 'Genus species' capitalization."""
    parts = (name or '').strip().split()
    if len(parts) < 2:
        return ''
    genus = parts[0].capitalize()
    epithet = parts[1].lower()
    return f'{genus} {epithet}'


def _find_existing_insect(scientific_name: str) -> tp.Optional[Species]:
    """Find an existing Species by exact scientific name or stored protonym."""
    direct = Species.objects.filter(
        scientificNameWithoutAuthor__iexact=scientific_name
    ).first()
    if direct is not None:
        return direct

    # Check stored protonyms / synonyms for insects (SQLite & PostgreSQL safe).
    candidates = Species.objects.filter(
        type=Species.INSECT_TYPE,
        protonyms__icontains=scientific_name,
    )
    target_lower = scientific_name.lower()
    for species in candidates:
        if any(
            isinstance(p, str) and p.lower() == target_lower
            for p in (species.protonyms or [])
        ):
            return species
    return None


def get_or_create_insect_species(
    candidate_data: dict,
    use_gbif: bool = True,
) -> tp.Optional[Species]:
    """Look up an insect/arthropod species or create it on-the-fly.

    Resolves existing DB records first (by canonical name or protonym). If the
    species is not yet in the database, optionally canonicalizes it against the
    GBIF Backbone Taxonomy API to deduplicate synonyms and populate gbif_id,
    taxonomy, and occurrence count, falling back cleanly to Gemini's fields.
    """
    raw_sci_name = candidate_data.get('scientificName', '')
    normalized_name = _normalize_binomial(raw_sci_name)
    if not normalized_name:
        return None

    # 1. Fast path: already in DB by canonical name or known protonym.
    existing = _find_existing_insect(normalized_name)
    if existing is not None:
        if existing.type != Species.INSECT_TYPE:
            logger.warning(
                'Skipping homonym %r (existing type=%s, expected=%s)',
                normalized_name,
                existing.type,
                Species.INSECT_TYPE,
            )
            return None
        return existing

    # 2. Optional GBIF canonicalization (also resolves synonyms to existing rows).
    gbif_match = gbif.match_arthropod_species(normalized_name) if use_gbif else None
    canonical_name = normalized_name
    authorship = ''
    gbif_id = ''
    gbif_genus = ''
    gbif_family = ''
    protonyms = []

    if gbif_match:
        canonical_name = _normalize_binomial(gbif_match['canonical_name']) or normalized_name
        authorship = gbif_match.get('authorship', '')
        gbif_id = gbif_match.get('gbif_id', '')
        gbif_genus = gbif_match.get('genus', '')
        gbif_family = gbif_match.get('family', '')

        if canonical_name.lower() != normalized_name.lower():
            # Re-check DB with the GBIF-canonicalized accepted name!
            existing = _find_existing_insect(canonical_name)
            if existing is not None:
                if existing.type != Species.INSECT_TYPE:
                    return None
                existing_protonyms = list(existing.protonyms or [])
                if normalized_name.lower() not in {
                    p.lower() for p in existing_protonyms if isinstance(p, str)
                }:
                    existing_protonyms.append(normalized_name)
                    existing.protonyms = existing_protonyms
                    existing.save(update_fields=['protonyms'])
                return existing
            protonyms = [normalized_name]

    # 3. Prepare metadata and create on-the-fly.
    common_name = (candidate_data.get('commonName') or '').strip()
    common_names = [common_name] if common_name else []

    genus = (
        gbif_genus
        or (candidate_data.get('genus') or '').strip().capitalize()
        or canonical_name.split()[0]
    )
    family = (gbif_family or (candidate_data.get('family') or '').strip()).capitalize()

    try:
        rarity_gpt = float(candidate_data.get('rarityScore', 3.2))
        rarity_gpt = max(1.0, min(5.0, rarity_gpt))
    except (TypeError, ValueError):
        rarity_gpt = 3.2

    body_length_cm = None
    try:
        raw_length = candidate_data.get('bodyLengthCm')
        if raw_length is not None:
            parsed_length = float(raw_length)
            if 0.05 <= parsed_length <= 50.0:
                body_length_cm = round(parsed_length, 2)
    except (TypeError, ValueError):
        body_length_cm = None

    number_of_occurrences = None
    if use_gbif and gbif_id:
        number_of_occurrences = gbif.get_occurrence_count(gbif_id)

    species, created = Species.objects.get_or_create(
        scientificNameWithoutAuthor=canonical_name,
        defaults={
            'type': Species.INSECT_TYPE,
            'scientificNameAuthorship': authorship,
            'commonNames': common_names,
            'protonyms': protonyms,
            'genus': genus,
            'family': family,
            'gbif_id': gbif_id,
            'number_of_occurrences': number_of_occurrences,
            'rarity_gpt': rarity_gpt,
            'body_length_cm': body_length_cm,
        },
    )
    if not created and species.type != Species.INSECT_TYPE:
        logger.warning(
            'Skipping homonym %r after get_or_create (type=%s)',
            canonical_name,
            species.type,
        )
        return None
    if created:
        logger.info(
            'Created insect species on-the-fly: %s (%s, gbif_id=%s)',
            species,
            canonical_name,
            gbif_id or 'none',
        )
    return species


def gemini_identify_few_shot(
    image_path: str,
    location: str,
    model_id: str = 'gemini-4-hydrogen'
):
    """Identify a species through the Gemini API

    Args:
        image_path (str): path to an image file
        location (str): gps coordinates to include as metadata

    Returns:
        IdentificationResponse: identification response for the input image
    """

    image = PIL.Image.open(image_path)
    metadata = "Metadata: " + str(location)
    contents = (PROMPT_PREFIX, metadata, image,)

    global client
    if client is None:
        client = genai.Client()
    response = client.models.generate_content(
        model=model_id,
        contents=contents,
        config={
            "response_mime_type": "application/json",
            "response_schema": list[IdentificationCandidate],
        },
    )

    # Parse response
    candidates = []
    candidates_data = json.loads(response.text)
    for candidate_data in candidates_data:
        query = Q(scientificNameWithoutAuthor=candidate_data['scientificName'])
        if not Species.objects.filter(query).exists():
            query |= Q(commonNames__icontains=[candidate_data['commonName']])
        species = Species.objects.filter(query).all()
        candidates.extend([ModelIdentificationCandidate(species=s, confidence=candidate_data['confidence']/len(species)) for s in species])
    return IdentificationResponse(candidates=candidates, raw_response=response.text)


def gemini_identify_insect(
    image_path: str,
    location: tp.Any,
    model_id: str = 'gemini-4-hydrogen',
    use_gbif: bool = True,
) -> IdentificationResponse:
    """Identify an insect or terrestrial arthropod via Gemini, creating new Species on-the-fly."""
    image = PIL.Image.open(image_path)
    metadata = "Metadata: " + str(location)
    contents = (INSECT_PROMPT_PREFIX, metadata, image)

    global client
    if client is None:
        client = genai.Client()
    response = client.models.generate_content(
        model=model_id,
        contents=contents,
        config={
            "response_mime_type": "application/json",
            "response_schema": list[InsectIdentificationCandidate],
        },
    )

    candidates_data = json.loads(response.text)
    candidates_by_species_id: dict[int, ModelIdentificationCandidate] = {}

    for candidate_data in candidates_data:
        species = get_or_create_insect_species(candidate_data, use_gbif=use_gbif)
        if species is None:
            continue
        try:
            confidence = float(candidate_data.get('confidence', 0.0))
        except (TypeError, ValueError):
            confidence = 0.0
        confidence = max(0.0, min(1.0, confidence))

        if species.id in candidates_by_species_id:
            existing_cand = candidates_by_species_id[species.id]
            existing_cand.confidence = min(1.0, existing_cand.confidence + confidence)
        else:
            candidates_by_species_id[species.id] = ModelIdentificationCandidate(
                species=species,
                confidence=confidence,
            )

    candidates = sorted(
        candidates_by_species_id.values(),
        key=lambda c: c.confidence,
        reverse=True,
    )
    return IdentificationResponse(candidates=candidates, raw_response=response.text)

