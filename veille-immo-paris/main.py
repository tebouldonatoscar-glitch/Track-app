"""CLI entry point for the Paris real-estate watch agent.

Usage:
    python main.py --search   # daily: scrape all sources, store results
    python main.py --digest   # every 3-4 days: pick best new listings, email them
"""

from __future__ import annotations

import argparse
import logging
import logging.handlers
from pathlib import Path

import config
from db import Listing, filter_unsent, init_db, load_found_listings, mark_as_sent, save_found_listings
from emailer import send_digest
from scrapers import bienici, pap, seloger

logger = logging.getLogger(__name__)

#: Each entry is (source_name, search_function). A failure in one source
#: must never stop the others from running.
SCRAPERS = [
    ("SeLoger", seloger.search),
    ("PAP", pap.search),
    ("Bien'ici", bienici.search),
]


def setup_logging(log_file_name: str) -> None:
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = config.LOGS_DIR / log_file_name

    handlers: list[logging.Handler] = [
        logging.StreamHandler(),
        logging.handlers.RotatingFileHandler(log_path, maxBytes=2_000_000, backupCount=3, encoding="utf-8"),
    ]
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
    )


def run_search() -> list[Listing]:
    """Scrape every source, apply the selection criteria, and persist matches."""
    all_listings: list[Listing] = []

    for source_name, search_fn in SCRAPERS:
        try:
            listings = search_fn()
            all_listings.extend(listings)
        except Exception:
            logger.exception("[%s] Unhandled error during search; other sources continue", source_name)

    matching = [item for item in all_listings if _matches_criteria(item)]
    logger.info(
        "Search complete: %d listing(s) scraped, %d match the criteria",
        len(all_listings),
        len(matching),
    )

    save_found_listings(config.DB_PATH, matching)
    return matching


def run_digest() -> None:
    """Build and send the email digest from listings accumulated since the last send."""
    candidates = load_found_listings(config.DB_PATH)
    candidates = [item for item in candidates if _matches_criteria(item)]

    unsent = filter_unsent(config.DB_PATH, candidates)
    if not unsent:
        logger.info("Aucune nouvelle annonce.")
        return

    unsent.sort(key=lambda item: item.price_per_m2)
    selection = unsent[: config.DIGEST_MAX_LISTINGS]

    if len(selection) < config.DIGEST_MIN_LISTINGS:
        logger.info(
            "Only %d new listing(s) available (below the target minimum of %d); sending them anyway.",
            len(selection),
            config.DIGEST_MIN_LISTINGS,
        )

    if send_digest(selection):
        mark_as_sent(config.DB_PATH, selection)
    else:
        logger.error("Digest email was not sent; listings were not marked as sent so they'll retry next time.")


def _matches_criteria(item: Listing) -> bool:
    return (
        item.arrondissement in config.TARGET_ARRONDISSEMENTS
        and config.BUDGET_MIN_EUR <= item.price <= config.BUDGET_MAX_EUR
        and item.price_per_m2 <= config.MAX_PRICE_PER_M2
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Veille immobilière Paris")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--search", action="store_true", help="Scrape sources and store matching listings")
    mode.add_argument("--digest", action="store_true", help="Send the email digest of new listings")
    args = parser.parse_args()

    setup_logging("search.log" if args.search else "digest.log")
    init_db(config.DB_PATH)

    if args.search:
        run_search()
    else:
        run_digest()


if __name__ == "__main__":
    main()
