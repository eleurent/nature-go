import logging
import re
from django.core.files.base import ContentFile
from generation import gemini
from nature_go.i18n import normalize_language

logger = logging.getLogger(__name__)

NATURALIST_STYLE_DIRECTION = (
    "composed, warm, unhurried 19th-century naturalist reading from a field journal, "
    "articulate and engaging"
)

NATURALIST_STYLE_DIRECTION_FR = (
    "naturaliste du XIXe siècle posé, chaleureux et calme, lisant son carnet de terrain "
    "en français naturel, avec une diction claire et vivante"
)

_LEADING_DATE_RE = re.compile(
    r"^\s*(?:on\s+|le\s+)?\[DATE\]\s*[,;:\-–—]*\s*",
    re.IGNORECASE,
)
_INLINE_ON_DATE_RE = re.compile(
    r"\s+(?:on\s+|le\s+)?\[DATE\](?=\s|$|[,.;:!?])",
    re.IGNORECASE,
)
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


def generate_audio_description(species, language: str = "en") -> bool:
    """
    Generates an audio description for the given species and saves it.

    For `language='en'`, uses `species.descriptions[0]` and saves to `species.audio_description`.
    For non-English languages (e.g. `'fr'`), uses `SpeciesTranslation.descriptions[0]` and saves
    to `SpeciesTranslation.audio_description` with a `_{language}` filename suffix so English audio
    is never overwritten.

    Returns:
        True if audio generation and saving were successful, False otherwise.
    """
    lang = normalize_language(language)
    scientific_name = species.scientificNameWithoutAuthor

    try:
        if lang == "en":
            if species.audio_description:
                return True
            if not species.descriptions:
                logger.error(
                    "No descriptions available for species %s to generate audio.",
                    scientific_name,
                )
                return False
            raw_description = str(species.descriptions[0])
            display_name = str(species)
            style = NATURALIST_STYLE_DIRECTION
            translation = None
        else:
            from observation.models import SpeciesTranslation

            translation = SpeciesTranslation.objects.filter(
                species=species, language=lang
            ).first()
            if translation and translation.audio_description:
                return True
            if not translation or not translation.descriptions:
                logger.error(
                    "No %s descriptions available for species %s to generate audio.",
                    lang,
                    scientific_name,
                )
                return False
            raw_description = str(translation.descriptions[0])
            display_name = species.get_display_name(lang)
            style = (
                NATURALIST_STYLE_DIRECTION_FR
                if lang == "fr"
                else NATURALIST_STYLE_DIRECTION
            )

        description_text = clean_transcript_text(raw_description)
        if not description_text:
            logger.error(
                "Cleaned description text is empty for species %s (%s).",
                scientific_name,
                lang,
            )
            return False

        if display_name.strip().lower() == scientific_name.strip().lower():
            heading = display_name
        else:
            heading = f"{display_name} ({scientific_name})"

        transcript_text = f"{heading}. {description_text}"
        logger.info("Generating audio (%s) for %s", lang, scientific_name)

        audio_bytes, file_extension = gemini.generate_audio(
            transcript_text,
            style=style,
            language_code=lang,
        )

        if audio_bytes:
            slug = scientific_name.replace(" ", "_").lower()
            if lang == "en":
                file_name = f"{slug}_audio_desc{file_extension}"
                species.audio_description.save(
                    file_name, ContentFile(audio_bytes), save=False
                )
                species.save(update_fields=["audio_description"])
            else:
                file_name = f"{slug}_audio_desc_{lang}{file_extension}"
                translation.audio_description.save(
                    file_name, ContentFile(audio_bytes), save=False
                )
                translation.save(update_fields=["audio_description", "updated_at"])
            logger.info(
                "Successfully generated %s audio description for %s (%s).",
                lang,
                scientific_name,
                file_extension,
            )
            return True
        else:
            logger.error(
                "Audio generation failed for species %s (%s). `generate_audio` returned None or empty.",
                scientific_name,
                lang,
            )
            return False

    except Exception as e:
        logger.error(
            "An error occurred while generating %s audio description for %s: %s",
            lang,
            scientific_name,
            e,
            exc_info=True,
        )
        return False
