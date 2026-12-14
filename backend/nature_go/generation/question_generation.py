import inspect
import json
import logging
from string import Template
import typing as tp
from pydantic import BaseModel, ValidationError, field_validator, model_validator

from nature_go.i18n import normalize_language
from .prompts import question_prompt
from . import utils

logger = logging.getLogger(__name__)

VALID_DIFFICULTIES = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}


class QuizQuestion(BaseModel):
    question: str
    choices: list[str]
    correct_choice: int
    paragraph_index: tp.Optional[int] = None
    difficulty: tp.Literal["Easy", "Medium", "Hard"] = "Medium"

    @field_validator("paragraph_index", mode="before")
    @classmethod
    def normalize_paragraph_index(cls, value):
        if value is None or isinstance(value, bool):
            return None
        try:
            idx = int(value)
        except (TypeError, ValueError):
            return None
        if 0 <= idx <= 2:
            return idx
        return None

    @field_validator("difficulty", mode="before")
    @classmethod
    def normalize_difficulty(cls, value):
        if isinstance(value, str):
            normalized = VALID_DIFFICULTIES.get(value.strip().lower())
            if normalized:
                return normalized
        return "Medium"

    @model_validator(mode="after")
    def validate_bounds(self) -> "QuizQuestion":
        self.question = self.question.strip()
        if not self.question:
            raise ValueError("question must not be empty")
        self.choices = [
            c.strip() for c in self.choices if isinstance(c, str) and c.strip()
        ]
        if len(self.choices) < 2:
            raise ValueError("choices must contain at least 2 options")
        if not (0 <= self.correct_choice < len(self.choices)):
            raise ValueError(
                f"correct_choice {self.correct_choice} out of bounds for {len(self.choices)} choices"
            )
        return self


def format_descriptions_material(descriptions: tp.Sequence[str]) -> str:
    """Format species.descriptions paragraphs with [Paragraph i] tags so the LLM can align paragraph_index."""
    parts = []
    for idx, para in enumerate(descriptions):
        if isinstance(para, str) and para.strip():
            parts.append(f"[Paragraph {idx}]\n{para.strip()}")
    return "\n\n".join(parts)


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


def parse_questions(questions: str) -> list[dict]:
    if not isinstance(questions, str) or not questions.strip():
        logger.warning("Empty or non-string question response received.")
        return []

    cleaned = _strip_code_fences(questions)
    data = None
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start_index = cleaned.find("[")
        end_index = cleaned.rfind("]")
        if start_index != -1 and end_index > start_index:
            try:
                data = json.loads(cleaned[start_index:end_index + 1])
            except json.JSONDecodeError as exc:
                logger.warning("Failed to decode question JSON: %s", exc)
                return []
        else:
            logger.warning("Failed to locate JSON array in question response.")
            return []

    if isinstance(data, dict) and isinstance(data.get("questions"), list):
        raw_items = data["questions"]
    elif isinstance(data, list):
        raw_items = data
    else:
        logger.warning("Unexpected question JSON structure: %s", type(data).__name__)
        return []

    valid_questions: list[dict] = []
    for item in raw_items:
        if not isinstance(item, dict):
            logger.warning("Skipping non-dict question item: %r", item)
            continue
        if isinstance(item.get("correct_choice"), bool):
            logger.warning("Skipping question with boolean correct_choice: %r", item)
            continue
        try:
            validated = QuizQuestion.model_validate(item)
        except ValidationError as exc:
            logger.warning("Skipping invalid question item: %s", exc)
            continue
        valid_questions.append(validated.model_dump())

    return valid_questions


def generate_questions(
    generate_text: tp.Callable,
    species,
    material: str | None = None,
    prompt: str | None = None,
    language: str = "en",
):
    lang = normalize_language(language)
    if prompt is None:
        prompt = (
            question_prompt.question_prompt_few_shot_fr
            if lang == "fr"
            else question_prompt.question_prompt_few_shot
        )
    if not isinstance(prompt, str):
        raise TypeError(f"Prompt must be a string, got {type(prompt)}")
    if not callable(generate_text):
        raise TypeError(f"generate_text is not callable, it is {type(generate_text)}")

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
        if lang == "fr":
            material = (
                f"Appuie-toi sur des connaissances établies d'histoire naturelle concernant {common_name} ({scientific_name})."
            )
        else:
            material = (
                f"Use established natural history facts about {common_name} ({scientific_name})."
            )

    current_prompt_str = Template(prompt).safe_substitute(
        species_name=common_name,
        material=material,
    )

    try:
        if _supports_response_schema(generate_text):
            response_content = generate_text(
                contents=[current_prompt_str],
                response_schema=list[QuizQuestion],
            )
        else:
            response_content = generate_text(contents=[current_prompt_str])
    except TypeError as exc:
        logger.error("TypeError during generate_text call in generate_questions: %s", exc)
        raise
    except Exception as exc:
        logger.error("Failed to generate questions for %s: %s", scientific_name, exc)
        return [], ""

    if not isinstance(response_content, str):
        logger.warning(
            "response_content from generate_text is not a string. Type: %s",
            type(response_content),
        )
        return [], ""

    questions = parse_questions(response_content)
    return questions, response_content
