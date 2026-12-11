"""A saved dashboard: which cards, in what order, how wide, and which are hidden."""

from typing import Literal

from pydantic import BaseModel, Field


class WidgetSlot(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]{1,40}$")
    size: Literal["third", "half", "full"]
    hidden: bool = False


class DashboardLayout(BaseModel):
    """`widgets` None means the default layout (also how "Reset" is saved)."""

    widgets: list[WidgetSlot] | None = Field(default=None, max_length=60)
