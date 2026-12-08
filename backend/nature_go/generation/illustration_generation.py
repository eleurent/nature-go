import logging
import typing as tp
import uuid
from django.core.files.base import ContentFile

from generation.prompts import illustration_prompt
from observation.models import Species

logger = logging.getLogger(__name__)


def generate_illustration(generate_image: tp.Callable, species: Species) -> bool:
    if species.illustration_transparent:
        return True
    common_name = species.commonNames[0] if species.commonNames else species.scientificNameWithoutAuthor
    scientific_name = species.scientificNameWithoutAuthor
    field_name = {Species.PLANT_TYPE: 'botanical', Species.BIRD_TYPE: 'ornithological'}[species.type]
    prompt_text = illustration_prompt.prompt_v6.format(
        common_name=common_name,
        scientific_name=scientific_name,
        field_name=field_name,
        type=species.type,
    )
    raw_bytes = generate_image(prompt_text)

    if raw_bytes:
        random_slug = uuid.uuid4().hex[:8]
        file_name = f"{scientific_name.replace(' ', '_')}_{random_slug}_illustration_transparent.png"
        species.illustration_transparent.save(file_name, ContentFile(raw_bytes), save=False)
        species.save()
        return True
    return False
