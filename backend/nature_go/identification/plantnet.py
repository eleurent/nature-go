import contextlib
import json
import logging
import os
import typing as tp
import requests
from observation.models import Species, IdentificationCandidate, IdentificationResponse

logger = logging.getLogger(__name__)

PLANTNET_API_KEY = os.environ.get('PLANTNET_API_KEY', None)
MAX_PLANTNET_EXTRA_IMAGES = 4


def parse_plantnet(plantnet_response: dict) -> IdentificationResponse:
    candidates = []
    for result in (plantnet_response or {}).get('results', []):
        raw_species = result.get('species') or {}
        sci_name = (raw_species.get('scientificNameWithoutAuthor') or '').strip()
        if not sci_name:
            continue

        authorship = (raw_species.get('scientificNameAuthorship') or '').strip()
        common_names = [
            name for name in (raw_species.get('commonNames') or [])
            if isinstance(name, str) and name.strip()
        ]
        genus = ((raw_species.get('genus') or {}).get('scientificNameWithoutAuthor') or '').strip()
        family = ((raw_species.get('family') or {}).get('scientificNameWithoutAuthor') or '').strip()
        gbif_id = str((result.get('gbif') or {}).get('id') or '').strip()
        powo_id = str((result.get('powo') or {}).get('id') or '').strip()

        species, created = Species.objects.get_or_create(
            scientificNameWithoutAuthor=sci_name,
            defaults={
                'type': Species.PLANT_TYPE,
                'scientificNameAuthorship': authorship,
                'commonNames': common_names,
                'genus': genus,
                'family': family,
                'gbif_id': gbif_id,
                'powo_id': powo_id,
            },
        )
        if not created:
            if species.type != Species.PLANT_TYPE:
                logger.warning(
                    'Skipping PlantNet homonym %r (existing type=%s, expected=%s)',
                    sci_name,
                    species.type,
                    Species.PLANT_TYPE,
                )
                continue
            updated_fields = []
            if not species.commonNames and common_names:
                species.commonNames = common_names
                updated_fields.append('commonNames')
            if not species.scientificNameAuthorship and authorship:
                species.scientificNameAuthorship = authorship
                updated_fields.append('scientificNameAuthorship')
            if not species.genus and genus:
                species.genus = genus
                updated_fields.append('genus')
            if not species.family and family:
                species.family = family
                updated_fields.append('family')
            if not species.gbif_id and gbif_id:
                species.gbif_id = gbif_id
                updated_fields.append('gbif_id')
            if not species.powo_id and powo_id:
                species.powo_id = powo_id
                updated_fields.append('powo_id')
            if updated_fields:
                species.save(update_fields=updated_fields)

        candidates.append(IdentificationCandidate(species=species, confidence=result['score']))
    return IdentificationResponse(candidates=candidates)


def _map_plantnet_organ(organ: tp.Optional[str]) -> str:
    return 'auto' if organ in ('whole', 'auto', '', None) else organ


def plantnet_identify(
    image_path: str,
    organ: str,
    mock: bool = False,
    extra_images: tp.Optional[tp.Sequence[tp.Tuple[str, str]]] = None,
):
    """Identify a plant through the PlantNet API.

    Args:
        image_path (str): path to an image file
        organ (str): organ depicted in the image, in [leaf, flower, fruit, bark, auto, whole]
        mock (bool, optional): Mock API call, for testing. Defaults to False.
        extra_images (Sequence[Tuple[str, str]], optional): Up to 4 additional (image_path, organ) pairs.

    Returns:
        IdentificationResponse: PlantNet API identification candidates
    """
    if mock:
        return plantnet_identify_mock()
    url = 'https://my-api.plantnet.org/v2/identify/all'
    params = {
        'include-related-images': True,
        'lang': 'en',
        'api-key': PLANTNET_API_KEY
    }
    image_entries = [(image_path, _map_plantnet_organ(organ))]
    if extra_images:
        for extra_path, extra_organ in list(extra_images)[:MAX_PLANTNET_EXTRA_IMAGES]:
            if extra_path:
                image_entries.append((extra_path, _map_plantnet_organ(extra_organ)))

    data = {'organs': [entry_organ for _, entry_organ in image_entries]}
    try:
        with contextlib.ExitStack() as stack:
            files = [
                (
                    'images',
                    (os.path.basename(entry_path), stack.enter_context(open(entry_path, 'rb'))),
                )
                for entry_path, _ in image_entries
            ]
            response = requests.post(url, files=files, data=data, params=params, timeout=30)
        response.raise_for_status()
    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            # No result found, see https://my-api.plantnet.org/doc/faq#Rejection
            return IdentificationResponse(candidates=[])
        else:
            raise e

    data = response.json()
    return parse_plantnet(data)


def plantnet_identify_mock():
    mock_path = os.path.join(os.path.dirname(__file__), 'mock_plantnet_response.json')
    with open(mock_path, 'r', encoding='utf-8') as f:
        return parse_plantnet(json.load(f))
