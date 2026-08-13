"""Scraper for Bien'ici apartment listings.

Bien'ici is a JavaScript single-page app: listing cards are rendered
client-side after the initial HTML load, so this module uses Playwright in
headless mode, mirroring `scrapers/seloger.py`.

If Playwright is unavailable, `search()` logs an error and returns an empty
list so the other sources keep working.
"""

from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup, Tag

import config
from db import Listing
from scrapers import check_robots_allowed, polite_delay

logger = logging.getLogger(__name__)

SOURCE_NAME = "Bien'ici"
BASE_URL = "https://www.bienici.com"
SEARCH_URL = (
    "https://www.bienici.com/recherche/achat/paris-{arr_code}"
    "?prix-min={price_min}&prix-max={price_max}&types=appartement"
)


def search() -> list[Listing]:
    """Search Bien'ici for apartments matching `config` criteria."""
    check_robots_allowed(BASE_URL, "/recherche/")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.error(
            "[%s] Playwright is not installed; skipping this source. "
            "Run 'pip install playwright && playwright install chromium' to enable it.",
            SOURCE_NAME,
        )
        return []

    results: list[Listing] = []

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True, executable_path=config.CHROMIUM_EXECUTABLE_PATH
            )
            try:
                page = browser.new_page(user_agent=config.USER_AGENT)
                for arr in config.TARGET_ARRONDISSEMENTS:
                    arr_code = 75000 + arr
                    url = SEARCH_URL.format(
                        arr_code=arr_code,
                        price_min=config.BUDGET_MIN_EUR,
                        price_max=config.BUDGET_MAX_EUR,
                    )
                    logger.info("[%s] Fetching listings for arrondissement %s: %s", SOURCE_NAME, arr, url)
                    try:
                        page.goto(url, timeout=config.REQUEST_TIMEOUT_SECONDS * 1000)
                        page.wait_for_load_state("networkidle", timeout=10_000)
                        html = page.content()
                    except Exception:
                        logger.exception("[%s] Failed to load page for arrondissement %s", SOURCE_NAME, arr)
                        continue
                    finally:
                        polite_delay()

                    try:
                        results.extend(_parse_search_page(html, arr))
                    except Exception:
                        logger.exception("[%s] Failed to parse listings for arrondissement %s", SOURCE_NAME, arr)
                        continue
            finally:
                browser.close()
    except Exception:
        logger.exception("[%s] Playwright session failed", SOURCE_NAME)
        return results

    logger.info("[%s] Found %d listing(s) total", SOURCE_NAME, len(results))
    return results


def _parse_search_page(html: str, arrondissement: int) -> list[Listing]:
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select("a.detailedSheetLink, div.ad-list-item")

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
    href = card.get("href") if card.name == "a" else None
    if href is None:
        link = card.select_one("a[href]")
        href = link.get("href") if link else None
    if not href:
        return None
    url = href if href.startswith("http") else f"{BASE_URL}{href}"

    title_el = card.select_one(".title, h2, h3")
    title = title_el.get_text(strip=True) if title_el else "Appartement Bien'ici"

    price_el = card.select_one(".price, .ad-price")
    price = _extract_int(price_el.get_text() if price_el else card.get_text())

    surface_el = card.select_one(".surface, .ad-description")
    surface = _extract_surface(surface_el.get_text() if surface_el else card.get_text())

    desc_el = card.select_one(".description, p")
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
