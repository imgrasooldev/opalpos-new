"""Each shop's own web address: <slug>.<store domain>, made automatically when the shop signs up."""

import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.business.models import Business

SLUG_PATTERN = r"^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])$"
_SLUG = re.compile(SLUG_PATTERN)

# Names a shop can never have: our own hosts and records already in DNS.
RESERVED = frozenset(
    {
        "app", "api", "www", "admin", "mail", "email", "smtp", "imap", "pop", "ftp", "cpanel", "whm",
        "webmail", "webdisk", "autodiscover", "autoconfig", "cpcalendars", "cpcontacts", "ns1", "ns2",
        "ns3", "ns4", "status", "help", "support", "docs", "blog", "static", "assets", "cdn", "dev",
        "staging", "test", "demo", "billing", "login", "register", "dashboard", "store", "shop", "opalpos", "tls-check",
    }
)  # fmt: skip


def slugify(name: str) -> str:
    """'Cloud Nine Smoke Shop' -> 'cloud-nine-smoke-shop' (at most 40 characters)."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")[:40].strip("-")
    if len(slug) < 3:
        slug = f"{slug}-store".strip("-")
    return slug


async def unique_slug(session: AsyncSession, name: str) -> str:
    base = slugify(name)
    if base in RESERVED:
        base = f"{base}-store"
    slug, number = base, 1
    while await session.scalar(select(Business.id).where(Business.slug == slug)):
        number += 1
        suffix = f"-{number}"
        slug = f"{base[: 40 - len(suffix)].rstrip('-')}{suffix}"
    return slug


async def check_new_slug(session: AsyncSession, slug: str, business: Business) -> str:
    slug = slug.strip().lower()
    if not _SLUG.match(slug):
        raise AppError(
            422, "invalid_slug", "Use 3 to 40 small letters, numbers or dashes (not at the start or end)."
        )
    if slug in RESERVED:
        raise AppError(409, "slug_reserved", "This web address is reserved. Pick another one.")
    taken = await session.scalar(select(Business.id).where(Business.slug == slug, Business.id != business.id))
    if taken:
        raise AppError(409, "slug_taken", "Another shop already uses this web address.")
    return slug


def store_url(slug: str) -> str | None:
    settings = get_settings()
    if settings.store_url_format:
        return settings.store_url_format.format(slug=slug)
    if settings.store_domain:
        return f"https://{slug}.{settings.store_domain}"
    return None


def slug_from_host(host: str) -> str | None:
    """'cloud-nine.opalpossystems.com' -> 'cloud-nine'; None for any other host."""
    domain = get_settings().store_domain.lower().strip(".")
    host = host.lower().split(":")[0].strip(".")
    if not domain or not host.endswith(f".{domain}"):
        return None
    slug = host[: -len(domain) - 1]
    return slug if _SLUG.match(slug) and slug not in RESERVED else None


async def find_store(session: AsyncSession, slug: str) -> Business | None:
    return await session.scalar(select(Business).where(Business.slug == slug.lower(), Business.is_active))
