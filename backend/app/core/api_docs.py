"""The Swagger page (/docs): every API, to read and to try with your own log-in token.

Tokens are pasted here, also on production, so the page's script is one fixed version that the
browser checks (integrity) before it runs. A new version needs new fingerprints.
"""

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.core.config import get_settings

CDN = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.36.0"
CSS_HASH = "sha384-z/AtSaOHGn5MJ5auAHXUypohywlIWLBZo1jeGmhdpVIbCnFhxAH92cwdV41oyINc"
JS_HASH = "sha384-fUpRgC19yPykTqzdrUbdAg8NTiu16NEKf9U12J+IJWCg8/1mEI8f2+PEIz60Wyd+"

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>OpalPOS API</title>
<link rel="icon" href="{icon}" type="image/svg+xml">
<link rel="stylesheet" href="{cdn}/swagger-ui.css" integrity="{css}" crossorigin="anonymous">
<style>
.live {{ margin: 0; padding: 12px 20px; background: #b42318; color: #fff; font: 600 14px sans-serif; }}
</style>
</head>
<body>
{notice}
<div id="docs"></div>
<script src="{cdn}/swagger-ui-bundle.js" integrity="{js}" crossorigin="anonymous"></script>
<script>
SwaggerUIBundle({{ url: "/openapi.json", dom_id: "#docs", deepLinking: true, docExpansion: "none", filter: true }});
</script>
</body>
</html>"""

LIVE_NOTICE = '<p class="live">Live server: what you send here changes real shops.</p>'


def install_docs(app: FastAPI, *, live: bool) -> None:
    html = PAGE.format(
        cdn=CDN,
        css=CSS_HASH,
        js=JS_HASH,
        icon=f"{get_settings().app_url}/icon.svg",
        notice=LIVE_NOTICE if live else "",
    )

    @app.get("/docs", include_in_schema=False)
    async def docs() -> HTMLResponse:
        return HTMLResponse(html)
