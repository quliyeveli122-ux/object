"""Send the generated Excel file via Gmail SMTP.

Uses ``smtplib`` directly (instead of Django's mail backend) so the
behaviour is identical whether the call comes from a Celery task or
from a one-off management command, with no extra Django settings.
"""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path
from typing import Iterable

logger = logging.getLogger(__name__)

_SMTP_HOST = "smtp.gmail.com"
_SMTP_PORT = 465  # SSL


def send_report(
    *,
    attachment: Path,
    recipients: Iterable[str],
    gmail_user: str,
    gmail_app_password: str,
    from_name: str = "Bina.az Scraper",
    source_url: str = "",
    window_hours: int = 3,
    new_count: int = 0,
    parsed_count: int = 0,
) -> None:
    """Email the xlsx report to each recipient.

    Raises if SMTP authentication fails or no recipients are configured —
    we'd rather loudly break than silently skip the email.
    """
    to_list = [r for r in recipients if r]
    if not to_list:
        raise ValueError("EMAIL_RECIPIENTS is empty; nothing to send to.")
    if not gmail_user or not gmail_app_password:
        raise ValueError("GMAIL_USER and GMAIL_APP_PASSWORD must be set.")
    if not attachment.exists():
        raise FileNotFoundError(attachment)

    if new_count == 0:
        subject = f"bina.az — no new listings in the last {window_hours}h"
    else:
        subject = (
            f"bina.az — {new_count} new listing{'s' if new_count != 1 else ''} "
            f"in the last {window_hours}h"
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((from_name, gmail_user))
    msg["To"] = ", ".join(to_list)
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="bina-scraper.local")

    body_lines = ["Hi,", ""]
    if new_count == 0:
        body_lines.append(
            f"No new listings were posted in the last {window_hours} hours "
            f"(parsed {parsed_count} on page 1)."
        )
    else:
        body_lines.append(
            f"Attached: {new_count} new listing(s) posted in the last "
            f"{window_hours} hour(s), sorted by price ascending."
        )
        body_lines.append(
            f"(Parsed {parsed_count} cards on page 1; the rest were either "
            f"older than {window_hours}h or already reported.)"
        )
    if source_url:
        body_lines += ["", f"Source: {source_url}"]
    body_lines += ["", "— bina.az scraper bot"]

    msg.set_content("\n".join(body_lines))

    msg.add_attachment(
        attachment.read_bytes(),
        maintype="application",
        subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=attachment.name,
    )

    logger.info("Sending %s to %s via Gmail SMTP", attachment.name, to_list)
    with smtplib.SMTP_SSL(_SMTP_HOST, _SMTP_PORT, timeout=30) as smtp:
        smtp.login(gmail_user, gmail_app_password)
        smtp.send_message(msg)
    logger.info("Email sent.")
