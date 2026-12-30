"""One shape for every JSON answer.

Good:  {"success": true, "data": ...}, and for a list with pages {"success": true, "data": [...], "meta": {...}}
Bad:   {"success": false, "error": {"code": ..., "message": ..., "details": [...]}} (app.core.errors)

Routes keep returning their own models; EnvelopeResponse (the app's default response class) wraps them.
Files (CSV, zip, images) and 204 answers have no JSON body, so they stay as they are.
"""

import math
from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse

from app.core.api_fields import describe_fields
from app.core.api_purposes import GROUPS, purpose_of

# The top of the Swagger page.
INTRO = """Every JSON answer has one shape.

- Good: `{"success": true, "data": ...}`. A list with pages also has `"meta"` (total, page, page_size, pages).
- Bad: `{"success": false, "error": {"code": ..., "message": ..., "details": [...]}}`. Go by `code`; show `message`.

Files (CSV, zip, images) and 204 answers have no JSON body.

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
        return {"success": True, "data": content}
    meta = {key: value for key, value in content.items() if key != "items"}
    if meta.get("page_size") and "pages" not in meta:
        meta["pages"] = max(1, math.ceil(meta["total"] / meta["page_size"]))
    return {"success": True, "data": content["items"], "meta": meta}


class EnvelopeResponse(JSONResponse):
    def render(self, content: Any) -> bytes:
        return super().render(envelope(content))


# ---------- the same shapes in the API docs ----------

ERROR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["success", "error"],
    "properties": {
        "success": {"type": "boolean", "const": False},
        "error": {
            "type": "object",
            "required": ["code", "message"],
            "properties": {
                "code": {"type": "string", "description": "For the program: never changes for one problem"},
                "message": {"type": "string", "description": "For the person using the app"},
                "details": {
                    "type": "array",
                    "description": "Which fields are wrong (only with validation_error)",
                    "items": {
                        "type": "object",
                        "properties": {"field": {"type": "string"}, "message": {"type": "string"}},
                    },
                },
            },
        },
    },
}


def _error_answer(description: str, code: str, message: str, details: Any = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if details:
        error["details"] = details
    return {
        "description": description,
        "content": {
            "application/json": {
                "schema": {"$ref": "#/components/schemas/ErrorResponse"},
                "example": {"success": False, "error": error},
            }
        },
    }


NOT_LOGGED_IN = _error_answer("Not logged in", "not_authenticated", "Please log in.")
NOT_VALID = _error_answer(
    "Some fields are not valid",
    "validation_error",
    "Some fields are not valid.",
    [{"field": "code", "message": "Field required"}],
)
REFUSED = _error_answer("Refused: see the code and message", "not_found", "Not found.")
OUR_FAULT = _error_answer(
    "Something went wrong on our side",
    "server_error",
    "Something went wrong on our side. Our team has been told.",
)
FILE = {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}


def _wrapped(schema: dict[str, Any], schemas: dict[str, Any]) -> dict[str, Any]:
    properties: dict[str, Any] = {"success": {"type": "boolean", "const": True}, "data": schema}
    model = schemas.get(schema.get("$ref", "").rsplit("/", 1)[-1], {}).get("properties", {})
    if model.get("items", {}).get("type") == "array" and "total" in model:
        meta = {key: value for key, value in model.items() if key != "items"}
        if "page_size" in meta:
            meta.setdefault("pages", {"type": "integer"})
        properties["data"] = model["items"]
        properties["meta"] = {"type": "object", "properties": meta}
    return {"type": "object", "required": list(properties), "properties": properties}


def install_openapi(app: FastAPI) -> None:
    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        spec = get_openapi(title=app.title, version=app.version, description=INTRO, routes=app.routes)
        schemas = spec["components"]["schemas"]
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
                    if content["schema"]:
                        content["schema"] = _wrapped(content["schema"], schemas)
                    else:
                        answer["content"] = FILE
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
