"""Shared response/request models (CONTRACTS §4–§5)."""
from __future__ import annotations

from datetime import date
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class FilterParams(BaseModel):
    """Filter object used in request bodies (reports, Copilot). Same semantics as query filters."""

    model_config = ConfigDict(extra="forbid")

    date_from: date | None = None
    date_to: date | None = None
    region: str | None = Field(default=None, max_length=64)
    warehouse_id: str | None = Field(default=None, max_length=64)
    category: str | None = Field(default=None, max_length=64)


class AppliedFilters(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    region: str | None = None
    warehouse_id: str | None = None
    category: str | None = None


class Meta(BaseModel):
    as_of_date: date | None
    filters: dict[str, Any]
    synthetic: Literal[True] = True
    generated_at: str


class Kpi(BaseModel):
    key: str
    label: str
    value: float | int | None
    unit: Literal["%", "IDR", "count", "days"]
    numerator: float | int | None
    denominator: int | None
    status: Literal["ok", "na"]
    definition: str


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Any = None
    request_id: str | None = None


class ErrorEnvelope(BaseModel):
    error: ErrorBody


ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope, "description": "UNAUTHORIZED"},
    403: {"model": ErrorEnvelope, "description": "FORBIDDEN"},
    404: {"model": ErrorEnvelope, "description": "NOT_FOUND"},
    422: {"model": ErrorEnvelope, "description": "VALIDATION_ERROR"},
    500: {"model": ErrorEnvelope, "description": "INTERNAL_ERROR"},
}
