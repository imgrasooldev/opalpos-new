"""Emails to a shop owner about their account: welcome, set your password, paused, back on, reset code.

Written as plain text in the conventions of app/core/email_html.py (an indented link is a button,
"- Label: value" lines are a details card), so each one also gets the themed HTML look.
Passwords are never sent: a new owner gets their username and either chose the password
themselves or gets a one-time link to set it.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.auth.models import User
from app.modules.business.models import Business
from app.modules.business.stores import store_url
from app.modules.notifications.templates import render

SIGN_OFF = "Thanks,\nThe OpalPOS team"
HELP = "Questions? Open Help & support inside OpalPOS and our team will get back to you."


def _login_url(business: Business) -> str:
    store = store_url(business.slug) if business.slug else None
    return store or get_settings().app_url + "/login"


def _account(owner: User, business: Business) -> list[str]:
    """The "Your account" details card."""
    rows = ["Your account:", f"- Shop: {business.name}", f"- Username: {owner.username}"]
    if owner.email:
        rows.append(f"- Email: {owner.email}")
    store = store_url(business.slug) if business.slug else None
    if store:
        rows.append(f"- Store address: {store}")
    if business.trial_ends_at:
        rows.append(f"- Free trial ends: {business.trial_ends_at:%B %d, %Y}")
    if business.approved_at is None:
        rows.append("- Status: waiting for approval. We'll email you when your shop opens.")
    return rows


NEXT_STEPS = [
    "Get set up in 3 steps:",
    "  1. Add your products, or import them all at once from a CSV file.",
    "  2. Add your staff and give each person a 4-digit PIN.",
    "  3. Open a register and ring up your first sale.",
]


def _login_help(business: Business) -> str:
    store = store_url(business.slug) if business.slug else None
    where = "your store address above" if store else "the OpalPOS log-in page"
    return (
        f"Log in at {where} with your username or email. Your staff use the same address. "
        "Forgot your password? Reset it any time from the log-in page."
    )


async def welcome(session: AsyncSession, owner: User, business: Business) -> tuple[str, str]:
    """After a sign-up, or a shop a SaaS admin added with a first password."""
    return await render(
        session,
        "welcome",
        {
            "owner_name": owner.name,
            "shop_name": business.name,
            "login_url": _login_url(business),
            "account_details": "\n".join(_account(owner, business)),
            "next_steps": "\n".join(NEXT_STEPS),
            "login_help": _login_help(business),
        },
    )


async def invite(session: AsyncSession, owner: User, business: Business, token: str) -> tuple[str, str]:
    """A shop a SaaS admin added without a password: the owner sets it with a one-time link."""
    settings = get_settings()
    return await render(
        session,
        "invite",
        {
            "owner_name": owner.name,
            "shop_name": business.name,
            "set_password_url": f"{settings.app_url}/set-password?token={token}",
            "link_days": settings.invite_days,
            "account_details": "\n".join(_account(owner, business)),
            "next_steps": "\n".join(NEXT_STEPS),
        },
    )


async def approved(session: AsyncSession, owner: User, business: Business) -> tuple[str, str]:
    """A super admin let the shop in: it opens now, and so does its free trial."""
    return await render(
        session,
        "approved",
        {
            "owner_name": owner.name,
            "shop_name": business.name,
            "login_url": _login_url(business),
            "account_details": "\n".join(_account(owner, business)),
            "next_steps": "\n".join(NEXT_STEPS),
        },
    )


async def paused(session: AsyncSession, business: Business) -> tuple[str, str]:
    return await render(session, "paused", {"shop_name": business.name})


async def resumed(session: AsyncSession, business: Business) -> tuple[str, str]:
    return await render(session, "resumed", {"shop_name": business.name, "login_url": _login_url(business)})


async def reset_code(
    session: AsyncSession, code: str, link: str, minutes: int, admin: bool = False
) -> tuple[str, str]:
    """Forgot password: the 6-digit code, and a button that opens the reset page with it filled in."""
    return await render(
        session,
        "reset_code",
        {
            "product": "OpalPOS Admin" if admin else "OpalPOS",
            "code": code,
            "reset_url": link,
            "minutes": minutes,
        },
    )
