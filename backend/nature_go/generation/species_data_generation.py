"""Species dimension generation functions using Gemini API."""

import inspect
import json
import logging
import math
from pydantic import BaseModel
from generation.gemini import generate_text

logger = logging.getLogger(__name__)

MIN_BODY_LENGTH_CM = 0.0
MAX_BODY_LENGTH_CM = 500.0


class SpeciesSizeResponse(BaseModel):
    body_length_cm: float


def _supports_response_schema(fn) -> bool:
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


def _generate_and_parse_size(prompt: str, species_name: str, kind: str) -> float | None:
    try:
        if _supports_response_schema(generate_text):
            response = generate_text(prompt, response_schema=SpeciesSizeResponse)
        else:
            response = generate_text(prompt)
        if not isinstance(response, str) or not response.strip():
            logger.warning("Empty %s size response for %s", kind, species_name)
            return None
        data = json.loads(_strip_code_fences(response))
        if not isinstance(data, dict):
            logger.warning("Non-object %s size response for %s", kind, species_name)
            return None
        raw_value = data.get("body_length_cm")
        if raw_value is None or isinstance(raw_value, bool):
            logger.warning("Missing or invalid body_length_cm for %s: %r", species_name, raw_value)
            return None
        size_cm = float(raw_value)
        if not math.isfinite(size_cm) or not (MIN_BODY_LENGTH_CM < size_cm < MAX_BODY_LENGTH_CM):
            logger.warning(
                "Out-of-range %s size for %s: %s cm (expected 0 < cm < 500)",
                kind,
                species_name,
                size_cm,
            )
            return None
        return size_cm
    except Exception as e:
        logger.error("Failed to generate/parse %s size for %s: %s", kind, species_name, e)
        return None


def generate_bird_size(species_name: str) -> float | None:
    """Use Gemini to get approximate body length in cm for a bird species.

    Args:
        species_name: Common or scientific name of the bird species.

    Returns:
        Body length in centimeters, or None if generation fails.
    """
    prompt = f"""What is the typical body length in centimeters for the bird species "{species_name}"?

Body length is measured from bill tip to tail tip.

Return ONLY a JSON object with this exact format:
{{"body_length_cm": <number>}}

Example response for American Robin:
{{"body_length_cm": 25}}"""

    return _generate_and_parse_size(prompt, species_name, "bird")


def generate_insect_size(species_name: str) -> float | None:
    """Use Gemini to get approximate body length or wingspan in cm for an insect/arthropod species."""
    prompt = f"""What is the typical adult body length in centimeters (or wingspan in cm for butterflies and moths) for the insect or arthropod species "{species_name}"?

Return ONLY a JSON object with this exact format:
{{"body_length_cm": <number>}}

Example response for Seven-spot Ladybird:
{{"body_length_cm": 0.7}}"""

    return _generate_and_parse_size(prompt, species_name, "insect")
