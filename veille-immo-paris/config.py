"""Central configuration for the Paris real-estate watch agent.

Every search criterion lives here so it can be tuned without touching the
scraping or business logic elsewhere in the project.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# --------------------------------------------------------------------------
# Search criteria
# --------------------------------------------------------------------------

#: Target arrondissements (Paris Centre by default). Edit this list to widen
#: or narrow the search. Values are the arrondissement number as an int.
TARGET_ARRONDISSEMENTS: list[int] = [1, 2, 3, 4]

#: Corresponding postal codes, derived from TARGET_ARRONDISSEMENTS but kept
#: as an explicit map since a handful of Paris arrondissements share
#: irregular postal code patterns in some listing sites.
ARRONDISSEMENT_POSTAL_CODES: dict[int, str] = {
    1: "75001",
    2: "75002",
    3: "75003",
    4: "75004",
    5: "75005",
    6: "75006",
    7: "75007",
    8: "75008",
    9: "75009",
    10: "75010",
    11: "75011",
    12: "75012",
    13: "75013",
    14: "75014",
    15: "75015",
    16: "75016",
    17: "75017",
    18: "75018",
    19: "75019",
    20: "75020",
}

#: Budget range in euros, inclusive.
BUDGET_MIN_EUR: int = 200_000
BUDGET_MAX_EUR: int = 400_000

#: Maximum acceptable price per square meter, in euros.
MAX_PRICE_PER_M2: int = 11_500

# --------------------------------------------------------------------------
# Digest selection
# --------------------------------------------------------------------------

#: Minimum / maximum number of listings included in a single digest email.
DIGEST_MIN_LISTINGS: int = 5
DIGEST_MAX_LISTINGS: int = 8

# --------------------------------------------------------------------------
# Scraping behaviour
# --------------------------------------------------------------------------

#: Realistic desktop browser User-Agent sent with every HTTP request.
USER_AGENT: str = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

#: Random delay range (seconds) applied between outbound HTTP requests.
REQUEST_DELAY_RANGE_SECONDS: tuple[float, float] = (1.0, 3.0)

#: HTTP request timeout, in seconds.
REQUEST_TIMEOUT_SECONDS: int = 15

#: Optional path to a specific Chromium binary for Playwright to launch
#: instead of the one it manages itself. Leave unset in normal use; this is
#: only useful when a pre-installed browser lives outside Playwright's
#: default cache (e.g. some CI/sandbox images).
CHROMIUM_EXECUTABLE_PATH: str | None = os.environ.get("PLAYWRIGHT_CHROMIUM_PATH") or None

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------

PROJECT_ROOT: Path = Path(__file__).resolve().parent
DB_PATH: Path = PROJECT_ROOT / "listings.db"
LOGS_DIR: Path = PROJECT_ROOT / "logs"

# --------------------------------------------------------------------------
# Email / SMTP (values are read from environment / .env by emailer.py)
# --------------------------------------------------------------------------

SMTP_HOST: str = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT: int = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USERNAME: str = os.environ.get("SMTP_USERNAME", "")
SMTP_PASSWORD: str = os.environ.get("SMTP_PASSWORD", "")
EMAIL_FROM: str = os.environ.get("EMAIL_FROM", SMTP_USERNAME)
EMAIL_TO: str = os.environ.get("EMAIL_TO", "")
