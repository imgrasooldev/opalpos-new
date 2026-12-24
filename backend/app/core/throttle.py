"""Lockouts and rate limits for every way in (log-in, admin log-in and 2-step code, PIN, reset codes,
sign-up), counted in the database so all API workers share them.

Each try is counted BEFORE the password or code is checked, in one atomic statement. So many
requests sent at once cannot slip past the limit, and a success simply clears the count.
"""

import math
import time
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Request
from sqlalchemy import case, delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import AuthThrottle

MINUTE = 60
HOUR = 60 * MINUTE


@dataclass(frozen=True)
class Rule:
    """At most `tries` within `window` seconds; one more locks the key for `lock` seconds."""

    name: str
    tries: int
    window: int
    lock: int
    message: str = "Too many tries. Try again in {minutes} min."


# 5 wrong passwords in a row lock that account (or that login name) for 15 minutes.
LOGIN = Rule("login", 5, 15 * MINUTE, 15 * MINUTE, "Too many wrong passwords. Try again in {minutes} min.")
ADMIN_LOGIN = Rule("admin-login", 5, 15 * MINUTE, 15 * MINUTE, LOGIN.message)
ADMIN_CODE = Rule(
    "admin-code", 5, 15 * MINUTE, 15 * MINUTE, "Too many wrong codes. Try again in {minutes} min."
)
LOGIN_CODE = Rule("login-code", 5, 15 * MINUTE, 15 * MINUTE, ADMIN_CODE.message)
PIN = Rule("pin", 5, 15 * MINUTE, 15 * MINUTE, "Too many wrong PINs. Try again in {minutes} min.")
PIN_DAY = Rule("pin-day", 15, 24 * HOUR, 24 * HOUR, "Too many wrong PINs today. Log in with a password.")
RESET_CODE = Rule("reset-code", 5, HOUR, HOUR, "Too many wrong codes. Ask for a new code in {minutes} min.")
FORGOT = Rule("forgot", 3, HOUR, HOUR, "Too many reset emails. Try again in {minutes} min.")
# One address (IP) trying many accounts: password spraying, bots.
LOGIN_IP = Rule("login-ip", 60, 15 * MINUTE, 15 * MINUTE)
FORGOT_IP = Rule("forgot-ip", 10, HOUR, HOUR)
SIGNUP_IP = Rule("signup-ip", 10, HOUR, HOUR)
# Activation codes work without a log-in, so guessing them is slowed down hard.
ACTIVATE_IP = Rule("activate-ip", 10, HOUR, HOUR, ADMIN_CODE.message)

# Unlocking an address from a shop: enough for a shop that mistyped, no use for guessing codes.
UNLOCK_IP = Rule("unlock-ip", 3, HOUR, HOUR, "Too many resets. Try again in {minutes} min.")


def client_ip(request: Request) -> str:
    """The visitor's address (Caddy, then the web server, pass it on in X-Forwarded-For)."""
    return request.client.host if request.client else "unknown"


def _key(rule: Rule, subject: str) -> str:
    return f"{rule.name}:{subject.strip().lower()}"[:200]


def _locked(rule: Rule, until: int, now: int) -> AppError:
    minutes = max(1, math.ceil((until - now) / 60))
    return AppError(429, "locked", rule.message.format(minutes=minutes))


async def attempt(session: AsyncSession, rule: Rule, subject: str) -> None:
    """Count one try for `subject` (raises 429 when locked or over the limit). Commits at once."""
    now = int(time.time())
    key = _key(rule, subject)
    fresh = AuthThrottle.window_start <= now - rule.window
    insert = pg_insert if session.get_bind().dialect.name == "postgresql" else sqlite_insert
    statement = (
        insert(AuthThrottle)
        .values(key=key, hits=1, window_start=now, locked_until=None)
        .on_conflict_do_update(
            index_elements=[AuthThrottle.key],
            set_={
                "hits": case((fresh, 1), else_=AuthThrottle.hits + 1),
                "window_start": case((fresh, now), else_=AuthThrottle.window_start),
            },
        )
        .returning(AuthThrottle.hits, AuthThrottle.locked_until)
    )
    hits, locked_until = (await session.execute(statement)).one()
    if locked_until and locked_until > now:
        await session.commit()
        raise _locked(rule, locked_until, now)
    if hits > rule.tries:
        until = now + rule.lock
        await session.execute(
            update(AuthThrottle)
            .where(AuthThrottle.key == key)
            .values(hits=0, window_start=now, locked_until=until)
        )
        await session.commit()
        raise _locked(rule, until, now)
    await session.commit()


async def forgive(session: AsyncSession, rule: Rule, subject: str) -> None:
    """A success under a rule that counts for a long time: take back this one try, keep the wrong ones."""
    await session.execute(
        update(AuthThrottle)
        .where(AuthThrottle.key == _key(rule, subject), AuthThrottle.hits > 0)
        .values(hits=AuthThrottle.hits - 1)
    )


async def clear(session: AsyncSession, rule: Rule, subject: str) -> None:
    """A success: forget the earlier wrong tries (the caller commits)."""
    await session.execute(delete(AuthThrottle).where(AuthThrottle.key == _key(rule, subject)))


async def locked_until(session: AsyncSession, rule: Rule) -> dict[str, datetime]:
    """Everything `rule` keeps out right now, and until when."""
    prefix = f"{rule.name}:"
    rows = await session.execute(
        select(AuthThrottle.key, AuthThrottle.locked_until).where(
            AuthThrottle.key.startswith(prefix, autoescape=True), AuthThrottle.locked_until > int(time.time())
        )
    )
    return {key[len(prefix) :]: datetime.fromtimestamp(until, UTC) for key, until in rows if until}
