"""Plain-text email over SMTP. Without SMTP settings (local, tests) the email is only logged."""

import asyncio
import smtplib
from email.message import EmailMessage

import structlog

from app.core.config import get_settings

log = structlog.get_logger()


def _send(to: str, subject: str, body: str) -> None:
    settings = get_settings()
    if not settings.smtp_host:
        if settings.is_production:
            log.warning("email.not_configured", to=to, subject=subject)
        else:
            log.info("email.logged_only", to=to, subject=subject, body=body)
        return
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(message)


async def send_email(to: str, subject: str, body: str) -> None:
    """Send without blocking the event loop. Errors are logged, never shown to the user."""
    try:
        await asyncio.to_thread(_send, to, subject, body)
    except (OSError, smtplib.SMTPException) as exc:
        log.error("email.failed", to=to, subject=subject, error=str(exc))
