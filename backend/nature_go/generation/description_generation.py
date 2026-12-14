import inspect
import json
import logging
import typing as tp
from pydantic import BaseModel, ValidationError
from . import utils
from .prompts import description_prompt

logger = logging.getLogger(__name__)


class DescriptionResponse(BaseModel):
    paragraphs: list[str]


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


def replace_today(summary: str) -> str:
    words = summary.split(" ", 1)
    if words and words[0] == "Today," and len(words) > 1:
        return "[DATE], " + words[1]
    return summary


def _parse_descriptions(response_content: str) -> list[str]:
    cleaned = _strip_code_fences(response_content)
    try:
        parsed = json.loads(cleaned)
    except (json.JSONDecodeError, TypeError) as exc:
        logger.warning("Failed to parse description JSON: %s", exc)
        return []

    try:
        if isinstance(parsed, dict):
            validated = DescriptionResponse.model_validate(parsed)
        elif isinstance(parsed, list):
            validated = DescriptionResponse(paragraphs=parsed)
        else:
            logger.warning(
                "Unexpected description JSON type: %s", type(parsed).__name__
            )
            return []
    except ValidationError as exc:
        logger.warning("Description response failed schema validation: %s", exc)
        return []

    return [p.strip() for p in validated.paragraphs if isinstance(p, str) and p.strip()]


def generate_descriptions(
    generate_text: tp.Callable,
    species,
    prompt: str = description_prompt.summary_v9,
    material: str | None = None,
):
    if not callable(generate_text):
        raise TypeError(f"generate_text is not callable, it is {type(generate_text)}")

    scientific_name = species.scientificNameWithoutAuthor
    first_common = (species.commonNames[0] if species.commonNames else "") or ""
    common_name = first_common.strip() or scientific_name

    if not material or not material.strip():
        material = utils.get_wikipedia_species_page(common_name, scientific_name)

    if not material or not material.strip():
        taxonomy_parts = [
            p
            for p in (getattr(species, "genus", ""), getattr(species, "family", ""))
            if p
        ]
        taxonomy_note = f" (taxonomy: {', '.join(taxonomy_parts)})" if taxonomy_parts else ""
        material = (
            "No reference encyclopedia article was found. Write accurately from "
            f"established natural history knowledge about {common_name} ({scientific_name}){taxonomy_note}."
        )

    job_name = {
        "bird": "ornithologist",
        "plant": "botanist",
        "insect": "entomologist",
    }.get(getattr(species, "type", ""), "naturalist")

    current_prompt_str = prompt.format(
        species_name=common_name,
        material=material,
        job_name=job_name,
    )

    try:
        if _supports_response_schema(generate_text):
            response_content = generate_text(
                contents=[current_prompt_str],
                response_schema=DescriptionResponse,
            )
        else:
            response_content = generate_text(contents=[current_prompt_str])
    except TypeError as exc:
        logger.error("TypeError during generate_text call in generate_descriptions: %s", exc)
        raise
    except Exception as exc:
        logger.error(
            "Failed to generate descriptions for %s: %s",
            scientific_name,
            exc,
        )
        return [], ""

    if not isinstance(response_content, str):
        logger.warning(
            "response_content from generate_text is not a string. Type: %s",
            type(response_content),
        )
        return [], ""

    descriptions = _parse_descriptions(response_content)
    if not descriptions:
        return [], ""

    descriptions = [replace_today(desc) for desc in descriptions]
    return descriptions, response_content
