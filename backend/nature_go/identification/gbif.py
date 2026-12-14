"""GBIF Backbone Taxonomy lookup helpers for insect & arthropod species."""

from dataclasses import dataclass
import logging
import typing as tp
import requests
from requests.adapters import HTTPAdapter

logger = logging.getLogger(__name__)

GBIF_SPECIES_MATCH_URL = 'https://api.gbif.org/v1/species/match'
GBIF_OCCURRENCE_COUNT_URL = 'https://api.gbif.org/v1/occurrence/count'
GBIF_USER_AGENT = 'NatureGO/1.0 (https://github.com/nature-go; wildlife field journal)'

ARTHROPODA_PHYLUM = 'Arthropoda'
MIN_MATCH_CONFIDENCE = 80

MATCH_STATUS_MATCHED = 'matched'
MATCH_STATUS_REJECTED = 'rejected'
MATCH_STATUS_UNAVAILABLE = 'unavailable'

REJECTED_GBIF_STATUSES = frozenset({'DOUBTFUL', 'MISAPPLIED'})


def _build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({'User-Agent': GBIF_USER_AGENT})
    adapter = HTTPAdapter(pool_connections=10, pool_maxsize=10)
    session.mount('https://', adapter)
    session.mount('http://', adapter)
    return session


_session = _build_session()


@dataclass(frozen=True)
class GbifMatchResult:
    """Typed result of a GBIF arthropod species match lookup."""

    match_status: str
    canonical_name: str = ''
    authorship: str = ''
    genus: str = ''
    family: str = ''
    gbif_id: str = ''
    status: str = ''
    is_synonym: bool = False
    confidence: int = 0
    reason: str = ''

    @property
    def is_matched(self) -> bool:
        return self.match_status == MATCH_STATUS_MATCHED

    @property
    def is_rejected(self) -> bool:
        return self.match_status == MATCH_STATUS_REJECTED

    @property
    def is_unavailable(self) -> bool:
        return self.match_status == MATCH_STATUS_UNAVAILABLE

    def __bool__(self) -> bool:
        return self.is_matched

    def __getitem__(self, key: str) -> tp.Any:
        if key == 'match_status':
            return self.match_status
        if not self.is_matched:
            raise KeyError(key)
        if key in {
            'canonical_name',
            'authorship',
            'genus',
            'family',
            'gbif_id',
            'status',
            'is_synonym',
            'confidence',
            'reason',
        }:
            return getattr(self, key)
        raise KeyError(key)

    def get(self, key: str, default: tp.Any = None) -> tp.Any:
        try:
            return self[key]
        except KeyError:
            return default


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
) -> GbifMatchResult:
    """Resolve and canonicalize an arthropod species name via the GBIF Backbone API.

    Accepts insects, arachnids, myriapods, and other terrestrial arthropods
    (phylum Arthropoda). Resolves synonyms (e.g. ``Inachis io`` -> ``Aglais io``)
    to their accepted canonical binomial name so duplicate Species entries are
    avoided and curated Field Guide posters match reliably.

    Returns a :class:`GbifMatchResult` whose ``match_status`` is one of:
    - ``'matched'``: confident arthropod species match with canonical metadata.
    - ``'rejected'``: affirmative GBIF rejection (non-arthropod, non-species rank,
      low confidence, ``DOUBTFUL``/``MISAPPLIED`` status, or no match).
    - ``'unavailable'``: GBIF could not be reached or returned an invalid payload.
    """
    cleaned = (scientific_name or '').strip()
    if not cleaned:
        return GbifMatchResult(match_status=MATCH_STATUS_REJECTED, reason='empty_name')

    try:
        response = _session.get(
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
        return GbifMatchResult(match_status=MATCH_STATUS_UNAVAILABLE, reason=str(exc))

    if not isinstance(data, dict):
        return GbifMatchResult(
            match_status=MATCH_STATUS_UNAVAILABLE,
            reason='invalid_response_type',
        )

    match_type = data.get('matchType')
    confidence = data.get('confidence', 0) or 0
    phylum = data.get('phylum')
    rank = (data.get('rank') or '').strip().upper()
    status = (data.get('status') or '').strip().upper()

    if match_type not in ('EXACT', 'FUZZY'):
        return GbifMatchResult(
            match_status=MATCH_STATUS_REJECTED,
            reason=f'match_type={match_type}',
        )
    if confidence < MIN_MATCH_CONFIDENCE:
        return GbifMatchResult(
            match_status=MATCH_STATUS_REJECTED,
            reason=f'confidence={confidence}',
        )
    if phylum != ARTHROPODA_PHYLUM:
        return GbifMatchResult(
            match_status=MATCH_STATUS_REJECTED,
            reason=f'phylum={phylum}',
        )
    if rank not in ('SPECIES', 'SUBSPECIES', 'VARIETY'):
        return GbifMatchResult(
            match_status=MATCH_STATUS_REJECTED,
            reason=f'rank={rank}',
        )
    if status in REJECTED_GBIF_STATUSES:
        return GbifMatchResult(
            match_status=MATCH_STATUS_REJECTED,
            reason=f'status={status}',
        )

    canonical_name = (data.get('species') or data.get('canonicalName') or '').strip()
    if not canonical_name or len(canonical_name.split()) < 2:
        return GbifMatchResult(
            match_status=MATCH_STATUS_REJECTED,
            reason='invalid_canonical_name',
        )

    gbif_key = data.get('speciesKey') or data.get('usageKey')
    gbif_id = str(gbif_key) if gbif_key else ''

    # Authorship is only accurate when GBIF matched an accepted species-rank name
    # whose canonicalName matches the species binomial (never attach a subspecies
    # or synonym's authorship onto the species binomial).
    authorship = ''
    raw_canonical = (data.get('canonicalName') or '').strip()
    if (
        status == 'ACCEPTED'
        and rank == 'SPECIES'
        and raw_canonical.lower() == canonical_name.lower()
    ):
        authorship = _extract_authorship(
            data.get('scientificName', ''),
            raw_canonical,
        )

    is_synonym = bool(data.get('synonym')) or 'SYNONYM' in status

    return GbifMatchResult(
        match_status=MATCH_STATUS_MATCHED,
        canonical_name=canonical_name,
        authorship=authorship,
        genus=(data.get('genus') or canonical_name.split()[0]).strip(),
        family=(data.get('family') or '').strip(),
        gbif_id=gbif_id,
        status=status,
        is_synonym=is_synonym,
        confidence=confidence,
    )


def get_occurrence_count(gbif_id: str, timeout: float = 3.0) -> tp.Optional[int]:
    """Fetch total GBIF occurrence count for a taxonKey, or ``None`` on failure."""
    if not gbif_id:
        return None
    try:
        response = _session.get(
            GBIF_OCCURRENCE_COUNT_URL,
            params={'taxonKey': gbif_id},
            timeout=timeout,
        )
        response.raise_for_status()
        return int(response.text.strip())
    except (requests.RequestException, ValueError) as exc:
        logger.debug('GBIF occurrence count failed for %r: %s', gbif_id, exc)
        return None
