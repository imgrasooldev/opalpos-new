"""First check on every request, before any route runs.

- Bodies over the size limit are refused (413): a huge JSON would otherwise be read and parsed
  into memory before any field limit applies.
- NUL bytes and other invisible control characters (and right-to-left override marks that disguise
  text, e.g. "abc\\u202egpj.exe") are refused (422) in the path, the query and every JSON string.
  Postgres cannot store NUL at all, so without this such a request ends in a 500.
"""

import json
import re
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any
from urllib.parse import unquote

from app.core.errors import error_body

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

MAX_BODY = 8 * 1024 * 1024  # a 5,000-row CSV import fits
MAX_AUTH_BODY = 64 * 1024  # log-in, sign-up, reset: small forms
# C0 controls except tab, newline, carriage return; DEL and C1; bidi embeddings / overrides / isolates.
FORBIDDEN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f‪-‮⁦-⁩]")


def _bad_text(value: Any) -> bool:
    if isinstance(value, str):
        return bool(FORBIDDEN.search(value))
    if isinstance(value, dict):
        return any(_bad_text(k) or _bad_text(v) for k, v in value.items())
    if isinstance(value, list):
        return any(_bad_text(v) for v in value)
    return False


async def _reply(send: Send, status: int, code: str, message: str) -> None:
    body = json.dumps(error_body(code, message)).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": body})


HIDDEN = "Remove hidden control characters from the text and try again."


class InputGuard:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope.get("path", "")
        query = unquote(scope.get("query_string", b"").decode("latin-1"))
        if _bad_text(path) or _bad_text(query):
            await _reply(send, 422, "bad_characters", HIDDEN)
            return
        limit = MAX_AUTH_BODY if "/auth/" in path else MAX_BODY
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared and declared.isdigit() and int(declared) > limit:
            await _reply(send, 413, "too_large", "This request is too large.")
            return

        chunks: list[bytes] = []
        size = 0
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > limit:
                await _reply(send, 413, "too_large", "This request is too large.")
                return
            chunks.append(chunk)
            more = message.get("more_body", False)
        body = b"".join(chunks)

        if body and b"json" in headers.get(b"content-type", b""):
            try:
                data = json.loads(body)
            except ValueError:
                data = None  # FastAPI answers malformed JSON itself
            if _bad_text(data):
                await _reply(send, 422, "bad_characters", HIDDEN)
                return

        sent = False

        async def replay() -> Message:
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self.app(scope, replay, send)
