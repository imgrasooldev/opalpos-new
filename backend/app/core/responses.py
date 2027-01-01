"""One shape for every JSON answer.

Always the same four keys:
- success: true or false
- data: what was asked for (null when there is nothing to give, or on an error)
- error: null, or {"code", "message", "details"} (app.core.errors); details lists the wrong fields, or is empty
- meta: null, or for a list with pages {"total", "page", "page_size", "pages", ...}

Routes keep returning their own models; EnvelopeResponse (the app's default response class) wraps them.
Files (CSV, zip, images) stay as they are.
"""

import inspect
import math
from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, Response
from fastapi.routing import iter_route_contexts

from app.core.api_fields import describe_fields
from app.core.api_purposes import GROUPS, purpose_of
from app.core.errors import error_body

# The top of the Swagger page.
INTRO = """Every JSON answer has the same four keys; the ones with nothing to say are null.

- `success`: true or false.
- `data`: what you asked for. null when there is nothing to give (log out, delete), or on an error.
- `error`: null, or `{"code": ..., "message": ..., "details": [...]}`. Go by `code`; show `message`.
- `meta`: null, or for a list with pages its total, page, page_size and pages.

Files (CSV, zip, images) come as they are.

**Cartons and more barcodes.** Stock, prices and sales are always in single units. An item's `packs` say how
many of it a carton holds; a pack of 1 is just another barcode of the same item. When a scan finds an item by
such a barcode, `GET /variants` fills in `pack`: add `pack.units` of the item instead of 1.

**A field left out is not the same as null.** When changing something, "left out = as it is" means don't send
the field at all.
"""


def is_page(content: object) -> bool:
    return isinstance(content, dict) and isinstance(content.get("items"), list) and "total" in content


def envelope(content: Any) -> dict[str, Any]:
    if not is_page(content):
        return {"success": True, "data": content, "error": None, "meta": None}
    meta = {key: value for key, value in content.items() if key != "items"}
    if meta.get("page_size") and "pages" not in meta:
        meta["pages"] = max(1, math.ceil(meta["total"] / meta["page_size"]))
    return {"success": True, "data": content["items"], "error": None, "meta": meta}


class EnvelopeResponse(JSONResponse):
    def render(self, content: Any) -> bytes:
        return super().render(envelope(content))


# ---------- the same shapes in the API docs ----------

ERROR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["success", "data", "error", "meta"],
    "properties": {
        "success": {"type": "boolean", "const": False},
        "data": {"type": "null"},
        "meta": {"type": "null"},
        "error": {
            "type": "object",
            "required": ["code", "message", "details"],
            "properties": {
                "code": {"type": "string", "description": "For the program: never changes for one problem"},
                "message": {"type": "string", "description": "For the person using the app"},
                "details": {
                    "type": "array",
                    "description": "Which fields are wrong (with validation_error), else empty",
                    "items": {
                        "type": "object",
                        "properties": {"field": {"type": "string"}, "message": {"type": "string"}},
                    },
                },
            },
        },
    },
}


def _error_answer(description: str, code: str, message: str, **extra: object) -> dict[str, Any]:
    return {
        "description": description,
        "content": {
            "application/json": {
                "schema": {"$ref": "#/components/schemas/ErrorResponse"},
                "example": error_body(code, message, **extra),
            }
        },
    }


NOT_LOGGED_IN = _error_answer("Not logged in", "not_authenticated", "Please log in.")
NOT_VALID = _error_answer(
    "Some fields are not valid",
    "validation_error",
    "Some fields are not valid.",
    details=[{"field": "code", "message": "Field required"}],
)
REFUSED = _error_answer("Refused: see the code and message", "not_found", "Not found.")
OUR_FAULT = _error_answer(
    "Something went wrong on our side",
    "server_error",
    "Something went wrong on our side. Our team has been told.",
)
FILE = {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}


def _wrapped(schema: dict[str, Any], schemas: dict[str, Any]) -> dict[str, Any]:
    properties: dict[str, Any] = {
        "success": {"type": "boolean", "const": True},
        "data": schema or {"type": "null"},
        "error": {"type": "null"},
        "meta": {"type": "null"},
    }
    model = schemas.get(schema.get("$ref", "").rsplit("/", 1)[-1], {}).get("properties", {})
    if model.get("items", {}).get("type") == "array" and "total" in model:
        meta = {key: value for key, value in model.items() if key != "items"}
        if "page_size" in meta:
            meta.setdefault("pages", {"type": "integer"})
        properties["data"] = model["items"]
        properties["meta"] = {"type": "object", "properties": meta}
    return {"type": "object", "required": list(properties), "properties": properties}


def _file_operations(app: FastAPI) -> set[str]:
    """Routes that build their own answer (a download): they return a Response, not a model."""
    files = set()
    for route in iter_route_contexts(app.routes):
        if route.endpoint is None or not hasattr(route, "unique_id"):
            continue  # not an API route, e.g. /openapi.json itself
        answer = inspect.signature(route.endpoint).return_annotation
        if inspect.isclass(answer) and issubclass(answer, Response):
            files.add(route.operation_id or route.unique_id)
    return files


def install_openapi(app: FastAPI) -> None:
    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        spec = get_openapi(title=app.title, version=app.version, description=INTRO, routes=app.routes)
        schemas = spec["components"]["schemas"]
        files = _file_operations(app)
        describe_fields(schemas)
        spec["tags"] = [{"name": name, "description": text} for name, text in GROUPS.items()]
        for address, path in spec["paths"].items():
            for method, operation in path.items():
                operation["summary"] = purpose_of(method, address) or operation["summary"]
                answers = operation["responses"]
                for status, answer in answers.items():
                    content = answer.get("content", {}).get("application/json")
                    if not status.startswith("2") or content is None:
                        continue
                    if operation["operationId"] in files:
                        answer["content"] = FILE
                    else:
                        content["schema"] = _wrapped(content["schema"], schemas)
                if "security" in operation:
                    answers["401"] = NOT_LOGGED_IN
                if "422" in answers:
                    answers["422"] = NOT_VALID
                answers["4XX"] = REFUSED
                answers["500"] = OUR_FAULT
        schemas["ErrorResponse"] = ERROR_SCHEMA
        for unused in ("HTTPValidationError", "ValidationError"):
            schemas.pop(unused, None)
        app.openapi_schema = spec
        return spec

    app.openapi = openapi  # type: ignore[method-assign]
