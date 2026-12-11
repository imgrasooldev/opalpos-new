import pytest
from httpx import AsyncClient

from app.core.phones import format_phone
from tests.test_auth import REGISTER


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        ("2125550123", "(212) 555-0123"),
        ("(212) 555-0123", "(212) 555-0123"),
        ("1-212-555-0123", "(212) 555-0123"),
        ("+1 212 555 0123", "(212) 555-0123"),
        ("+44 20 7946 0958", "+442079460958"),
        ("", None),
    ],
)
def test_phone_is_stored_one_way(typed: str, stored: str | None) -> None:
    assert format_phone(typed) == stored


@pytest.mark.parametrize("typed", ["4343434343434343434344", "555-0123", "0125550123", "2121550123", "+12"])
def test_bad_phone_numbers_are_refused(typed: str) -> None:
    with pytest.raises(ValueError):
        format_phone(typed)


async def test_sign_up_refuses_a_long_phone_and_logs_in_with_any_form(client: AsyncClient) -> None:
    bad = await client.post("/api/v1/auth/register", json={**REGISTER, "phone": "4343434343434343434344"})
    assert bad.status_code == 422
    assert bad.json()["error"]["details"][0]["field"] == "phone"
    ok = await client.post("/api/v1/auth/register", json={**REGISTER, "phone": "202-555-0123"})
    assert ok.status_code == 201, ok.text
    for typed in ("2025550123", "(202) 555-0123"):
        login = await client.post(
            "/api/v1/auth/login",
            json={"login": typed, "password": REGISTER["password"], "device_name": "Web"},
        )
        assert login.status_code == 200, (typed, login.text)
