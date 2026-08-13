"""Site-specific scrapers.

Each module exposes a single `search() -> list[Listing]` function and is
responsible for its own error handling: a failure in one scraper must never
prevent the others from running (enforced by callers wrapping each call in
try/except, see `main.py`).
"""

from __future__ import annotations

import logging
import random
import time
from urllib import robotparser
from urllib.parse import urlparse

import requests

import config

logger = logging.getLogger(__name__)


def polite_delay() -> None:
    """Sleep a random duration within `config.REQUEST_DELAY_RANGE_SECONDS`."""
    time.sleep(random.uniform(*config.REQUEST_DELAY_RANGE_SECONDS))


def fetch(url: str, session: requests.Session | None = None) -> str | None:
    """GET a URL with a realistic User-Agent, returning the body or None on failure."""
    http = session or requests
    headers = {
        "User-Agent": config.USER_AGENT,
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    try:
        response = http.get(url, headers=headers, timeout=config.REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        return response.text
    except requests.RequestException as exc:
        logger.error("HTTP request failed for %s: %s", url, exc)
        return None


def check_robots_allowed(base_url: str, target_path: str) -> bool:
    """Check robots.txt for `base_url` and log a warning if scraping isn't allowed.

    Never raises and never blocks execution: this only informs the operator.
    The final decision to scrape stays with the user, per the project spec.
    """
    parsed = urlparse(base_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    parser = robotparser.RobotFileParser()
    try:
        parser.set_url(robots_url)
        parser.read()
    except Exception as exc:  # noqa: BLE001 - robots.txt fetch must never break the run
        logger.warning("Could not fetch/parse robots.txt at %s: %s", robots_url, exc)
        return True

    allowed = parser.can_fetch(config.USER_AGENT, target_path)
    if not allowed:
        logger.warning(
            "robots.txt at %s disallows scraping %s for this User-Agent. "
            "Proceeding is left to the operator's judgement.",
            robots_url,
            target_path,
        )
    return allowed
