import inspect
import json
import logging
import typing as tp
from pydantic import BaseModel, ValidationError

from nature_go.i18n import normalize_language
from . import utils
from .prompts import description_prompt

logger = logging.getLogger(__name__)


class DescriptionResponse(BaseModel):
    paragraphs: list[str]


class LocalizedDescriptionResponse(BaseModel):
    common_name: tp.Optional[str] = None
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


def replace_today(summary: str, language: str = "en") -> str:
    words = summary.split(" ", 1)
    if not words or len(words) < 2:
        return summary
    first = words[0]
    if first == "Today,":
        return "[DATE], " + words[1]
    if normalize_language(language) == "fr" and first.lower() in ("aujourd'hui,", "aujourd’hui,"):
        return "[DATE], " + words[1]
    return summary


def _parse_descriptions(response_content: str) -> list[str]:
    paragraphs, _ = parse_localized_description_response(response_content)
    return paragraphs


def parse_localized_description_response(response_content: str) -> tuple[list[str], str]:
    cleaned = _strip_code_fences(response_content)
    try:
        parsed = json.loads(cleaned)
    except (json.JSONDecodeError, TypeError) as exc:
        logger.warning("Failed to parse description JSON: %s", exc)
        return [], ""

    try:
        if isinstance(parsed, dict):
            validated = LocalizedDescriptionResponse.model_validate(parsed)
        elif isinstance(parsed, list):
            validated = LocalizedDescriptionResponse(paragraphs=parsed)
        else:
            logger.warning(
                "Unexpected description JSON type: %s", type(parsed).__name__
            )
            return [], ""
    except ValidationError as exc:
        logger.warning("Description response failed schema validation: %s", exc)
        return [], ""

    paragraphs = [
        p.strip()
        for p in validated.paragraphs
        if isinstance(p, str) and p.strip()
    ]
    common_name = (
        validated.common_name.strip()
        if isinstance(validated.common_name, str) and validated.common_name.strip()
        else ""
    )
    return paragraphs, common_name


def extract_localized_common_name(response_content: str) -> str:
    if not isinstance(response_content, str) or not response_content.strip():
        return ""
    _, common_name = parse_localized_description_response(response_content)
    return common_name


def generate_descriptions(
    generate_text: tp.Callable,
    species,
    prompt: str | None = None,
    material: str | None = None,
    language: str = "en",
):
    if not callable(generate_text):
        raise TypeError(f"generate_text is not callable, it is {type(generate_text)}")

    lang = normalize_language(language)
    if prompt is None:
        prompt = (
            description_prompt.summary_v9_fr
            if lang == "fr"
            else description_prompt.summary_v9
        )

    scientific_name = species.scientificNameWithoutAuthor
    if lang != "en" and hasattr(species, "get_display_name"):
        common_name = species.get_display_name(lang) or scientific_name
    else:
        first_common = (species.commonNames[0] if species.commonNames else "") or ""
        common_name = first_common.strip() or scientific_name

    if not material or not material.strip():
        if lang == "en":
            material = utils.get_wikipedia_species_page(common_name, scientific_name)
        else:
            material = utils.get_wikipedia_species_page(
                common_name, scientific_name, language=lang
            )

    if not material or not material.strip():
        taxonomy_parts = [
            p
            for p in (getattr(species, "genus", ""), getattr(species, "family", ""))
            if p
        ]
        if lang == "fr":
            taxonomy_note = f" (taxonomie : {', '.join(taxonomy_parts)})" if taxonomy_parts else ""
            material = (
                "Aucun article encyclopédique de référence n'a été trouvé. Rédige avec justesse à partir "
                f"des connaissances établies en histoire naturelle sur {common_name} ({scientific_name}){taxonomy_note}."
            )
        else:
            taxonomy_note = f" (taxonomy: {', '.join(taxonomy_parts)})" if taxonomy_parts else ""
            material = (
                "No reference encyclopedia article was found. Write accurately from "
                f"established natural history knowledge about {common_name} ({scientific_name}){taxonomy_note}."
            )

    if lang == "fr":
        job_name = {
            "bird": "ornithologue",
            "plant": "botaniste",
            "insect": "entomologiste",
        }.get(getattr(species, "type", ""), "naturaliste")
    else:
        job_name = {
            "bird": "ornithologist",
            "plant": "botanist",
            "insect": "entomologist",
        }.get(getattr(species, "type", ""), "naturalist")

    current_prompt_str = prompt.format(
        species_name=common_name,
        scientific_name=scientific_name,
        material=material,
        job_name=job_name,
    )

    schema = LocalizedDescriptionResponse if lang != "en" else DescriptionResponse

    try:
        if _supports_response_schema(generate_text):
            response_content = generate_text(
                contents=[current_prompt_str],
                response_schema=schema,
            )
        else:
            response_content = generate_text(contents=[current_prompt_str])
    except TypeError as exc:
        logger.error("TypeError during generate_text call in generate_descriptions: %s", exc)
        raise
    except Exception as exc:
        logger.error(
            "Failed to generate descriptions for %s (%s): %s",
            scientific_name,
            lang,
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

    descriptions = [replace_today(desc, language=lang) for desc in descriptions]
    return descriptions, response_content
