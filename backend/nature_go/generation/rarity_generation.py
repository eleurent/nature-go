"""Context-aware rarity scoring using Gemini with regional/seasonal caching."""

from datetime import datetime
import inspect
import json
import logging
import math
import typing as tp

from django.db import IntegrityError
from pydantic import BaseModel

from generation.prompts.rarity_prompt import (
    OBSERVATION_RARITY_FR_ADDENDUM,
    OBSERVATION_RARITY_PROMPT,
    RARITY_REASON_TRANSLATION_PROMPT,
)
from nature_go.i18n import normalize_language
from observation.models import (
    Observation,
    RARITY_COMMON,
    RARITY_LEGENDARY,
    RARITY_RARE,
    RARITY_UNCOMMON,
    RegionalRarity,
    Species,
)

logger = logging.getLogger(__name__)

# Coarse spatial grid size in degrees (~220 km at the equator, ~150 km in Europe/US)
GRID_DEGREES = 2

# Sub-score weights for composite score in [1.0, 5.0]
WEIGHT_LOCAL_SCARCITY = 0.50
WEIGHT_ENCOUNTER_DIFFICULTY = 0.25
WEIGHT_CHARISMA = 0.25

# Tier thresholds on the [1.0, 5.0] composite score
UNCOMMON_THRESHOLD = 2.25
RARE_THRESHOLD = 3.00
LEGENDARY_THRESHOLD = 3.70
LEGENDARY_MIN_SCARCITY = 3.5
VAGRANT_MIN_SCARCITY = 4.0


class RarityRatingResponse(BaseModel):
    local_scarcity: float
    encounter_difficulty: float
    charisma: float
    is_vagrant: bool
    reason: str


class BilingualRarityRatingResponse(RarityRatingResponse):
    reason_fr: tp.Optional[str] = None


class TranslatedRarityReasonResponse(BaseModel):
    reason: str


def _supports_response_schema(fn: tp.Callable) -> bool:
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return False
    return (
        "response_schema" in sig.parameters
        or any(
            p.kind == inspect.Parameter.VAR_KEYWORD
            for p in sig.parameters.values()
        )
    )


def _clamp(value: float, low: float = 1.0, high: float = 5.0) -> float:
    return max(low, min(high, value))


def parse_coordinates(location: tp.Any) -> tp.Optional[tp.Tuple[float, float]]:
    """Extract (latitude, longitude) from an Observation.location dict if valid."""
    if not isinstance(location, dict):
        return None
    raw_lat = location.get("latitude")
    raw_lon = location.get("longitude")
    if raw_lat is None or raw_lon is None:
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


def bucket_location(
    location: tp.Any, grid_degrees: int = GRID_DEGREES
) -> tp.Tuple[str, tp.Optional[tp.Tuple[int, int]]]:
    """Bucket GPS coordinates to a coarse lat/lon grid key for caching.

    Returns:
        (region_key, (bucket_lat, bucket_lon)) or ("global", None) if no location.
    """
    coords = parse_coordinates(location)
    if coords is None:
        return "global", None

    lat, lon = coords
    bucket_lat = int(round(lat / grid_degrees) * grid_degrees)
    bucket_lat = max(-90, min(90, bucket_lat))
    bucket_lon = int(round(lon / grid_degrees) * grid_degrees)
    if bucket_lon == -180:
        bucket_lon = 180
    bucket_lon = max(-180, min(180, bucket_lon))

    lat_hemi = "N" if bucket_lat >= 0 else "S"
    lon_hemi = "E" if bucket_lon >= 0 else "W"
    region_key = f"{abs(bucket_lat)}{lat_hemi}_{abs(bucket_lon)}{lon_hemi}"
    return region_key, (bucket_lat, bucket_lon)


def get_season(
    dt: tp.Optional[datetime], latitude: tp.Optional[float] = None
) -> str:
    """Return meteorological season, flipping for the Southern Hemisphere."""
    if dt is None:
        return "any"

    month = dt.month
    if month in (3, 4, 5):
        season = "spring"
    elif month in (6, 7, 8):
        season = "summer"
    elif month in (9, 10, 11):
        season = "autumn"
    else:
        season = "winter"

    if latitude is not None and latitude < 0:
        flip = {
            "spring": "autumn",
            "summer": "winter",
            "autumn": "spring",
            "winter": "summer",
        }
        return flip[season]
    return season


def compute_rarity_score(
    local_scarcity: float,
    encounter_difficulty: float,
    charisma: float,
) -> float:
    """Compute weighted composite encounter score in [1.0, 5.0]."""
    scarcity = _clamp(float(local_scarcity))
    difficulty = _clamp(float(encounter_difficulty))
    cool = _clamp(float(charisma))
    return (
        WEIGHT_LOCAL_SCARCITY * scarcity
        + WEIGHT_ENCOUNTER_DIFFICULTY * difficulty
        + WEIGHT_CHARISMA * cool
    )


def compute_rarity_tier(
    local_scarcity: float,
    encounter_difficulty: float,
    charisma: float,
    is_vagrant: bool = False,
) -> str:
    """Map decomposed sub-scores to one of the four canonical rarity tiers."""
    scarcity = _clamp(float(local_scarcity))
    score = compute_rarity_score(scarcity, encounter_difficulty, charisma)

    if is_vagrant and scarcity >= VAGRANT_MIN_SCARCITY:
        return RARITY_LEGENDARY
    if score >= LEGENDARY_THRESHOLD and scarcity >= LEGENDARY_MIN_SCARCITY:
        return RARITY_LEGENDARY
    if score >= RARE_THRESHOLD:
        return RARITY_RARE
    if score >= UNCOMMON_THRESHOLD:
        return RARITY_UNCOMMON
    return RARITY_COMMON


def _strip_code_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 2:
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def parse_rarity_response(raw_text: str) -> tp.Optional[dict]:
    """Parse and validate Gemini JSON output into normalized sub-score fields."""
    if not raw_text:
        return None
    try:
        payload = json.loads(_strip_code_fences(raw_text))
    except (json.JSONDecodeError, TypeError) as exc:
        logger.warning("Failed to parse rarity JSON response: %s", exc)
        return None

    if not isinstance(payload, dict):
        return None

    raw_scarcity = payload.get("local_scarcity")
    raw_difficulty = payload.get("encounter_difficulty")
    raw_charisma = payload.get("charisma")
    if (
        isinstance(raw_scarcity, bool)
        or isinstance(raw_difficulty, bool)
        or isinstance(raw_charisma, bool)
    ):
        logger.warning("Boolean rarity sub-scores rejected in response.")
        return None

    try:
        parsed_scarcity = float(payload["local_scarcity"])
        parsed_difficulty = float(payload["encounter_difficulty"])
        parsed_charisma = float(payload["charisma"])
    except (KeyError, TypeError, ValueError) as exc:
        logger.warning("Invalid rarity sub-scores in response: %s", exc)
        return None

    if not (
        math.isfinite(parsed_scarcity)
        and math.isfinite(parsed_difficulty)
        and math.isfinite(parsed_charisma)
    ):
        return None

    local_scarcity = _clamp(parsed_scarcity)
    encounter_difficulty = _clamp(parsed_difficulty)
    charisma = _clamp(parsed_charisma)

    raw_vagrant = payload.get("is_vagrant", False)
    if isinstance(raw_vagrant, str):
        is_vagrant = raw_vagrant.strip().lower() in ("true", "1", "yes")
    else:
        is_vagrant = bool(raw_vagrant)

    reason = str(payload.get("reason") or "").strip()[:280]
    reason_fr = str(payload.get("reason_fr") or "").strip()[:280]
    rarity = compute_rarity_tier(
        local_scarcity=local_scarcity,
        encounter_difficulty=encounter_difficulty,
        charisma=charisma,
        is_vagrant=is_vagrant,
    )
    result = {
        "local_scarcity": local_scarcity,
        "encounter_difficulty": encounter_difficulty,
        "charisma": charisma,
        "is_vagrant": is_vagrant,
        "rarity": rarity,
        "reason": reason,
    }
    if reason_fr:
        result["reason_fr"] = reason_fr
    return result


def build_rarity_prompt(
    species: Species,
    bucket_coords: tp.Optional[tp.Tuple[int, int]],
    season: str,
    language: str = "en",
) -> str:
    common_name = species.commonNames[0] if species.commonNames else species.scientificNameWithoutAuthor
    if bucket_coords is not None:
        lat, lon = bucket_coords
        lat_str = f"{abs(lat)}°{'N' if lat >= 0 else 'S'}"
        lon_str = f"{abs(lon)}°{'E' if lon >= 0 else 'W'}"
        location_context = f"near {lat_str}, {lon_str}"
    else:
        location_context = "unknown (rate globally across its typical human-inhabited range)"

    season_context = season if season != "any" else "unspecified season"

    prompt = OBSERVATION_RARITY_PROMPT.format(
        common_name=common_name,
        scientific_name=species.scientificNameWithoutAuthor,
        species_type=species.type,
        location_context=location_context,
        season_context=season_context,
    )
    if normalize_language(language) == "fr":
        prompt = f"{prompt}\n{OBSERVATION_RARITY_FR_ADDENDUM}"
    return prompt


def fetch_rarity_scores(
    prompt: str,
    generate_text_fn: tp.Optional[tp.Callable] = None,
    label: str = "",
    language: str = "en",
) -> tp.Optional[dict]:
    """Call Gemini (pure HTTP, no DB access) and parse rarity sub-scores."""
    if generate_text_fn is None:
        try:
            from generation.gemini import generate_text as default_generate_text
            generate_text_fn = default_generate_text
        except Exception as exc:
            logger.warning("Gemini client unavailable for rarity scoring: %s", exc)
            return None

    schema = (
        BilingualRarityRatingResponse
        if normalize_language(language) == "fr"
        else RarityRatingResponse
    )
    try:
        if _supports_response_schema(generate_text_fn):
            raw_response = generate_text_fn(
                prompt, response_schema=schema
            )
        else:
            raw_response = generate_text_fn(prompt)
    except Exception as exc:
        logger.warning(
            "Gemini rarity scoring failed%s: %s",
            f" for {label}" if label else "",
            exc,
        )
        return None

    return parse_rarity_response(raw_response)


def translate_rarity_reason(
    english_reason: str,
    species: Species,
    language: str = "fr",
    generate_text_fn: tp.Optional[tp.Callable] = None,
) -> str:
    """Translate an English RegionalRarity.reason into the target language (best-effort)."""
    lang = normalize_language(language)
    if lang == "en" or not english_reason or not english_reason.strip():
        return ""

    if generate_text_fn is None:
        try:
            from generation.gemini import generate_text as default_generate_text
            generate_text_fn = default_generate_text
        except Exception as exc:
            logger.warning("Gemini client unavailable for rarity reason translation: %s", exc)
            return ""

    prompt = RARITY_REASON_TRANSLATION_PROMPT.format(
        species_name=species.get_display_name(lang),
        scientific_name=species.scientificNameWithoutAuthor,
        english_reason=english_reason.strip(),
    )
    try:
        if _supports_response_schema(generate_text_fn):
            raw_response = generate_text_fn(
                prompt, response_schema=TranslatedRarityReasonResponse
            )
        else:
            raw_response = generate_text_fn(prompt)
    except Exception as exc:
        logger.warning("Failed to translate rarity reason for %s: %s", species, exc)
        return ""

    if not isinstance(raw_response, str) or not raw_response.strip():
        return ""

    cleaned = _strip_code_fences(raw_response)
    try:
        payload = json.loads(cleaned)
        if isinstance(payload, dict):
            translated = str(payload.get("reason") or payload.get("reason_fr") or "").strip()
            return translated[:280]
    except (json.JSONDecodeError, TypeError):
        pass
    return ""


def save_regional_rarity(
    species: Species,
    region_key: str,
    season: str,
    parsed: dict,
) -> tp.Optional[RegionalRarity]:
    """Persist parsed rarity sub-scores to RegionalRarity (main-thread DB write)."""
    defaults = {
        k: v
        for k, v in parsed.items()
        if k != "reason_fr"
    }
    reason_fr = parsed.get("reason_fr")
    if reason_fr:
        existing = RegionalRarity.objects.filter(
            species=species,
            region_key=region_key,
            season=season,
        ).first()
        translations = dict((existing.reason_translations or {}) if existing else {})
        translations["fr"] = str(reason_fr).strip()[:280]
        defaults["reason_translations"] = translations

    try:
        regional_rarity, _ = RegionalRarity.objects.update_or_create(
            species=species,
            region_key=region_key,
            season=season,
            defaults=defaults,
        )
    except IntegrityError:
        regional_rarity = RegionalRarity.objects.filter(
            species=species,
            region_key=region_key,
            season=season,
        ).first()
    return regional_rarity


def get_or_create_regional_rarity(
    species: Species,
    location: tp.Any = None,
    dt: tp.Optional[datetime] = None,
    generate_text_fn: tp.Optional[tp.Callable[[str], str]] = None,
    force: bool = False,
    language: str = "en",
) -> tp.Optional[RegionalRarity]:
    """Fetch cached RegionalRarity or generate one via Gemini."""
    lang = normalize_language(language)
    coords = parse_coordinates(location)
    region_key, bucket_coords = bucket_location(location)
    latitude = coords[0] if coords is not None else None
    season = get_season(dt, latitude=latitude)

    if not force:
        cached = RegionalRarity.objects.filter(
            species=species,
            region_key=region_key,
            season=season,
        ).first()
        if cached is not None:
            if lang != "en":
                translations = cached.reason_translations or {}
                if not (isinstance(translations, dict) and translations.get(lang)) and cached.reason:
                    translated = translate_rarity_reason(
                        cached.reason,
                        species=species,
                        language=lang,
                        generate_text_fn=generate_text_fn,
                    )
                    if translated:
                        updated_translations = dict(translations) if isinstance(translations, dict) else {}
                        updated_translations[lang] = translated
                        cached.reason_translations = updated_translations
                        cached.save(update_fields=["reason_translations", "updated_at"])
            return cached

    prompt = build_rarity_prompt(species, bucket_coords, season, language=lang)
    parsed = fetch_rarity_scores(
        prompt,
        generate_text_fn=generate_text_fn,
        label=f"{species} ({region_key}, {season})",
        language=lang,
    )
    if parsed is None:
        return None

    return save_regional_rarity(species, region_key, season, parsed)


def rate_observation_rarity(
    observation: Observation,
    generate_text_fn: tp.Optional[tp.Callable[[str], str]] = None,
    force: bool = False,
    save: bool = True,
    language: str = "en",
) -> str:
    """Rate an Observation's context-aware rarity (with cache + fallback)."""
    if observation.species is None:
        return RARITY_COMMON

    lang = normalize_language(language)
    regional_rarity = get_or_create_regional_rarity(
        species=observation.species,
        location=observation.location,
        dt=observation.datetime,
        generate_text_fn=generate_text_fn,
        force=force,
        language=lang,
    )

    if regional_rarity is not None:
        observation.rarity = regional_rarity.rarity
        observation.rarity_reason = regional_rarity.reason
        observation.regional_rarity = regional_rarity
    else:
        observation.rarity = observation.species.rarity
        observation.rarity_reason = ""
        observation.regional_rarity = None

    if save and observation.pk is not None:
        observation.save(update_fields=["rarity", "rarity_reason", "regional_rarity"])

    return observation.rarity
