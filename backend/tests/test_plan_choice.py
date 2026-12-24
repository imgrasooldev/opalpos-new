"""Choosing a plan while a shop is set up: by the owner on the sign-up page, or by a SaaS admin."""

import uuid

from httpx import AsyncClient

from tests.test_admin import admin_headers
from tests.test_admin_setup import API, STORES, _body
from tests.test_auth import REGISTER, register

PLANS = "/api/v1/admin/plans"


async def _offer(client: AsyncClient) -> tuple[dict[str, object], dict[str, str]]:
    offer = (await client.get("/api/v1/platform/plans")).json()
    return offer, {plan["code"]: plan["id"] for plan in offer["plans"]}


async def test_owner_picks_a_plan_when_signing_up(client: AsyncClient) -> None:
    offer, ids = await _offer(client)  # no login needed
    assert list(ids) == ["starter", "growth", "pro"]
    assert offer["trial_days"] == 14 and offer["trial_plan_id"] == ids["growth"]

    tokens = await register(client, plan_id=ids["pro"])
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.json()["subscription"]["plan_name"] == "Pro"
    assert me.json()["subscription"]["status"] == "trialing"
    assert me.json()["subscription"]["days_left"] == 14


async def test_owner_cannot_pick_a_hidden_closed_or_unknown_plan(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    _, ids = await _offer(client)
    for code, change in (("starter", {"is_public": False}), ("pro", {"is_active": False})):
        done = await client.patch(f"{PLANS}/{ids[code]}", json=change, headers=headers)
        assert done.status_code == 200, done.text
    _, left = await _offer(client)
    assert list(left) == ["growth"]

    for plan_id in (ids["starter"], ids["pro"], str(uuid.uuid4())):
        refused = await client.post("/api/v1/auth/register", json={**REGISTER, "plan_id": plan_id})
        assert refused.status_code == 422 and refused.json()["error"]["code"] == "bad_plan"
    # Nothing was left behind: the same details still work.
    await register(client)

    # An admin can give the hidden plan, but not the closed one.
    hidden = await client.post(API, json=_body(plan_id=ids["starter"]), headers=headers)
    assert hidden.status_code == 201 and hidden.json()["plan_name"] == "Starter"
    closed = await client.post(API, json=_body(username="other", plan_id=ids["pro"]), headers=headers)
    assert closed.status_code == 422 and closed.json()["error"]["code"] == "bad_plan"


async def test_admin_picks_a_plan_with_room_for_the_stores(client: AsyncClient) -> None:
    headers = await admin_headers(client)
    _, ids = await _offer(client)
    four = [*STORES, {**STORES[0], "name": "Store 4"}]

    small = await client.post(API, json=_body(stores=four), headers=headers)  # the usual trial plan
    assert small.status_code == 403 and small.json()["error"]["code"] == "plan_limit"

    made = await client.post(API, json=_body(stores=four, plan_id=ids["pro"]), headers=headers)
    assert made.status_code == 201, made.text
    assert made.json()["plan_name"] == "Pro" and made.json()["branches_count"] == 4
