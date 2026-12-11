"""Email over SMTP: plain text plus the themed HTML version (app/core/email_html.py). Without SMTP settings (local, tests) the email is only logged.

Every attempt is written to the email log (SaaS admin > Emails): sent, failed or not sent.
"""

import asyncio
import smtplib
from email.message import EmailMessage
from typing import Literal

import structlog

from app.core import email_html
from app.core.config import get_settings

log = structlog.get_logger()

EmailStatus = Literal["sent", "failed", "not_sent"]


def is_configured() -> bool:
    return bool(get_settings().smtp_host)


def _send(to: str, subject: str, body: str) -> bool:
    """False when there are no SMTP settings (nothing was sent)."""
    settings = get_settings()
    if not settings.smtp_host:
        if settings.is_production:
            log.warning("email.not_configured", to=to, subject=subject)
        else:
            log.info("email.logged_only", to=to, subject=subject, body=body)
        return False
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to
    message["Subject"] = " ".join(subject.split())  # no line breaks: they would add headers
    message.set_content(body)
    message.add_alternative(email_html.render(subject, body), subtype="html")
    # Port 465 is SSL from the start; other ports (587) upgrade with STARTTLS.
    smtp_class = smtplib.SMTP_SSL if settings.smtp_port == 465 else smtplib.SMTP
    with smtp_class(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        if settings.smtp_starttls and settings.smtp_port != 465:
            smtp.starttls()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(message)
    return True


async def _record(to: str, subject: str, status: EmailStatus, error: str | None) -> None:
    from app.core.database import SessionLocal
    from app.modules.monitoring.models import EmailLog

    try:
        async with SessionLocal() as session:
            session.add(EmailLog(to=to[:255], subject=subject[:255], status=status, error=error))
            await session.commit()
    except Exception as exc:  # the log must never break sending
        log.error("email.log_failed", error=str(exc))


async def send_email(to: str, subject: str, body: str) -> EmailStatus:
    """Send without blocking the event loop. Errors are logged, never shown to the user."""
    status: EmailStatus = "sent"
    error = None
    try:
        if await asyncio.to_thread(_send, to, subject, body) is False:
            status = "not_sent"
    except (OSError, smtplib.SMTPException) as exc:
        log.error("email.failed", to=to, subject=subject, error=str(exc))
        status, error = "failed", (str(exc) or type(exc).__name__)[:500]
    await _record(to, subject, status, error)
    return status
