"""SMS through Twilio (only for platform alerts and tests for now). Without settings: only logged.

Every attempt is written to sms_logs (Admin → Emails → SMS). Numbers are US by default:
"(202) 555-0101" becomes +12025550101.
"""

import asyncio
import base64
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Literal

import structlog

from app.core.config import get_settings

log = structlog.get_logger()
SmsStatus = Literal["sent", "failed", "not_sent"]
E164 = re.compile(r"^\+[1-9]\d{7,14}$")


def is_configured() -> bool:
    s = get_settings()
    return bool(s.twilio_account_sid and s.twilio_auth_token and s.sms_from)


def normalize(phone: str) -> str | None:
    """+E.164, or a 10-digit US number. None when it isn't a phone number."""
    text = phone.strip()
    digits = re.sub(r"\D", "", text)
    if text.startswith("+"):
        candidate = "+" + digits
    elif len(digits) == 10:
        candidate = "+1" + digits
    elif len(digits) == 11 and digits.startswith("1"):
        candidate = "+" + digits
    else:
        return None
    return candidate if E164.match(candidate) else None


def _send(to: str, body: str) -> bool:
    s = get_settings()
    if not is_configured():
        log.info("sms.logged_only", to=to, body=body)
        return False
    fields = {"To": to, "Body": body}
    fields["MessagingServiceSid" if s.sms_from.startswith("MG") else "From"] = s.sms_from
    request = urllib.request.Request(
        f"https://api.twilio.com/2010-04-01/Accounts/{s.twilio_account_sid}/Messages.json",
        data=urllib.parse.urlencode(fields).encode(),
        headers={
            "Authorization": "Basic "
            + base64.b64encode(f"{s.twilio_account_sid}:{s.twilio_auth_token}".encode()).decode()
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=15):  # noqa: S310 (fixed https address)
            return True
    except urllib.error.HTTPError as exc:
        try:
            message = json.loads(exc.read()).get("message") or str(exc)
        except ValueError:
            message = str(exc)
        raise OSError(f"Twilio {exc.code}: {message}") from exc


async def send_sms(to: str, body: str) -> SmsStatus:
    """Send without blocking. Errors are logged and recorded, never raised."""
    number = normalize(to) or to
    text = body[:320]
    status: SmsStatus = "sent"
    error = None
    try:
        if await asyncio.to_thread(_send, number, text) is False:
            status = "not_sent"
    except OSError as exc:
        log.error("sms.failed", to=number, error=str(exc))
        status, error = "failed", str(exc)[:500]
    await _record(number, text, status, error)
    return status


async def _record(to: str, body: str, status: SmsStatus, error: str | None) -> None:
    from app.core.database import SessionLocal
    from app.modules.notifications.models import SmsLog

    try:
        async with SessionLocal() as session:
            session.add(SmsLog(to=to[:20], body=body, status=status, error=error))
            await session.commit()
    except Exception as exc:  # the log must never break sending
        log.error("sms.log_failed", error=str(exc))
