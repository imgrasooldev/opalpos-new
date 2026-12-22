"""Email wording that SaaS admins can change (Admin → Emails → Templates).

Each template has a built-in subject and body with {placeholders}. An admin's version is kept in
email_templates; deleting it goes back to the built-in text. Bodies follow the plain-text
conventions of app/core/email_html.py (an indented link is a button, "- Label: value" lines are a
details card), so the themed HTML still works. Some placeholders are required (a reset email
without its code or link would be useless), and unknown ones are refused when saving.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.notifications.models import EmailTemplate

PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
SIGN_OFF = "Thanks,\nThe OpalPOS team"
HELP = "Questions? Open Help & support inside OpalPOS and our team will get back to you."


@dataclass(frozen=True)
class Template:
    label: str
    when: str  # when it is sent
    subject: str
    body: str
    placeholders: dict[str, str]  # name -> what it is (and a sample, for the preview)
    samples: dict[str, str]
    required: tuple[str, ...] = ()
    audience: str = "Shop owners"
    extra: dict[str, str] = field(default_factory=dict)


ACCOUNT_SAMPLE = (
    "Your account:\n- Shop: Cloud Nine Vapes\n- Username: maria\n- Email: maria@example.com\n"
    "- Store address: https://cloudnine.opalpossystems.com\n- Free trial ends: January 05, 2027"
)
NEXT_STEPS = (
    "Get set up in 3 steps:\n"
    "  1. Add your products, or import them all at once from a CSV file.\n"
    "  2. Add your staff and give each person a 4-digit PIN.\n"
    "  3. Open a register and ring up your first sale."
)

TEMPLATES: dict[str, Template] = {
    "welcome": Template(
        label="Welcome",
        when="After a shop signs up, or an admin adds a shop with a password",
        subject="Welcome to OpalPOS, {shop_name} is ready",
        body=(
            "Hi {owner_name},\n\n"
            'Thanks for choosing OpalPOS. Your shop "{shop_name}" is set up and ready to use.\n\n'
            "  {login_url}\n\n{account_details}\n\n{next_steps}\n\n{login_help}\n\n"
            + HELP
            + "\n\n"
            + SIGN_OFF
        ),
        placeholders={
            "owner_name": "Owner's name",
            "shop_name": "Shop name",
            "login_url": "Log-in address (a button when on its own line)",
            "account_details": "Account card: shop, username, email, store address, trial end",
            "next_steps": "The 3 setup steps",
            "login_help": "How to log in and reset a password",
        },
        samples={
            "owner_name": "Maria Lopez",
            "shop_name": "Cloud Nine Vapes",
            "login_url": "https://cloudnine.opalpossystems.com",
            "account_details": ACCOUNT_SAMPLE,
            "next_steps": NEXT_STEPS,
            "login_help": "Log in at your store address above with your username or email.",
        },
        required=("login_url",),
    ),
    "invite": Template(
        label="Set your password",
        when="An admin adds a shop without a password",
        subject="Set up your OpalPOS account for {shop_name}",
        body=(
            "Hi {owner_name},\n\n"
            'The OpalPOS team has set up your shop "{shop_name}". To get started, choose a password '
            "for your account.\n\n  {set_password_url}\n\n"
            "For your security this link works once and expires in {link_days} days. If it has expired, "
            'use "Forgot password?" on the log-in page.\n\n{account_details}\n\n{next_steps}\n\n'
            + HELP
            + "\n\n"
            + SIGN_OFF
        ),
        placeholders={
            "owner_name": "Owner's name",
            "shop_name": "Shop name",
            "set_password_url": "One-time link to choose a password",
            "link_days": "Days the link works",
            "account_details": "Account card",
            "next_steps": "The 3 setup steps",
        },
        samples={
            "owner_name": "Maria Lopez",
            "shop_name": "Cloud Nine Vapes",
            "set_password_url": "https://app.opalpossystems.com/set-password?token=sample",
            "link_days": "7",
            "account_details": ACCOUNT_SAMPLE,
            "next_steps": NEXT_STEPS,
        },
        required=("set_password_url",),
    ),
    "approved": Template(
        label="Shop approved",
        when="A super admin approves a new shop",
        subject="Your OpalPOS shop {shop_name} is approved",
        body=(
            "Hi {owner_name},\n\n"
            'Good news: your shop "{shop_name}" is approved and open. Log in and start selling.'
            "\n\n  {login_url}\n\n{account_details}\n\n{next_steps}\n\n" + HELP + "\n\n" + SIGN_OFF
        ),
        placeholders={
            "owner_name": "Owner's name",
            "shop_name": "Shop name",
            "login_url": "Log-in address",
            "account_details": "Account card",
            "next_steps": "The 3 setup steps",
        },
        samples={
            "owner_name": "Maria Lopez",
            "shop_name": "Cloud Nine Vapes",
            "login_url": "https://cloudnine.opalpossystems.com",
            "account_details": ACCOUNT_SAMPLE,
            "next_steps": NEXT_STEPS,
        },
        required=("login_url",),
    ),
    "paused": Template(
        label="Shop paused",
        when="An admin pauses a shop",
        subject="Your OpalPOS shop {shop_name} is paused",
        body=(
            "Hello,\n\n"
            'Your OpalPOS shop "{shop_name}" has been paused. While it is paused, nobody can log in or '
            "make sales.\n\nYour data is safe and nothing has been deleted. Everything will be just as you "
            "left it when the shop is turned back on.\n\n"
            "If you weren't expecting this, please contact OpalPOS support and we'll help sort it out.\n\n"
            + SIGN_OFF
        ),
        placeholders={"shop_name": "Shop name"},
        samples={"shop_name": "Cloud Nine Vapes"},
    ),
    "resumed": Template(
        label="Shop active again",
        when="An admin turns a paused shop back on",
        subject="Your OpalPOS shop {shop_name} is active again",
        body=(
            "Hello,\n\n"
            'Good news: your OpalPOS shop "{shop_name}" is active again. You and your staff can log in '
            "and make sales as usual.\n\n  {login_url}\n\n" + HELP + "\n\n" + SIGN_OFF
        ),
        placeholders={"shop_name": "Shop name", "login_url": "Log-in address"},
        samples={"shop_name": "Cloud Nine Vapes", "login_url": "https://cloudnine.opalpossystems.com"},
    ),
    "reset_code": Template(
        label="Password reset code",
        when="Someone uses Forgot password (shops and admins)",
        subject="Your {product} code: {code}",
        body=(
            "Hello,\n\n"
            "We received a request to reset your {product} password. Use the code below, or press the "
            "button to reset it now.\n\n  {reset_url}\n\n"
            "The code expires in {minutes} minutes and can be used once.\n\n"
            "Didn't ask for this? You can safely ignore this email; your password won't change.\n\n"
            + SIGN_OFF
        ),
        placeholders={
            "product": '"OpalPOS" or "OpalPOS Admin"',
            "code": "The 6-digit code (keep it in the subject: it shows large at the top)",
            "reset_url": "Button that opens the reset page with the code filled in",
            "minutes": "Minutes the code works",
        },
        samples={
            "product": "OpalPOS",
            "code": "482915",
            "reset_url": "https://app.opalpossystems.com/reset-password?code=482915",
            "minutes": "15",
        },
        required=("code", "reset_url"),
        audience="Shop users and admins",
    ),
    "setup_reminder": Template(
        label="Setup reminder",
        when='An admin presses "Remind" on Onboarding',
        subject="{steps_left_count} left to finish setting up {shop_name}",
        body=(
            "Hi {owner_name},\n\n"
            'You\'re {percent}% of the way to having "{shop_name}" ready to sell on OpalPOS.\n'
            "{steps_left_count} left:\n\n{steps_left}\n\n"
            "Each one takes a few minutes. Need a hand? We can help you set up, import your products "
            "from a spreadsheet, or walk your team through the register.\n\n" + HELP + "\n\n" + SIGN_OFF
        ),
        placeholders={
            "owner_name": "Owner's name",
            "shop_name": "Shop name",
            "percent": "Percent done",
            "steps_left_count": 'For example "3 steps"',
            "steps_left": "The steps left, each with a link",
        },
        samples={
            "owner_name": "Maria Lopez",
            "shop_name": "Cloud Nine Vapes",
            "percent": "56",
            "steps_left_count": "4 steps",
            "steps_left": "  - Add products: https://cloudnine.opalpossystems.com/items\n"
            "  - Set up a register: https://cloudnine.opalpossystems.com/settings/registers",
        },
        required=("steps_left",),
    ),
    "new_device": Template(
        label="New sign-in (admins)",
        when="An admin signs in from a new device and address",
        subject="New sign-in to OpalPOS Admin",
        body=(
            "Hi {admin_name},\n\n"
            "Your OpalPOS Admin account was just used to sign in from a new device.\n\n"
            "Sign-in details:\n- Device: {device}\n- Address: {ip}\n- When: {when}\n\n"
            "If this was you, there's nothing to do.\n\n"
            "If it wasn't you, change your password now and sign out every other browser from My account:\n\n"
            "  {account_url}\n\n" + SIGN_OFF
        ),
        placeholders={
            "admin_name": "Admin's name",
            "device": 'For example "Chrome on Windows"',
            "ip": "IP address",
            "when": "Date and time (UTC)",
            "account_url": "My account page",
        },
        samples={
            "admin_name": "Sam",
            "device": "Chrome on Windows",
            "ip": "203.0.113.7",
            "when": "December 17, 2026 at 14:05 UTC",
            "account_url": "https://app.opalpossystems.com/admin/account",
        },
        required=("device", "ip"),
        audience="SaaS admins",
    ),
    "notification": Template(
        label="Notification email",
        when="Billing, trial, support and other notifications that also go by email",
        subject="{title}",
        body="Hello,\n\n{message}\n\n  {link}\n\n" + SIGN_OFF,
        placeholders={
            "title": "The notification's title",
            "message": "The notification's text",
            "link": "Button to the page it's about",
        },
        samples={
            "title": "Your free trial ends in 3 days",
            "message": "Choose a plan to keep using OpalPOS without a break.",
            "link": "https://app.opalpossystems.com/settings/plan",
        },
        required=("message",),
        audience="Shop owners and admins",
    ),
}


def fill(text: str, values: dict[str, str]) -> str:
    """Put the values in. A placeholder without a value stays as it is."""
    return PLACEHOLDER.sub(lambda m: str(values.get(m.group(1), m.group(0))), text)


async def render(session: AsyncSession, key: str, values: dict[str, object]) -> tuple[str, str]:
    """(subject, body) for a template: the admin's version when there is one."""
    template = TEMPLATES[key]
    own = await session.get(EmailTemplate, key)
    subject, body = (own.subject, own.body) if own else (template.subject, template.body)
    strings = {k: "" if v is None else str(v) for k, v in values.items()}
    return " ".join(fill(subject, strings).split()), fill(body, strings).strip() + "\n"


# ---- admin ----


class TemplateOut(BaseModel):
    key: str
    label: str
    when: str
    audience: str
    subject: str
    body: str
    default_subject: str
    default_body: str
    customized: bool
    placeholders: dict[str, str]
    required: list[str]
    updated_at: datetime | None = None
    updated_by: str | None = None


class TemplateUpdate(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10_000)


class Preview(BaseModel):
    subject: str
    body: str
    html: str


def _out(key: str, own: EmailTemplate | None) -> TemplateOut:
    t = TEMPLATES[key]
    return TemplateOut(
        key=key,
        label=t.label,
        when=t.when,
        audience=t.audience,
        subject=own.subject if own else t.subject,
        body=own.body if own else t.body,
        default_subject=t.subject,
        default_body=t.body,
        customized=own is not None,
        placeholders=t.placeholders,
        required=list(t.required),
        updated_at=own.updated_at if own else None,
        updated_by=own.updated_by if own else None,
    )


def _get(key: str) -> Template:
    if key not in TEMPLATES:
        raise AppError(404, "not_found", "Template not found.")
    return TEMPLATES[key]


async def list_templates(session: AsyncSession) -> list[TemplateOut]:
    own = {row.key: row for row in await session.scalars(select(EmailTemplate))}
    return [_out(key, own.get(key)) for key in TEMPLATES]


def check(key: str, data: TemplateUpdate) -> None:
    t = _get(key)
    used = set(PLACEHOLDER.findall(data.subject)) | set(PLACEHOLDER.findall(data.body))
    unknown = sorted(used - set(t.placeholders))
    if unknown:
        raise AppError(
            422,
            "unknown_placeholder",
            f"Not a placeholder for this email: {', '.join('{' + u + '}' for u in unknown)}.",
        )
    missing = [name for name in t.required if name not in used]
    if missing:
        raise AppError(
            422,
            "missing_placeholder",
            f"This email needs {', '.join('{' + m + '}' for m in missing)}.",
        )


async def save(session: AsyncSession, admin_name: str, key: str, data: TemplateUpdate) -> TemplateOut:
    check(key, data)
    row = await session.get(EmailTemplate, key)
    if row is None:
        row = EmailTemplate(key=key, subject=data.subject.strip(), body=data.body, updated_by=admin_name)
        session.add(row)
    else:
        row.subject, row.body, row.updated_by = data.subject.strip(), data.body, admin_name
    await session.flush()
    return _out(key, row)


async def reset(session: AsyncSession, key: str) -> TemplateOut:
    _get(key)
    row = await session.get(EmailTemplate, key)
    if row is not None:
        await session.delete(row)
        await session.flush()
    return _out(key, None)


def preview(key: str, data: TemplateUpdate) -> Preview:
    from app.core import email_html

    t = _get(key)
    subject = " ".join(fill(data.subject, t.samples).split())
    body = fill(data.body, t.samples).strip() + "\n"
    return Preview(subject=subject, body=body, html=email_html.render(subject, body))
