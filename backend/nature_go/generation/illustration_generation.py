import logging
import os
import threading
import typing as tp
import uuid
from django.core.files.base import ContentFile

from generation.prompts import illustration_prompt
from observation.models import Observation, Species, UserSpeciesIllustration

logger = logging.getLogger(__name__)

_USER_ILLUSTRATION_LOCKS_GUARD = threading.Lock()
_USER_ILLUSTRATION_LOCKS: dict[tuple[int, int], threading.Lock] = {}


def _get_user_illustration_lock(user_id: int, species_id: int) -> threading.Lock:
    key = (user_id, species_id)
    with _USER_ILLUSTRATION_LOCKS_GUARD:
        lock = _USER_ILLUSTRATION_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _USER_ILLUSTRATION_LOCKS[key] = lock
        return lock


def _species_prompt_context(species: Species) -> dict[str, str]:
    common_name = species.commonNames[0] if species.commonNames else species.scientificNameWithoutAuthor
    scientific_name = species.scientificNameWithoutAuthor
    field_name = {
        Species.PLANT_TYPE: 'botanical',
        Species.BIRD_TYPE: 'ornithological',
        Species.INSECT_TYPE: 'entomological',
    }[species.type]
    return {
        'common_name': common_name,
        'scientific_name': scientific_name,
        'field_name': field_name,
        'type': species.type,
    }


def generate_illustration(generate_image: tp.Callable, species: Species) -> bool:
    if species.illustration_transparent:
        return True
    ctx = _species_prompt_context(species)
    prompt_text = illustration_prompt.prompt_v6.format(**ctx)
    raw_bytes = generate_image(prompt_text)

    if raw_bytes:
        random_slug = uuid.uuid4().hex[:8]
        file_name = f"{ctx['scientific_name'].replace(' ', '_')}_{random_slug}_illustration_transparent.png"
        species.illustration_transparent.save(file_name, ContentFile(raw_bytes), save=False)
        species.save()
        return True
    return False


def generate_user_illustration(
    generate_image: tp.Callable,
    user,
    species: Species,
    observation: Observation | None = None,
    force: bool = False,
) -> UserSpeciesIllustration | None:
    """Generate (or regenerate) a per-user illustration anchored on an observation photo."""
    lock = _get_user_illustration_lock(user.id, species.id)
    with lock:
        existing = UserSpeciesIllustration.objects.filter(user=user, species=species).first()

        if observation is None:
            if existing and bool(existing.illustration) and not force:
                return existing
            observation = (
                Observation.objects.filter(user=user, species=species)
                .exclude(image='')
                .order_by('datetime', 'id')
                .first()
            )
            if observation is None:
                logger.warning(
                    "No observation with image found for user %s and species %s",
                    user.id,
                    species.id,
                )
                return None
        else:
            if observation.user_id != user.id or observation.species_id != species.id:
                raise ValueError("Observation does not match user and species.")
            if (
                existing
                and bool(existing.illustration)
                and not force
                and existing.source_observation_id == observation.id
            ):
                return existing

        if not observation.image:
            logger.warning("Observation %s has no image attached.", observation.id)
            return None

        try:
            image_path = observation.image.path
        except (ValueError, NotImplementedError):
            logger.warning("Observation %s image path is unavailable.", observation.id)
            return None

        if not os.path.exists(image_path):
            logger.warning("Observation %s image file does not exist at %s", observation.id, image_path)
            return None

        ctx = _species_prompt_context(species)
        prompt_text = illustration_prompt.user_anchored_prompt_v3.format(**ctx)
        raw_bytes = generate_image(prompt_text, reference_image_path=image_path)

        if not raw_bytes:
            return None

        if existing is None:
            user_illustration = UserSpeciesIllustration(
                user=user,
                species=species,
                source_observation=observation,
            )
            old_file_name = None
        else:
            user_illustration = existing
            old_file_name = existing.illustration.name if existing.illustration else None
            user_illustration.source_observation = observation

        random_slug = uuid.uuid4().hex[:8]
        safe_name = ctx['scientific_name'].replace(' ', '_')
        file_name = f"user_{user.id}_{safe_name}_{random_slug}_illustration.png"
        user_illustration.illustration.save(file_name, ContentFile(raw_bytes), save=False)
        user_illustration.save()

        if old_file_name and old_file_name != user_illustration.illustration.name:
            try:
                user_illustration.illustration.storage.delete(old_file_name)
            except Exception as e:
                logger.warning("Failed to clean up old user illustration %s: %s", old_file_name, e)

        return user_illustration
