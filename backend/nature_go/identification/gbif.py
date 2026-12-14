"""GBIF Backbone Taxonomy lookup helpers for insect & arthropod species."""

import logging
import typing as tp
import requests

logger = logging.getLogger(__name__)

GBIF_SPECIES_MATCH_URL = 'https://api.gbif.org/v1/species/match'
GBIF_OCCURRENCE_COUNT_URL = 'https://api.gbif.org/v1/occurrence/count'

ARTHROPODA_PHYLUM = 'Arthropoda'
MIN_MATCH_CONFIDENCE = 80


def _extract_authorship(scientific_name: str, canonical_name: str) -> str:
    """Extract taxonomic authorship suffix from a full GBIF scientificName."""
    if not scientific_name or not canonical_name:
        return ''
    if scientific_name.startswith(canonical_name):
        return scientific_name[len(canonical_name):].strip()
    return ''


def match_arthropod_species(
    scientific_name: str,
    timeout: float = 4.0,
) -> tp.Optional[dict]:
    """Resolve and canonicalize an arthropod species name via the GBIF Backbone API.

    Accepts insects, arachnids, myriapods, and other terrestrial arthropods
    (phylum Arthropoda). Resolves synonyms (e.g. ``Inachis io`` -> ``Aglais io``)
    to their accepted canonical binomial name so duplicate Species entries are
    avoided and curated Field Guide posters match reliably.

    Returns a dictionary with canonical metadata or ``None`` if GBIF is
    unreachable, times out, or does not confidently match an arthropod species.
    """
    cleaned = (scientific_name or '').strip()
    if not cleaned:
        return None

    try:
        response = requests.get(
            GBIF_SPECIES_MATCH_URL,
            params={
                'name': cleaned,
                'phylum': ARTHROPODA_PHYLUM,
                'strict': 'false',
            },
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.debug('GBIF species match failed for %r: %s', cleaned, exc)
        return None

    match_type = data.get('matchType')
    confidence = data.get('confidence', 0) or 0
    phylum = data.get('phylum')
    rank = data.get('rank')

    if match_type not in ('EXACT', 'FUZZY'):
        return None
    if confidence < MIN_MATCH_CONFIDENCE:
        return None
    if phylum != ARTHROPODA_PHYLUM:
        return None
    if rank not in ('SPECIES', 'SUBSPECIES', 'VARIETY'):
        return None

    canonical_name = (data.get('species') or data.get('canonicalName') or '').strip()
    if not canonical_name or len(canonical_name.split()) < 2:
        return None

    gbif_key = data.get('speciesKey') or data.get('usageKey')
    gbif_id = str(gbif_key) if gbif_key else ''

    # Authorship is only accurate on the returned scientificName when it matches
    # the accepted canonical species name (not when it is a synonym's full name).
    status = data.get('status', '')
    authorship = ''
    if status == 'ACCEPTED':
        authorship = _extract_authorship(
            data.get('scientificName', ''),
            data.get('canonicalName', ''),
        )

    return {
        'canonical_name': canonical_name,
        'authorship': authorship,
        'genus': (data.get('genus') or canonical_name.split()[0]).strip(),
        'family': (data.get('family') or '').strip(),
        'gbif_id': gbif_id,
        'status': status,
        'is_synonym': status == 'SYNONYM',
        'confidence': confidence,
    }


def get_occurrence_count(gbif_id: str, timeout: float = 3.0) -> tp.Optional[int]:
    """Fetch total GBIF occurrence count for a taxonKey, or ``None`` on failure."""
    if not gbif_id:
        return None
    try:
        response = requests.get(
            GBIF_OCCURRENCE_COUNT_URL,
            params={'taxonKey': gbif_id},
            timeout=timeout,
        )
        response.raise_for_status()
        return int(response.text.strip())
    except (requests.RequestException, ValueError) as exc:
        logger.debug('GBIF occurrence count failed for %r: %s', gbif_id, exc)
        return None
