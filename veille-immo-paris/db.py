"""SQLite persistence: dedup store for listings already included in a digest.

The database only tracks listings that have actually been *sent* in an
email digest — the search step does not write here. This keeps the
"exclude already-seen" rule anchored to a single source of truth described
in the project spec: `sent_listings`.
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Listing:
    """A single apartment listing normalized across all scrapers."""

    url: str
    title: str
    price: int
    surface_m2: float
    arrondissement: int
    description: str
    source: str

    @property
    def price_per_m2(self) -> float:
        if self.surface_m2 <= 0:
            return float("inf")
        return self.price / self.surface_m2


def init_db(db_path: Path) -> None:
    """Create the `sent_listings` and `found_listings` tables if missing.

    `sent_listings` is the dedup ledger described in the project spec.
    `found_listings` is an additional store that lets `--search` (run daily)
    hand its results off to a later, separate `--digest` invocation (run
    every 3-4 days) without needing to re-scrape.
    """
    with _connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sent_listings (
                url TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                price INTEGER NOT NULL,
                surface_m2 REAL NOT NULL,
                arrondissement INTEGER NOT NULL,
                date_sent TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS found_listings (
                url TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                price INTEGER NOT NULL,
                surface_m2 REAL NOT NULL,
                arrondissement INTEGER NOT NULL,
                description TEXT NOT NULL,
                source TEXT NOT NULL,
                date_found TEXT NOT NULL
            )
            """
        )
        conn.commit()
    logger.info("Database ready at %s", db_path)


def save_found_listings(db_path: Path, listings: list[Listing]) -> None:
    """Upsert freshly scraped listings into `found_listings` (used by --search)."""
    if not listings:
        return
    now = datetime.now().isoformat(timespec="seconds")
    with _connect(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO found_listings
                (url, title, price, surface_m2, arrondissement, description, source, date_found)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                title=excluded.title,
                price=excluded.price,
                surface_m2=excluded.surface_m2,
                arrondissement=excluded.arrondissement,
                description=excluded.description,
                source=excluded.source
            """,
            [
                (
                    item.url,
                    item.title,
                    item.price,
                    item.surface_m2,
                    item.arrondissement,
                    item.description,
                    item.source,
                    now,
                )
                for item in listings
            ],
        )
        conn.commit()
    logger.info("Stored %d found listing(s)", len(listings))


def load_found_listings(db_path: Path) -> list[Listing]:
    """Return every listing accumulated by `--search` runs (used by --digest)."""
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT url, title, price, surface_m2, arrondissement, description, source
            FROM found_listings
            """
        ).fetchall()
    return [
        Listing(
            url=row[0],
            title=row[1],
            price=row[2],
            surface_m2=row[3],
            arrondissement=row[4],
            description=row[5],
            source=row[6],
        )
        for row in rows
    ]


def filter_unsent(db_path: Path, listings: list[Listing]) -> list[Listing]:
    """Return only the listings whose URL is not already in `sent_listings`."""
    if not listings:
        return []
    with _connect(db_path) as conn:
        rows = conn.execute("SELECT url FROM sent_listings").fetchall()
    already_sent = {row[0] for row in rows}
    return [item for item in listings if item.url not in already_sent]


def mark_as_sent(db_path: Path, listings: list[Listing]) -> None:
    """Insert the given listings into `sent_listings` after a successful send."""
    if not listings:
        return
    now = datetime.now().isoformat(timespec="seconds")
    with _connect(db_path) as conn:
        conn.executemany(
            """
            INSERT OR IGNORE INTO sent_listings
                (url, title, price, surface_m2, arrondissement, date_sent)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (item.url, item.title, item.price, item.surface_m2, item.arrondissement, now)
                for item in listings
            ],
        )
        conn.commit()
    logger.info("Recorded %d listing(s) as sent", len(listings))


@contextmanager
def _connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    try:
        yield conn
    finally:
        conn.close()
