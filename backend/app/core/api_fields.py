"""What each field means, for the Swagger page: the comment written next to it in its schema class.

So a field is explained in one place, and the page can't fall behind the code. Write these comments for
the people who use the API: everyone can read the page. A comment starting with "Internal:" stays here.
"""

import inspect
import re
from collections.abc import Iterator
from functools import cache
from typing import Any

from pydantic import BaseModel

FIELD = re.compile(r"    (\w+): ")
COMMENT = re.compile(r"    # ?(.*)")
AFTER = re.compile(r"  # (.*)$")
NOT_FOR_READERS = ("Internal:", "type:", "noqa", "-----")
# Python's words, as they are in JSON.
JSON_WORDS = {"None": "null", "True": "true", "False": "false"}


def _models(base: type[BaseModel] = BaseModel) -> Iterator[type[BaseModel]]:
    for model in base.__subclasses__():
        if model.__module__.startswith("app."):
            yield model
        yield from _models(model)


def _text(parts: list[str]) -> str:
    text = " ".join(part for part in parts if part)
    if text.startswith(NOT_FOR_READERS):
        return ""
    return re.sub(r"\b(None|True|False)\b", lambda word: JSON_WORDS[word[0]], text)


@cache
def field_notes(model: type[BaseModel]) -> dict[str, str]:
    """Field -> its comment: the lines right above it, or the one behind it."""
    notes: dict[str, str] = {}
    for parent in reversed(model.__mro__[1:]):
        if issubclass(parent, BaseModel) and parent.__module__.startswith("app."):
            notes |= field_notes(parent)
    above: list[str] = []
    for line in inspect.getsource(model).splitlines():
        if comment := COMMENT.fullmatch(line):
            above.append(comment[1].strip())
            continue
        if field := FIELD.match(line):
            behind = AFTER.search(line)
            if text := _text([*above, behind[1]] if behind else above):
                notes[field[1]] = text
        above = []
    return notes


def describe_fields(schemas: dict[str, Any]) -> None:
    for model in _models():
        # Two classes with one name are listed with their module in front, and one that is both sent
        # and answered is listed twice.
        long_name = f"{model.__module__}.{model.__name__}".replace(".", "__")
        for name in (n + end for n in (model.__name__, long_name) for end in ("", "-Input", "-Output")):
            properties = schemas.get(name, {}).get("properties", {})
            # The short name can be another module's class.
            if not model.model_fields.keys() <= properties.keys():
                continue
            for field, text in field_notes(model).items():
                if field in properties:
                    properties[field].setdefault("description", text)
