"""Language negotiation helpers for EN / FR localization."""

from typing import Optional

SUPPORTED_LANGUAGES = ('en', 'fr')
DEFAULT_LANGUAGE = 'en'
LANGUAGE_CHOICES = [
    ('en', 'English'),
    ('fr', 'Français'),
]


def _extract_primary_subtag(token: str) -> str:
    cleaned = token.strip().lower()
    if not cleaned:
        return ''
    return cleaned.replace('_', '-').split('-', 1)[0]


def parse_supported_language(value: Optional[str]) -> Optional[str]:
    """Return the highest-priority supported language ('en' | 'fr') from a tag or
    Accept-Language header, or None if no supported language is present.
    """
    if not value or not isinstance(value, str):
        return None

    candidates: list[tuple[float, int, str]] = []
    for idx, raw_part in enumerate(value.split(',')):
        part = raw_part.strip()
        if not part:
            continue
        segments = [seg.strip() for seg in part.split(';')]
        tag = segments[0]
        q = 1.0
        for param in segments[1:]:
            if param.lower().startswith('q='):
                try:
                    q = float(param[2:].strip())
                except ValueError:
                    q = 0.0
                break
        if q <= 0.0:
            continue
        primary = _extract_primary_subtag(tag)
        if primary in SUPPORTED_LANGUAGES:
            candidates.append((q, idx, primary))

    if not candidates:
        return None

    candidates.sort(key=lambda item: (-item[0], item[1]))
    return candidates[0][2]


def normalize_language(value: Optional[str]) -> str:
    """Normalize any language tag or header into 'en' or 'fr' (defaulting to 'en')."""
    matched = parse_supported_language(value)
    return matched if matched is not None else DEFAULT_LANGUAGE


def get_user_language(user, default: str = DEFAULT_LANGUAGE) -> str:
    """Return a user's saved profile language preference, or default."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return normalize_language(default)
    try:
        profile = user.profile
    except Exception:
        return normalize_language(default)
    lang = getattr(profile, 'language', None)
    matched = parse_supported_language(lang)
    return matched if matched is not None else normalize_language(default)


def get_request_language(request) -> str:
    """Resolve the active language for an HTTP/DRF request.

    Priority:
      1. `?lang=` query parameter
      2. `Accept-Language` HTTP header
      3. Authenticated `request.user.profile.language`
      4. `'en'`
    """
    if request is None:
        return DEFAULT_LANGUAGE

    # 1. Explicit ?lang= query parameter
    query_params = getattr(request, 'query_params', None)
    if query_params is None:
        query_params = getattr(request, 'GET', None)
    if query_params is not None:
        raw_query_lang = query_params.get('lang')
        if raw_query_lang:
            matched = parse_supported_language(raw_query_lang)
            if matched is not None:
                return matched

    # 2. Accept-Language header
    accept_language = None
    headers = getattr(request, 'headers', None)
    if headers is not None:
        accept_language = headers.get('Accept-Language')
    if not accept_language:
        meta = getattr(request, 'META', None)
        if isinstance(meta, dict):
            accept_language = meta.get('HTTP_ACCEPT_LANGUAGE')
    if accept_language:
        matched = parse_supported_language(accept_language)
        if matched is not None:
            return matched

    # 3. Authenticated user's saved profile language
    user = getattr(request, 'user', None)
    if user is not None and getattr(user, 'is_authenticated', False):
        return get_user_language(user, default=DEFAULT_LANGUAGE)

    # 4. Default
    return DEFAULT_LANGUAGE
