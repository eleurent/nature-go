import logging
import threading
import requests
from bs4 import BeautifulSoup
import wikipedia

from nature_go.i18n import normalize_language

logger = logging.getLogger(__name__)

WIKIPEDIA_TIMEOUT = 10
WIKIPEDIA_HEADERS = {
    "User-Agent": "NatureGO/1.0 (https://nature-go.edouardleurent.com; educational nature field guide)"
}

_wikipedia_lang_lock = threading.Lock()

_FR_TAXONOMY_MARKERS = (
    "classification",
    "règne",
    "espèce",
    "nom binominal",
    "taxobox",
    "embranchement",
    "classe",
    "ordre",
    "famille",
    "genre",
)


def is_wikipedia_species_page(page, language: str = "en") -> bool:
    url = getattr(page, "url", "") or ""
    try:
        response = requests.get(
            url,
            headers=WIKIPEDIA_HEADERS,
            timeout=WIKIPEDIA_TIMEOUT,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.warning("Failed to fetch Wikipedia page %s: %s", url, exc)
        return False

    soup = BeautifulSoup(response.text, "html.parser")
    is_fr = normalize_language(language) == "fr" or "fr.wikipedia.org" in url.lower()

    if is_fr:
        candidates = soup.find_all(
            ["table", "div"],
            class_=lambda c: bool(
                c
                and any(
                    tok in (" ".join(c) if isinstance(c, list) else str(c)).lower()
                    for tok in ("infobox", "taxobox")
                )
            ),
        )
        for panel in candidates:
            panel_text = panel.get_text(" ", strip=True).lower()
            if any(marker in panel_text for marker in _FR_TAXONOMY_MARKERS):
                return True
        # Fall back to checking English marker in case of mixed/mocked HTML
        side_panel = soup.find("table", {"class": "infobox"})
        return bool(side_panel and side_panel.find("a", string="Scientific classification"))

    side_panel = soup.find("table", {"class": "infobox"})
    return bool(side_panel and side_panel.find("a", string="Scientific classification"))


def _lookup_wikipedia_for_lang(
    queries: list[tuple[str, bool]],
    lang: str,
) -> str:
    for query, auto_suggest in queries:
        try:
            page = wikipedia.page(query, auto_suggest=auto_suggest)
            if is_wikipedia_species_page(page, language=lang):
                return page.content
        except (
            wikipedia.exceptions.PageError,
            wikipedia.exceptions.DisambiguationError,
            wikipedia.exceptions.RedirectError,
            wikipedia.exceptions.WikipediaException,
            requests.RequestException,
        ) as exc:
            logger.warning("Wikipedia (%s) lookup failed for %r: %s", lang, query, exc)
            continue
    return ""


def get_wikipedia_species_page(
    common_name: str,
    scientific_name: str,
    language: str = "en",
) -> str:
    queries: list[tuple[str, bool]] = []
    if scientific_name and scientific_name.strip():
        queries.append((scientific_name.strip(), False))
    if (
        common_name
        and common_name.strip()
        and common_name.strip().lower() != (scientific_name or "").strip().lower()
    ):
        queries.append((common_name.strip(), True))

    if not queries:
        return ""

    target_lang = normalize_language(language)
    lang_sequence = ["fr", "en"] if target_lang == "fr" else ["en"]

    with _wikipedia_lang_lock:
        try:
            for try_lang in lang_sequence:
                if target_lang != "en" or try_lang != "en":
                    wikipedia.set_lang(try_lang)
                content = _lookup_wikipedia_for_lang(queries, try_lang)
                if content:
                    return content
        finally:
            if target_lang != "en":
                wikipedia.set_lang("en")

    return ""
