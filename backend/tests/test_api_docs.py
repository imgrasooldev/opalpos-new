from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.api_docs import install_docs
from app.core.api_purposes import GROUPS, PURPOSES


async def test_docs_page(client: AsyncClient) -> None:
    page = await client.get("/docs")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    assert page.text.count('integrity="sha384-') == 2 and "Live server" not in page.text
    assert "/api/v1/registers/pair" in (await client.get("/openapi.json")).json()["paths"]


async def test_docs_page_says_when_it_is_live() -> None:
    app = FastAPI(docs_url=None)
    install_docs(app, live=True)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as live:
        assert "Live server" in (await live.get("/docs")).text


async def test_every_api_says_what_it_is_for(client: AsyncClient) -> None:
    spec = (await client.get("/openapi.json")).json()
    apis = {
        f"{method.upper()} {path.removeprefix('/api/v1')}": operation
        for path, methods in spec["paths"].items()
        for method, operation in methods.items()
    }
    assert set(apis) == set(PURPOSES)  # a new API needs its line in api_purposes.py; a removed one loses it
    assert all(operation["summary"] == PURPOSES[api] for api, operation in apis.items())
    assert {tag for operation in apis.values() for tag in operation["tags"]} == set(GROUPS)
