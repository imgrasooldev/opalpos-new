"""Emails to a shop owner about their account: welcome, set your password, paused, back on, reset code.

Written as plain text in the conventions of app/core/email_html.py (an indented link is a button,
"- Label: value" lines are a details card), so each one also gets the themed HTML look.
Passwords are never sent: a new owner gets their username and either chose the password
themselves or gets a one-time link to set it.
"""

from app.core.config import get_settings
from app.modules.auth.models import User
from app.modules.business.models import Business
from app.modules.business.stores import store_url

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


def welcome(owner: User, business: Business) -> tuple[str, str]:
    """After a sign-up, or a shop a SaaS admin added with a first password."""
    body = [
        f"Hi {owner.name},",
        "",
        f'Thanks for choosing OpalPOS. Your shop "{business.name}" is set up and ready to use.',
        "",
        f"  {_login_url(business)}",
        "",
        *_account(owner, business),
        "",
        *NEXT_STEPS,
        "",
        _login_help(business),
        "",
        HELP,
        "",
        SIGN_OFF,
    ]
    return f"Welcome to OpalPOS, {business.name} is ready", "\n".join(body)


def invite(owner: User, business: Business, token: str) -> tuple[str, str]:
    """A shop a SaaS admin added without a password: the owner sets it with a one-time link."""
    settings = get_settings()
    body = [
        f"Hi {owner.name},",
        "",
        f'The OpalPOS team has set up your shop "{business.name}". '
        "To get started, choose a password for your account.",
        "",
        f"  {settings.app_url}/set-password?token={token}",
        "",
        f"For your security this link works once and expires in {settings.invite_days} days. "
        'If it has expired, use "Forgot password?" on the log-in page.',
        "",
        *_account(owner, business),
        "",
        *NEXT_STEPS,
        "",
        HELP,
        "",
        SIGN_OFF,
    ]
    return f"Set up your OpalPOS account for {business.name}", "\n".join(body)


def paused(business: Business) -> tuple[str, str]:
    body = [
        "Hello,",
        "",
        f'Your OpalPOS shop "{business.name}" has been paused. While it is paused, nobody can log in '
        "or make sales.",
        "",
        "Your data is safe and nothing has been deleted. Everything will be just as you left it "
        "when the shop is turned back on.",
        "",
        "If you weren't expecting this, please contact OpalPOS support and we'll help sort it out.",
        "",
        SIGN_OFF,
    ]
    return f"Your OpalPOS shop {business.name} is paused", "\n".join(body)


def resumed(business: Business) -> tuple[str, str]:
    body = [
        "Hello,",
        "",
        f'Good news: your OpalPOS shop "{business.name}" is active again. '
        "You and your staff can log in and make sales as usual.",
        "",
        f"  {_login_url(business)}",
        "",
        HELP,
        "",
        SIGN_OFF,
    ]
    return f"Your OpalPOS shop {business.name} is active again", "\n".join(body)


def reset_code(code: str, link: str, minutes: int, admin: bool = False) -> tuple[str, str]:
    """Forgot password: the 6-digit code, and a button that opens the reset page with it filled in."""
    product = "OpalPOS Admin" if admin else "OpalPOS"
    body = [
        "Hello,",
        "",
        f"We received a request to reset your {product} password. Use the code below, "
        "or press the button to reset it now.",
        "",
        f"  {link}",
        "",
        f"The code expires in {minutes} minutes and can be used once.",
        "",
        "Didn't ask for this? You can safely ignore this email; your password won't change."
        + (" If it keeps happening, tell the other admins." if admin else ""),
        "",
        SIGN_OFF,
    ]
    return f"Your {product} code: {code}", "\n".join(body)
