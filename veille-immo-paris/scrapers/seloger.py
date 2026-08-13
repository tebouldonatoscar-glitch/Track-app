"""Scraper for SeLoger apartment listings.

SeLoger's search-results page hydrates its listing cards via JavaScript, so
plain `requests` cannot see them. This module uses Playwright in headless
mode to render the page before parsing with BeautifulSoup.

If Playwright (or its browser binary) is not installed, `search()` logs a
clear error and returns an empty list rather than crashing the whole run —
the other sources continue independently, per the project spec.
"""

from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup, Tag

import config
from db import Listing
from scrapers import check_robots_allowed, polite_delay

logger = logging.getLogger(__name__)

SOURCE_NAME = "SeLoger"
BASE_URL = "https://www.seloger.com"
SEARCH_URL = (
    "https://www.seloger.com/list.htm?types=1&projects=2&natures=1,2"
    "&places=[{{cp:{postal_code}}}]&price={price_min}/{price_max}"
)


def search() -> list[Listing]:
    """Search SeLoger for apartments matching `config` criteria."""
    check_robots_allowed(BASE_URL, "/list.htm")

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
                    postal_code = config.ARRONDISSEMENT_POSTAL_CODES[arr]
                    url = SEARCH_URL.format(
                        postal_code=postal_code,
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
    cards = soup.select("[data-testid='sl.explore.card'], article.c-pa-list")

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

    title_el = card.select_one("[data-testid='sl.title'], h2")
    title = title_el.get_text(strip=True) if title_el else "Appartement SeLoger"

    price_el = card.select_one("[data-testid='sl.price'], .c-pa-price")
    price = _extract_int(price_el.get_text() if price_el else "")

    surface_el = card.select_one("[data-testid='sl.surface'], .c-pa-criterion")
    surface = _extract_surface(surface_el.get_text() if surface_el else card.get_text())

    desc_el = card.select_one("[data-testid='sl.description'], p")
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
