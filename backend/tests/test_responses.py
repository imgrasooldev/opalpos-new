"""The shape around every JSON answer, seen by a plain client (an app that calls the API itself)."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_auth import REGISTER

API = "/api/v1"
KEYS = ["success", "data", "error", "meta"]


@pytest.fixture
async def plain() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        yield http


async def owner(plain: AsyncClient) -> dict[str, str]:
    body = (await plain.post(f"{API}/auth/register", json=REGISTER)).json()
    assert body["success"] is True and body["error"] is None and body["meta"] is None
    return {"Authorization": f"Bearer {body['data']['access_token']}"}


async def test_good_answers_have_success_and_data(plain: AsyncClient) -> None:
    headers = await owner(plain)

    branches = (await plain.get(f"{API}/branches", headers=headers)).json()
    assert branches["success"] is True and branches["data"][0]["name"] == "Main branch"

    register = await plain.post(
        f"{API}/registers", json={"name": "Front", "branch_id": branches["data"][0]["id"]}, headers=headers
    )
    code = register.json()["data"]["pair_code"]
    device = (await plain.post(f"{API}/registers/activate", json={"code": code})).json()
    assert device["success"] is True and list(device) == KEYS
    assert device["data"]["device_token"] and device["data"]["register_name"] == "Front"


async def test_a_list_with_pages_has_its_rows_in_data_and_the_rest_in_meta(plain: AsyncClient) -> None:
    headers = await owner(plain)
    for path in ("customers", "products", "sales", "drawers"):
        body = (await plain.get(f"{API}/{path}?page_size=10", headers=headers)).json()
        assert list(body) == KEYS and body["success"] is True and body["error"] is None, path
        assert body["data"] == [], path
        assert {k: body["meta"][k] for k in ("total", "page", "page_size", "pages")} == {
            "total": 0,
            "page": 1,
            "page_size": 10,
            "pages": 1,
        }, path


async def test_every_error_has_success_false_a_code_and_a_message(plain: AsyncClient) -> None:
    cases = [
        (await plain.get(f"{API}/auth/me"), 401, "not_authenticated"),
        (await plain.post(f"{API}/registers/activate", json={"code": "WRONG-CODE"}), 400, "bad_code"),
        (await plain.post(f"{API}/registers/activate", json={}), 422, "validation_error"),
        (await plain.get(f"{API}/no-such-page"), 404, "not_found"),
        (await plain.get(f"{API}/registers/activate"), 405, "method_not_allowed"),
        (await plain.post(f"{API}/auth/login", json={"login": "a\u0000b", "password": "x"}), None, None),
    ]
    for answer, status, code in cases:
        body = answer.json()
        assert list(body) == KEYS and body["success"] is False
        assert body["data"] is None and body["meta"] is None
        assert body["error"]["code"] and body["error"]["message"]
        assert isinstance(body["error"]["details"], list)
        if code:
            assert (answer.status_code, body["error"]["code"]) == (status, code)
    assert cases[2][0].json()["error"]["details"] == [{"field": "code", "message": "Field required"}]


async def test_nothing_to_give_is_null_and_files_are_not_wrapped(plain: AsyncClient) -> None:
    headers = await owner(plain)
    export = await plain.get(f"{API}/products/export", headers=headers)
    assert "text/csv" in export.headers["content-type"] and "success" not in export.text
    out = await plain.post(f"{API}/auth/logout", json={"refresh_token": "x" * 40})
    assert out.status_code == 200
    assert out.json() == {"success": True, "data": None, "error": None, "meta": None}


async def test_the_api_docs_show_the_same_shapes(plain: AsyncClient) -> None:
    spec = (await plain.get("/openapi.json")).json()
    for path, operations in spec["paths"].items():
        for method, operation in operations.items():
            answers = operation["responses"]
            for status, answer in answers.items():
                content = answer.get("content", {}).get("application/json")
                if content:
                    schema = content["schema"]
                    if status.startswith("2"):
                        assert list(schema["properties"]) == KEYS, f"{method} {path}"
                    else:
                        assert schema == {"$ref": "#/components/schemas/ErrorResponse"}, f"{method} {path}"
    customers = spec["paths"][f"{API}/customers"]["get"]["responses"]
    page = customers["200"]["content"]["application/json"]["schema"]["properties"]
    assert page["data"]["type"] == "array" and "total" in page["meta"]["properties"]
    assert "401" in customers
    logout = spec["paths"][f"{API}/auth/logout"]["post"]["responses"]["200"]["content"]
    assert logout["application/json"]["schema"]["properties"]["data"] == {"type": "null"}
    export = spec["paths"][f"{API}/products/export"]["get"]["responses"]["200"]["content"]
    assert "application/octet-stream" in export
    activate = spec["components"]["schemas"]["ActivateIn"]
    assert "store" not in activate["examples"][0] and "store" in activate["properties"]
