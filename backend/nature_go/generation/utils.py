import logging
import requests
from bs4 import BeautifulSoup
import wikipedia

logger = logging.getLogger(__name__)

WIKIPEDIA_TIMEOUT = 10
WIKIPEDIA_HEADERS = {
    "User-Agent": "NatureGO/1.0 (https://nature-go.edouardleurent.com; educational nature field guide)"
}


def is_wikipedia_species_page(page) -> bool:
    try:
        response = requests.get(
            page.url,
            headers=WIKIPEDIA_HEADERS,
            timeout=WIKIPEDIA_TIMEOUT,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.warning("Failed to fetch Wikipedia page %s: %s", getattr(page, "url", ""), exc)
        return False
    soup = BeautifulSoup(response.text, "html.parser")
    side_panel = soup.find("table", {"class": "infobox"})
    return bool(side_panel and side_panel.find("a", string="Scientific classification"))


def get_wikipedia_species_page(common_name: str, scientific_name: str) -> str:
    queries: list[tuple[str, bool]] = []
    if scientific_name and scientific_name.strip():
        queries.append((scientific_name.strip(), False))
    if (
        common_name
        and common_name.strip()
        and common_name.strip().lower() != (scientific_name or "").strip().lower()
    ):
        queries.append((common_name.strip(), True))

    for query, auto_suggest in queries:
        try:
            page = wikipedia.page(query, auto_suggest=auto_suggest)
            if is_wikipedia_species_page(page):
                return page.content
        except (
            wikipedia.exceptions.PageError,
            wikipedia.exceptions.DisambiguationError,
            wikipedia.exceptions.RedirectError,
            wikipedia.exceptions.WikipediaException,
            requests.RequestException,
        ) as exc:
            logger.warning("Wikipedia lookup failed for %r: %s", query, exc)
            continue

    return ""
