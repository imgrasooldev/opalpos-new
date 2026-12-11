"""Emails to a shop owner about their account: welcome, set your password, paused, back on.

Plain text, like every OpalPOS email. Passwords are never sent: a new owner gets either their own
username (they chose the password) or a one-time link to set it.
"""

from datetime import datetime

from app.core.config import get_settings
from app.modules.auth.models import User
from app.modules.business.models import Business
from app.modules.business.stores import store_url

SIGN_OFF = "Thanks,\nThe OpalPOS team"


def _login_lines(owner: User, business: Business) -> list[str]:
    app = get_settings().app_url
    store = store_url(business.slug) if business.slug else None
    lines = [
        "How to log in:",
        f"  1. Open {store or app + '/login'}",
        f"  2. Username: {owner.username}",
    ]
    if owner.email:
        lines.append(f"     (you can also use your email, {owner.email})")
    lines.append("  3. Enter your password and press Log in.")
    if store:
        lines += [
            "",
            f"Your store's own web address: {store}",
            "Staff log in there, and it's the address to open on the shop's register device.",
        ]
    lines += [
        "",
        f'Forgot your password? Use "Forgot password?" on the log-in page, or {app}/forgot-password',
    ]
    return lines


def _trial_line(business: Business) -> list[str]:
    ends: datetime | None = business.trial_ends_at
    if ends is None:
        return []
    return [
        "",
        f"Your free trial runs until {ends:%B %d, %Y}. Choose a plan any time in Settings > Plan & billing.",
    ]


GETTING_STARTED = [
    "",
    "Getting started:",
    "  1. Items: add your products, or import them from a CSV file.",
    "  2. Users: add your staff and give each one a 4-digit PIN.",
    "  3. Registers: open a register and ring up your first sale.",
    "",
    "Questions? Open Support inside OpalPOS and we'll answer there.",
]


def welcome(owner: User, business: Business) -> tuple[str, str]:
    """After a sign-up, or a shop a SaaS admin added with a first password."""
    body = [
        f"Hi {owner.name},",
        "",
        f'Welcome to OpalPOS! Your shop "{business.name}" is ready.',
        "",
        *_login_lines(owner, business),
        *_trial_line(business),
        *GETTING_STARTED,
        "",
        SIGN_OFF,
    ]
    return f"Welcome to OpalPOS, {business.name} is ready", "\n".join(body)


def invite(owner: User, business: Business, token: str) -> tuple[str, str]:
    """A shop a SaaS admin added without a password: the owner sets it with a one-time link."""
    settings = get_settings()
    link = f"{settings.app_url}/set-password?token={token}"
    body = [
        f"Hi {owner.name},",
        "",
        f'The OpalPOS team set up your shop "{business.name}". Set your password to start:',
        "",
        f"  {link}",
        "",
        f"The link works once, for {settings.invite_days} days. If it has expired, use "
        f'"Forgot password?" on the log-in page with your username or email.',
        "",
        *_login_lines(owner, business),
        *_trial_line(business),
        *GETTING_STARTED,
        "",
        SIGN_OFF,
    ]
    return f"Set your password for OpalPOS ({business.name})", "\n".join(body)


def paused(business: Business) -> tuple[str, str]:
    body = [
        "Hello,",
        "",
        f'Your OpalPOS shop "{business.name}" has been paused by the OpalPOS team. '
        "Nobody can log in or make sales until it is turned back on. Your data is safe.",
        "",
        "If you think this is a mistake, reply to your OpalPOS contact or email our support team.",
        "",
        SIGN_OFF,
    ]
    return f"Your OpalPOS shop {business.name} is paused", "\n".join(body)


def resumed(business: Business) -> tuple[str, str]:
    app = get_settings().app_url
    store = store_url(business.slug) if business.slug else None
    body = [
        "Hello,",
        "",
        f'Good news: your OpalPOS shop "{business.name}" is turned back on. '
        f"You and your staff can log in again at {store or app + '/login'}.",
        "",
        SIGN_OFF,
    ]
    return f"Your OpalPOS shop {business.name} is back on", "\n".join(body)
