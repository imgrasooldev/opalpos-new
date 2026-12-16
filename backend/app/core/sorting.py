"""Sorting for list endpoints: ?sort=name (A to Z) or ?sort=-name (Z to A).

Each endpoint names the columns it can sort by; an unknown key falls back to its default order,
so an old link or a typo never breaks a page.
"""

from collections.abc import Mapping
from typing import Annotated, Any

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import ColumnElement, Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

SortParam = Annotated[
    str | None,
    Query(
        max_length=40, pattern=r"^-?[a-z_]+$", description="Column to sort by; a leading - sorts high to low"
    ),
]


def apply_sort[T: Select[Any]](
    query: T,
    sort: str | None,
    columns: Mapping[str, Any],
    default: str,
    *tiebreak: Any,
) -> T:
    """query ordered by the column sort names (nulls always last), then by tiebreak."""
    key = sort if sort and sort.lstrip("-") in columns else default
    column: ColumnElement[Any] = columns[key.lstrip("-")]
    ordered = column.desc() if key.startswith("-") else column.asc()
    return query.order_by(ordered.nulls_last(), *tiebreak)


PageParam = Annotated[int, Query(ge=1, le=100_000)]
PageSizeParam = Annotated[int, Query(ge=1, le=1000)]  # 1000 = "All" in the web pager
SearchParam = Annotated[str | None, Query(max_length=100)]


class ListPage[T](BaseModel):
    """One page of a list, with how many rows match in all."""

    items: list[T]
    total: int
    page: int
    page_size: int


def search_filter(q: str | None, *columns: Any) -> ColumnElement[bool] | None:
    """Every typed word must be in one of the columns (any order, any case)."""
    words = (q or "").split()
    if not words:
        return None
    return and_(
        *(or_(*(column.ilike(f"%{_escape(word)}%", escape="\\") for column in columns)) for word in words)
    )


def _escape(word: str) -> str:
    return word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def page_of(
    session: AsyncSession, query: Select[Any], page: int, page_size: int
) -> tuple[list[Any], int]:
    """The rows of one page and the total count of the (already filtered and sorted) query."""
    total = await session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    rows = list(await session.scalars(query.offset((page - 1) * page_size).limit(page_size)))
    return rows, total
