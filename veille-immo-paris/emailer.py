"""HTML digest construction and delivery via SMTP."""

from __future__ import annotations

import logging
import smtplib
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape

import config
from db import Listing

logger = logging.getLogger(__name__)


def _fmt_eur(amount: int | float) -> str:
    """Format a euro amount with French-style space thousand separators."""
    return f"{amount:,.0f}".replace(",", " ")


def build_digest_html(listings: list[Listing]) -> str:
    """Render the listings into a simple, self-contained HTML email body."""
    cards = "\n".join(_render_card(item) for item in listings)
    today = date.today().strftime("%d/%m/%Y")
    return f"""\
<!DOCTYPE html>
<html lang="fr">
<head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background-color:#f4f4f5;font-family:Arial,Helvetica,sans-serif;">
  <div style="max-width:640px;margin:0 auto;padding:24px 16px;">
    <h1 style="font-size:20px;color:#18181b;margin-bottom:4px;">Veille immobilière Paris</h1>
    <p style="color:#52525b;margin-top:0;margin-bottom:24px;">{today} — {len(listings)} nouvelle(s) annonce(s)</p>
    {cards}
    <p style="color:#a1a1aa;font-size:12px;margin-top:32px;">
      Critères : {'/'.join(f"{a}e" for a in config.TARGET_ARRONDISSEMENTS)} arrondissement(s),
      {_fmt_eur(config.BUDGET_MIN_EUR)}€ - {_fmt_eur(config.BUDGET_MAX_EUR)}€,
      max {_fmt_eur(config.MAX_PRICE_PER_M2)}€/m².
    </p>
  </div>
</body>
</html>
"""


def _render_card(item: Listing) -> str:
    price_per_m2 = round(item.price_per_m2)
    return f"""\
    <div style="background:#ffffff;border:1px solid #e4e4e7;border-radius:8px;padding:16px;margin-bottom:16px;">
      <h2 style="font-size:16px;color:#18181b;margin:0 0 8px 0;">{escape(item.title)}</h2>
      <p style="margin:0 0 8px 0;color:#3f3f46;font-size:14px;">
        <strong>{_fmt_eur(item.price)} €</strong> · {item.surface_m2:g} m² · {_fmt_eur(price_per_m2)} €/m² ·
        {item.arrondissement}e arrondissement · <em>{escape(item.source)}</em>
      </p>
      <p style="margin:0 0 12px 0;color:#71717a;font-size:13px;">{escape(item.description)}</p>
      <a href="{escape(item.url)}" style="display:inline-block;background:#18181b;color:#ffffff;
         text-decoration:none;padding:8px 14px;border-radius:6px;font-size:13px;">
        Voir l'annonce
      </a>
    </div>
"""


def send_digest(listings: list[Listing]) -> bool:
    """Send the digest email over SMTP. Returns True on success, False otherwise."""
    if not config.SMTP_USERNAME or not config.SMTP_PASSWORD or not config.EMAIL_TO:
        logger.error(
            "Missing SMTP credentials or recipient in .env (SMTP_USERNAME/SMTP_PASSWORD/EMAIL_TO). "
            "See .env.example."
        )
        return False

    today = date.today().strftime("%d/%m/%Y")
    message = MIMEMultipart("alternative")
    message["Subject"] = f"Veille immobilière Paris — {today}"
    message["From"] = config.EMAIL_FROM
    message["To"] = config.EMAIL_TO
    message.attach(MIMEText(build_digest_html(listings), "html", "utf-8"))

    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=config.REQUEST_TIMEOUT_SECONDS) as server:
            server.starttls()
            server.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            server.sendmail(config.EMAIL_FROM, [config.EMAIL_TO], message.as_string())
    except smtplib.SMTPException as exc:
        logger.error("Failed to send digest email: %s", exc)
        return False
    except OSError as exc:
        logger.error("Network error while sending digest email: %s", exc)
        return False

    logger.info("Digest email sent to %s (%d listing(s))", config.EMAIL_TO, len(listings))
    return True
