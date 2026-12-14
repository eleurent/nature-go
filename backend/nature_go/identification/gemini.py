from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
import json
import logging
import math
import re
import threading
import typing as tp
import PIL.Image
import PIL.ImageOps
from google import genai
from pydantic import BaseModel

from identification import gbif
from observation.models import (
    IdentificationCandidate as ModelIdentificationCandidate,
    IdentificationResponse,
    Species,
)

logger = logging.getLogger(__name__)

_client_lock = threading.Lock()
client = None

MAX_IDENTIFICATION_IMAGE_DIM = 1536
MAX_GEMINI_EXTRA_IMAGES = 4

_MONTH_NAMES = (
    '',
    'January',
    'February',
    'March',
    'April',
    'May',
    'June',
    'July',
    'August',
    'September',
    'October',
    'November',
    'December',
)


def _get_client():
    """Return a lazily initialized thread-safe Gemini client."""
    global client
    if client is None:
        with _client_lock:
            if client is None:
                client = genai.Client()
    return client


def _load_image_for_gemini(image_path: str) -> PIL.Image.Image:
    """Open, EXIF-orient, detach from file handle, and downscale an image for Gemini."""
    with PIL.Image.open(image_path) as raw_img:
        image = PIL.ImageOps.exif_transpose(raw_img)
        if image is raw_img:
            image = raw_img.copy()
        image.thumbnail((MAX_IDENTIFICATION_IMAGE_DIM, MAX_IDENTIFICATION_IMAGE_DIM))
    return image


def _load_images_for_gemini(
    image_path: str,
    extra_image_paths: tp.Optional[tp.Sequence[str]] = None,
) -> list[PIL.Image.Image]:
    """Load the primary image plus up to MAX_GEMINI_EXTRA_IMAGES additional angle images."""
    images = [_load_image_for_gemini(image_path)]
    if extra_image_paths:
        for extra_path in list(extra_image_paths)[:MAX_GEMINI_EXTRA_IMAGES]:
            if extra_path:
                images.append(_load_image_for_gemini(extra_path))
    return images


def _parse_numeric_coordinates(location: tp.Any) -> tp.Optional[tp.Tuple[float, float]]:
    """Strictly validate numeric (latitude, longitude) coordinates from location metadata."""
    if not isinstance(location, dict):
        return None
    raw_lat = location.get('latitude')
    raw_lon = location.get('longitude')
    if (
        raw_lat is None
        or raw_lon is None
        or isinstance(raw_lat, bool)
        or isinstance(raw_lon, bool)
    ):
        return None
    try:
        lat = float(raw_lat)
        lon = float(raw_lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return None
    if lat < -90.0 or lat > 90.0 or lon < -180.0 or lon > 180.0:
        return None
    return lat, lon


def _extract_month(observed_at: tp.Any) -> tp.Optional[int]:
    """Extract a valid calendar month (1-12) from a date/datetime or ISO string."""
    if observed_at is None:
        return None
    if isinstance(observed_at, (datetime, date)):
        return observed_at.month
    if isinstance(observed_at, str):
        cleaned = observed_at.strip()
        if not cleaned:
            return None
        try:
            if cleaned.endswith('Z'):
                cleaned = cleaned[:-1] + '+00:00'
            return datetime.fromisoformat(cleaned).month
        except ValueError:
            return None
    return None


def _month_to_season(month: int, latitude: tp.Optional[float] = None) -> str:
    """Return meteorological season, flipping for the Southern Hemisphere."""
    if month in (3, 4, 5):
        season = 'spring'
    elif month in (6, 7, 8):
        season = 'summer'
    elif month in (9, 10, 11):
        season = 'autumn'
    else:
        season = 'winter'

    if latitude is not None and latitude < 0:
        flip = {
            'spring': 'autumn',
            'summer': 'winter',
            'autumn': 'spring',
            'winter': 'summer',
        }
        return flip[season]
    return season


def _format_metadata(
    location: tp.Any,
    observed_at: tp.Optional[tp.Any] = None,
) -> str:
    """Format strictly validated numeric coordinates and optional month/season for prompts."""
    parts = []
    coords = _parse_numeric_coordinates(location)
    latitude = None
    if coords is not None:
        latitude, longitude = coords
        parts.append(f'Location (latitude, longitude): {latitude:.4f}, {longitude:.4f}')

    month = _extract_month(observed_at)
    if month is not None and 1 <= month <= 12:
        season = _month_to_season(month, latitude=latitude)
        parts.append(f'Observed: {_MONTH_NAMES[month]} ({season})')

    if not parts:
        return 'Metadata: none'
    return 'Metadata: ' + '; '.join(parts)


def _parse_candidates_json(raw_text: tp.Optional[str]) -> list[dict]:
    """Safely parse Gemini JSON list output without crashing on None or malformed JSON."""
    if not raw_text or not isinstance(raw_text, str):
        logger.warning('Gemini identification returned empty or non-string response text.')
        return []
    cleaned = raw_text.strip()
    if cleaned.startswith('```'):
        lines = cleaned.splitlines()
        if len(lines) >= 2:
            lines = lines[1:]
        if lines and lines[-1].strip() == '```':
            lines = lines[:-1]
        cleaned = '\n'.join(lines).strip()
    try:
        parsed = json.loads(cleaned)
    except (json.JSONDecodeError, TypeError) as exc:
        logger.warning('Failed to decode Gemini identification JSON: %s', exc)
        return []
    if not isinstance(parsed, list):
        logger.warning(
            'Expected JSON list from Gemini identification, got %s',
            type(parsed).__name__,
        )
        return []
    return [item for item in parsed if isinstance(item, dict)]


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


PROMPT_PREFIX = """Identify the bird species in the picture, taking location and seasonal metadata into account when provided.

Return up to 5 likely species-level candidates ordered by confidence score in (0, 1). Return an empty list if there is no bird in the picture.

For each candidate, provide:
- commonName: the widely recognized English common name (e.g. "Common kingfisher", "European robin").
- scientificName: the canonical binomial Latin species name without authorship or subspecies (e.g. "Alcedo atthis", "Erithacus rubecula").
- confidence: confidence score in (0, 1).

"""

INSECT_PROMPT_PREFIX = """Identify the insect, arachnid, or terrestrial arthropod species in the picture (including butterflies, moths, beetles, bees, wasps, ants, flies, dragonflies, damselflies, grasshoppers, crickets, mantises, true bugs, spiders, harvestmen, millipedes, centipedes, and woodlice), taking location metadata into account.

Return up to 5 likely species-level candidates ordered by confidence score in (0, 1). Return an empty list if there is no insect, arachnid, or terrestrial arthropod in the image.

For each candidate, provide:
- commonName: the widely recognized English common name (e.g. "Seven-spot ladybird", "European garden spider").
- scientificName: the canonical binomial Latin species name without authorship (e.g. "Coccinella septempunctata", "Araneus diadematus").
- genus: the taxonomic genus (e.g. "Coccinella").
- family: the taxonomic family (e.g. "Coccinellidae").
- rarityScore: a float from 1.0 to 5.0 estimating how rare this species is to encounter in the wild:
  1.0-2.6 = Common (abundant backyard/garden or widespread everyday species),
  2.7-3.3 = Uncommon (regularly seen in suitable habitat or localized/seasonal),
  3.4-4.2 = Rare (scarce, elusive, or specialist habitat),
  4.3-5.0 = Legendary (very rare, endangered, or extraordinary find).
- bodyLengthCm: approximate typical adult body length in centimeters (or wingspan in cm for butterflies and moths), e.g. 0.7 for a ladybird, 5.5 for a peacock butterfly.
- confidence: confidence score in (0, 1).

"""


_UNCERTAIN_TAXON_TOKENS = frozenset({
    'sp',
    'sp.',
    'spp',
    'spp.',
    'cf',
    'cf.',
    'aff',
    'aff.',
    'nr',
    'nr.',
    'indet',
    'indet.',
})
_GENUS_RE = re.compile(r'^[A-Za-z]{2,}$')
_EPITHET_RE = re.compile(r'^[A-Za-z]+(?:-[A-Za-z]+)*$')
_GBIF_RESULT_UNSET = object()


def _normalize_binomial(name: str) -> str:
    """Normalize a scientific binomial name to 'Genus species' capitalization.

    Strips parenthesized subgenera (e.g. ``Aglais (Inachis) io`` -> ``Aglais io``)
    and rejects open-nomenclature / uncertain names (``sp.``, ``spp.``, ``cf.``, ``aff.``).
    """
    cleaned = re.sub(r'\([^)]*\)', ' ', name or '').strip()
    parts = cleaned.split()
    if len(parts) < 2:
        return ''
    if any(part.lower() in _UNCERTAIN_TAXON_TOKENS for part in parts):
        return ''
    raw_genus, raw_epithet = parts[0], parts[1]
    if not _GENUS_RE.fullmatch(raw_genus):
        return ''
    if len(raw_epithet) < 2 or not _EPITHET_RE.fullmatch(raw_epithet):
        return ''
    genus = raw_genus.capitalize()
    epithet = raw_epithet.lower()
    return f'{genus} {epithet}'


def _find_existing_insect(
    scientific_name: str,
    gbif_id: str = '',
) -> tp.Optional[Species]:
    """Find an existing Species by exact scientific name, gbif_id, or stored protonym."""
    direct = Species.objects.filter(
        scientificNameWithoutAuthor__iexact=scientific_name
    ).first()
    if direct is not None:
        return direct

    cleaned_gbif_id = str(gbif_id or '').strip()
    if cleaned_gbif_id:
        by_gbif = Species.objects.filter(
            type=Species.INSECT_TYPE,
            gbif_id=cleaned_gbif_id,
        ).first()
        if by_gbif is not None:
            return by_gbif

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


def _interpret_gbif_result(
    raw_result: tp.Any,
) -> tp.Tuple[str, tp.Any]:
    """Normalize a GBIF match result (GbifMatchResult, legacy dict, or None) into (status, data)."""
    if raw_result is None:
        return gbif.MATCH_STATUS_UNAVAILABLE, None
    if isinstance(raw_result, gbif.GbifMatchResult):
        return raw_result.match_status, (raw_result if raw_result.is_matched else None)
    if isinstance(raw_result, dict):
        status = raw_result.get('match_status')
        if status in (
            gbif.MATCH_STATUS_MATCHED,
            gbif.MATCH_STATUS_REJECTED,
            gbif.MATCH_STATUS_UNAVAILABLE,
        ):
            return status, (raw_result if status == gbif.MATCH_STATUS_MATCHED else None)
        return gbif.MATCH_STATUS_MATCHED, raw_result
    return gbif.MATCH_STATUS_UNAVAILABLE, None


def get_or_create_insect_species(
    candidate_data: dict,
    use_gbif: bool = True,
    gbif_result: tp.Any = _GBIF_RESULT_UNSET,
) -> tp.Optional[Species]:
    """Look up an insect/arthropod species or create it on-the-fly.

    Resolves existing DB records first (by canonical name or protonym). If the
    species is not yet in the database, optionally canonicalizes it against the
    GBIF Backbone Taxonomy API to deduplicate synonyms and populate gbif_id and
    taxonomy. Affirmative GBIF rejections (non-arthropods, DOUBTFUL status,
    low-confidence/non-species matches) are skipped and never persisted; Gemini
    fields are used as a fallback only when GBIF is disabled or unavailable.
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
    canonical_name = normalized_name
    authorship = ''
    gbif_id = ''
    gbif_genus = ''
    gbif_family = ''
    protonyms = []

    if use_gbif:
        raw_gbif = (
            gbif.match_arthropod_species(normalized_name)
            if gbif_result is _GBIF_RESULT_UNSET
            else gbif_result
        )
        match_status, gbif_match = _interpret_gbif_result(raw_gbif)
        if match_status == gbif.MATCH_STATUS_REJECTED:
            logger.info(
                'Skipping GBIF-rejected insect candidate %r (%s)',
                normalized_name,
                getattr(raw_gbif, 'reason', ''),
            )
            return None

        if gbif_match:
            canonical_name = _normalize_binomial(gbif_match['canonical_name']) or normalized_name
            authorship = gbif_match.get('authorship', '')
            gbif_id = gbif_match.get('gbif_id', '')
            gbif_genus = gbif_match.get('genus', '')
            gbif_family = gbif_match.get('family', '')

            # Re-check DB with the GBIF-canonicalized accepted name or gbif_id.
            if canonical_name.lower() != normalized_name.lower() or gbif_id:
                existing = _find_existing_insect(canonical_name, gbif_id=gbif_id)
                if existing is not None:
                    if existing.type != Species.INSECT_TYPE:
                        return None
                    update_fields = []
                    if canonical_name.lower() != normalized_name.lower():
                        existing_protonyms = list(existing.protonyms or [])
                        if normalized_name.lower() not in {
                            p.lower() for p in existing_protonyms if isinstance(p, str)
                        }:
                            existing_protonyms.append(normalized_name)
                            existing.protonyms = existing_protonyms
                            update_fields.append('protonyms')
                    if gbif_id and not existing.gbif_id:
                        existing.gbif_id = gbif_id
                        update_fields.append('gbif_id')
                    if update_fields:
                        existing.save(update_fields=update_fields)
                    return existing
                if canonical_name.lower() != normalized_name.lower():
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
        rarity_gpt = float(candidate_data.get('rarityScore', 2.5))
        if not math.isfinite(rarity_gpt):
            rarity_gpt = 2.5
        rarity_gpt = max(1.0, min(5.0, rarity_gpt))
    except (TypeError, ValueError):
        rarity_gpt = 2.5

    body_length_cm = None
    try:
        raw_length = candidate_data.get('bodyLengthCm')
        if raw_length is not None:
            parsed_length = float(raw_length)
            if math.isfinite(parsed_length) and 0.05 <= parsed_length <= 50.0:
                body_length_cm = round(parsed_length, 2)
    except (TypeError, ValueError):
        body_length_cm = None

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
            'number_of_occurrences': None,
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


def _find_existing_birds(
    scientific_name: str,
    common_name: str = '',
) -> list[Species]:
    """Find matching bird Species by normalized binomial, protonym, or exact common name."""
    normalized_name = _normalize_binomial(scientific_name)
    if normalized_name:
        direct = Species.objects.filter(
            type=Species.BIRD_TYPE,
            scientificNameWithoutAuthor__iexact=normalized_name,
        ).first()
        if direct is not None:
            return [direct]

        # SQLite & PostgreSQL safe protonym lookup
        target_lower = normalized_name.lower()
        protonym_candidates = Species.objects.filter(
            type=Species.BIRD_TYPE,
            protonyms__icontains=normalized_name,
        )
        for species in protonym_candidates:
            for protonym in (species.protonyms or []):
                if isinstance(protonym, str) and (
                    protonym.strip().lower() == target_lower
                    or _normalize_binomial(protonym).lower() == target_lower
                ):
                    return [species]

    # SQLite & PostgreSQL safe common name fallback (pass string, never list, to __icontains)
    cleaned_common = (common_name or '').strip()
    if cleaned_common:
        common_lower = cleaned_common.lower()
        common_candidates = Species.objects.filter(
            type=Species.BIRD_TYPE,
            commonNames__icontains=cleaned_common,
        )
        matched = [
            species
            for species in common_candidates
            if any(
                isinstance(cn, str) and cn.strip().lower() == common_lower
                for cn in (species.commonNames or [])
            )
        ]
        if matched:
            return matched

    return []


def gemini_identify_few_shot(
    image_path: str,
    location: tp.Any,
    model_id: str = 'gemini-4-hydrogen',
    observed_at: tp.Optional[tp.Any] = None,
    extra_image_paths: tp.Optional[tp.Sequence[str]] = None,
) -> IdentificationResponse:
    """Identify a bird species through the Gemini API.

    Args:
        image_path (str): path to an image file
        location (dict | Any): gps coordinates to include as metadata
        model_id (str): Gemini model identifier
        observed_at (datetime | date | str | None): optional observation timestamp for season/month context
        extra_image_paths (Sequence[str] | None): optional additional angle image paths (up to 4)

    Returns:
        IdentificationResponse: identification response for the input image
    """
    images = _load_images_for_gemini(image_path, extra_image_paths=extra_image_paths)
    metadata = _format_metadata(location, observed_at=observed_at)
    contents = (PROMPT_PREFIX, metadata, *images)

    response = _get_client().models.generate_content(
        model=model_id,
        contents=contents,
        config={
            "response_mime_type": "application/json",
            "response_schema": list[IdentificationCandidate],
        },
    )

    candidates_data = _parse_candidates_json(getattr(response, 'text', None))
    candidates_by_species_id: dict[int, ModelIdentificationCandidate] = {}

    for candidate_data in candidates_data:
        matched_species = _find_existing_birds(
            scientific_name=candidate_data.get('scientificName', ''),
            common_name=candidate_data.get('commonName', ''),
        )
        if not matched_species:
            continue

        try:
            confidence = float(candidate_data.get('confidence', 0.0))
        except (TypeError, ValueError):
            confidence = 0.0
        if not math.isfinite(confidence):
            confidence = 0.0
        confidence = max(0.0, min(1.0, confidence))

        share = confidence / len(matched_species)
        for species in matched_species:
            if species.id in candidates_by_species_id:
                existing_cand = candidates_by_species_id[species.id]
                existing_cand.confidence = min(1.0, existing_cand.confidence + share)
            else:
                candidates_by_species_id[species.id] = ModelIdentificationCandidate(
                    species=species,
                    confidence=share,
                )

    candidates = sorted(
        candidates_by_species_id.values(),
        key=lambda c: c.confidence,
        reverse=True,
    )
    return IdentificationResponse(
        candidates=candidates,
        raw_response=getattr(response, 'text', None),
    )


def gemini_identify_insect(
    image_path: str,
    location: tp.Any,
    model_id: str = 'gemini-4-hydrogen',
    use_gbif: bool = True,
    observed_at: tp.Optional[tp.Any] = None,
    extra_image_paths: tp.Optional[tp.Sequence[str]] = None,
) -> IdentificationResponse:
    """Identify an insect or terrestrial arthropod via Gemini, creating new Species on-the-fly."""
    images = _load_images_for_gemini(image_path, extra_image_paths=extra_image_paths)
    metadata = _format_metadata(location, observed_at=observed_at)
    contents = (INSECT_PROMPT_PREFIX, metadata, *images)

    response = _get_client().models.generate_content(
        model=model_id,
        contents=contents,
        config={
            "response_mime_type": "application/json",
            "response_schema": list[InsectIdentificationCandidate],
        },
    )

    candidates_data = _parse_candidates_json(getattr(response, 'text', None))
    candidates_by_species_id: dict[int, ModelIdentificationCandidate] = {}

    # Pre-check DB on the main thread and parallelize GBIF HTTP lookups (up to 5)
    # so unseeded insect candidates never blow past the 30s PWA timeout.
    gbif_results_by_name: dict[str, tp.Any] = {}
    if use_gbif and candidates_data:
        names_to_lookup: list[str] = []
        seen_names: set[str] = set()
        for candidate_data in candidates_data[:5]:
            normalized_name = _normalize_binomial(candidate_data.get('scientificName', ''))
            if not normalized_name or normalized_name in seen_names:
                continue
            seen_names.add(normalized_name)
            if _find_existing_insect(normalized_name) is None:
                names_to_lookup.append(normalized_name)

        if len(names_to_lookup) == 1:
            name = names_to_lookup[0]
            gbif_results_by_name[name] = gbif.match_arthropod_species(name)
        elif len(names_to_lookup) > 1:
            with ThreadPoolExecutor(max_workers=min(5, len(names_to_lookup))) as executor:
                future_to_name = {
                    executor.submit(gbif.match_arthropod_species, name): name
                    for name in names_to_lookup
                }
                for future in as_completed(future_to_name):
                    name = future_to_name[future]
                    try:
                        gbif_results_by_name[name] = future.result()
                    except Exception as exc:
                        logger.warning('Parallel GBIF match failed for %r: %s', name, exc)
                        gbif_results_by_name[name] = gbif.GbifMatchResult(
                            match_status=gbif.MATCH_STATUS_UNAVAILABLE,
                            reason=str(exc),
                        )

    # All DB reads/writes stay sequentially on the main thread.
    for candidate_data in candidates_data:
        normalized_name = _normalize_binomial(candidate_data.get('scientificName', ''))
        prefetched = gbif_results_by_name.get(normalized_name, _GBIF_RESULT_UNSET)
        species = get_or_create_insect_species(
            candidate_data,
            use_gbif=use_gbif,
            gbif_result=prefetched,
        )
        if species is None:
            continue
        try:
            confidence = float(candidate_data.get('confidence', 0.0))
        except (TypeError, ValueError):
            confidence = 0.0
        if not math.isfinite(confidence):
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
    return IdentificationResponse(
        candidates=candidates,
        raw_response=getattr(response, 'text', None),
    )

