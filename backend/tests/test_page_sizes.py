"""Every list takes page and page_size, up to 1000 ("All" in the web tables and exports)."""

import pytest
from httpx import AsyncClient

from tests.test_admin import admin_headers
from tests.test_registers import _call
from tests.test_stock_ops import _shop

SHOP = (
    "products",
    "library",
    "customers",
    "inventory",
    "inventory/history",
    "inventory/expiry",
    "inventory/counts",
    "inventory/transfers",
    "purchase-orders",
    "sales",
    "drawers",
)
ADMIN = (
    "businesses",
    "audit-log",
    "emails",
    "shop-health",
    "billing/invoices",
    "billing/payments",
    "onboarding",
    "privacy",
    "referrals",
    "devices",
    "tickets",
    "tickets/replies",
    "nps",
    "admins",
    "announcements",
    "library",
)


async def test_shop_lists_take_a_page_size(client: AsyncClient) -> None:
    owner = (await _shop(client))["owner"]
    for path in SHOP:
        page = await _call(client, "GET", owner, f"{path}?page=1&page_size=1000")
        assert page["total"] == len(page["items"]), path
        await _call(client, "GET", owner, f"{path}?page_size=1001", code=422)
    # Two variants: one a page, and no row twice.
    seen = [
        (await _call(client, "GET", owner, f"inventory?page={n}&page_size=1"))["items"][0]["variant_id"]
        for n in (1, 2)
    ]
    assert len(set(seen)) == 2


@pytest.mark.parametrize("path", ADMIN)
async def test_admin_lists_take_a_page_size(client: AsyncClient, path: str) -> None:
    headers = await admin_headers(client)
    page = await client.get(f"/api/v1/admin/{path}?page=1&page_size=1000", headers=headers)
    assert page.status_code == 200, page.text
    assert page.json()["total"] == len(page.json()["items"])
    assert (await client.get(f"/api/v1/admin/{path}?page_size=1001", headers=headers)).status_code == 422
