"""Scraper for PAP.fr (Particulier à Particulier) apartment listings.

PAP serves server-rendered HTML for its search results, so plain
`requests` + `BeautifulSoup` is enough — no headless browser needed.

NOTE: PAP's markup changes periodically. The CSS selectors below reflect
the site's public search-results layout at time of writing; if PAP ships a
redesign, only the selectors in `_parse_listing_card` need updating.
"""

from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup, Tag

import config
from db import Listing
from scrapers import check_robots_allowed, fetch, polite_delay

logger = logging.getLogger(__name__)

SOURCE_NAME = "PAP"
BASE_URL = "https://www.pap.fr"
SEARCH_URL = (
    "https://www.pap.fr/annonce/vente-appartement-paris-{arr_code}g"
    "-{price_min}-{price_max}-euros"
)


def search() -> list[Listing]:
    """Search PAP for apartments matching `config` criteria, across all target arrondissements."""
    results: list[Listing] = []

    check_robots_allowed(BASE_URL, "/annonce/")

    for arr in config.TARGET_ARRONDISSEMENTS:
        arr_code = 75000 + arr
        url = SEARCH_URL.format(
            arr_code=arr_code,
            price_min=config.BUDGET_MIN_EUR,
            price_max=config.BUDGET_MAX_EUR,
        )
        logger.info("[%s] Fetching listings for arrondissement %s: %s", SOURCE_NAME, arr, url)

        html = fetch(url)
        polite_delay()

        if html is None:
            logger.error("[%s] Skipping arrondissement %s: request failed", SOURCE_NAME, arr)
            continue

        try:
            results.extend(_parse_search_page(html, arr))
        except Exception:
            logger.exception("[%s] Failed to parse listings for arrondissement %s", SOURCE_NAME, arr)
            continue

    logger.info("[%s] Found %d listing(s) total", SOURCE_NAME, len(results))
    return results


def _parse_search_page(html: str, arrondissement: int) -> list[Listing]:
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select("div.search-list-item, li.search-list-item-alt")

    listings: list[Listing] = []
    for card in cards:
        try:
            listing = _parse_listing_card(card, arrondissement)
        except Exception:
            logger.debug("[%s] Could not parse a listing card, skipping it", SOURCE_NAME, exc_info=True)
            continue
        if listing is not None:
            listings.append(listing)
    return listings


def _parse_listing_card(card: Tag, arrondissement: int) -> Listing | None:
    link = card.select_one("a[href]")
    if link is None:
        return None
    href = link.get("href", "")
    url = href if href.startswith("http") else f"{BASE_URL}{href}"

    title_el = card.select_one(".item-title, h3")
    title = title_el.get_text(strip=True) if title_el else "Appartement PAP"

    price_el = card.select_one(".item-price, .price")
    price = _extract_int(price_el.get_text() if price_el else "")

    surface_el = card.select_one(".item-tags, .item-description")
    surface = _extract_surface(surface_el.get_text() if surface_el else "")

    desc_el = card.select_one(".item-description, p")
    description = desc_el.get_text(strip=True) if desc_el else ""

    if price is None or surface is None:
        return None

    return Listing(
        url=url,
        title=title,
        price=price,
        surface_m2=surface,
        arrondissement=arrondissement,
        description=description[:300],
        source=SOURCE_NAME,
    )


def _extract_int(text: str) -> int | None:
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits else None


def _extract_surface(text: str) -> float | None:
    match = re.search(r"(\d+(?:[.,]\d+)?)\s*m", text)
    if not match:
        return None
    return float(match.group(1).replace(",", "."))
