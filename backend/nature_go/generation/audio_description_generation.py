import logging
import re
from django.core.files.base import ContentFile
from generation import gemini

logger = logging.getLogger(__name__)

NATURALIST_STYLE_DIRECTION = (
    "composed, warm, unhurried 19th-century naturalist reading from a field journal, "
    "articulate and engaging"
)

_LEADING_DATE_RE = re.compile(r"^\s*(?:on\s+)?\[DATE\]\s*[,;:\-–—]*\s*", re.IGNORECASE)
_INLINE_ON_DATE_RE = re.compile(r"\s+(?:on\s+)?\[DATE\](?=\s|$|[,.;:!?])", re.IGNORECASE)
_ANY_DATE_RE = re.compile(r"\[DATE\]", re.IGNORECASE)


def clean_transcript_text(text: str) -> str:
    """Strip [DATE] placeholders cleanly from narration text without awkward punctuation."""
    if not text:
        return ""

    cleaned = _LEADING_DATE_RE.sub("", text)
    cleaned = _INLINE_ON_DATE_RE.sub("", cleaned)
    cleaned = _ANY_DATE_RE.sub("", cleaned)
    # Collapse redundant spaces and fix spaces before punctuation
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r",\s*,+", ",", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    cleaned = re.sub(r"^[,;:\-–—]+\s*", "", cleaned)

    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


def generate_audio_description(species) -> bool:
    """
    Generates an audio description for the given species and saves it.

    Args:
        species: The species object (presumably a Django model instance)
                 with attributes like `descriptions`, `scientificNameWithoutAuthor`,
                 `commonNames`, and an `audio_description` FileField.

    Returns:
        True if audio generation and saving were successful, False otherwise.
    """
    try:
        if species.audio_description:
            return True
        if not species.descriptions:
            logger.error(
                "No descriptions available for species %s to generate audio.",
                species.scientificNameWithoutAuthor,
            )
            return False

        description_text = clean_transcript_text(str(species.descriptions[0]))
        if not description_text:
            logger.error(
                "Cleaned description text is empty for species %s.",
                species.scientificNameWithoutAuthor,
            )
            return False

        display_name = str(species)
        scientific_name = species.scientificNameWithoutAuthor
        if display_name.strip().lower() == scientific_name.strip().lower():
            heading = display_name
        else:
            heading = f"{display_name} ({scientific_name})"

        transcript_text = f"{heading}. {description_text}"
        logger.info("Generating audio for %s", scientific_name)

        audio_bytes, file_extension = gemini.generate_audio(
            transcript_text,
            style=NATURALIST_STYLE_DIRECTION,
        )

        if audio_bytes:
            file_name = f"{scientific_name.replace(' ', '_').lower()}_audio_desc{file_extension}"
            species.audio_description.save(file_name, ContentFile(audio_bytes), save=False)
            species.save()
            logger.info(
                "Successfully generated audio description for %s (%s).",
                scientific_name,
                file_extension,
            )
            return True
        else:
            logger.error(
                "Audio generation failed for species %s. `generate_audio` returned None or empty.",
                scientific_name,
            )
            return False

    except Exception as e:
        logger.error(
            "An error occurred while generating audio description for %s: %s",
            species.scientificNameWithoutAuthor,
            e,
            exc_info=True,
        )
        return False
