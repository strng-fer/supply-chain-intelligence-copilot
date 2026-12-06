from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas.common import FilterParams


class WeeklyReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filters: FilterParams | None = None
    compare: bool = True


class ReportPeriod(BaseModel):
    date_from: date
    date_to: date
    days: int


class ReportKpi(BaseModel):
    key: str
    label: str
    unit: str
    current: float | int | None
    previous: float | int | None
    abs_change: float | None
    rel_change: float | None
    numerator: float | int | None
    denominator: int | None
    status: str
    definition: str | None = None
    note: str | None = None


class ReportExceptions(BaseModel):
    stockout_risk: list[dict[str, Any]]
    late_shipments: list[dict[str, Any]]
    poor_suppliers: list[dict[str, Any]]


class ReportContent(BaseModel):
    report_id: str | None
    type: str
    title: str
    period: ReportPeriod
    comparison_period: ReportPeriod | None
    filters: dict[str, Any]
    generated_at: str
    as_of_date: date
    data_freshness: dict[str, Any]
    kpis: list[ReportKpi]
    exceptions: ReportExceptions
    summary_bullets: list[str]
    hypotheses: list[Any]
    follow_ups: list[str]
    disclaimer: str
    synthetic: bool = True


class UserRef(BaseModel):
    id: int
    username: str
    display_name: str


class ReportSummary(BaseModel):
    id: UUID
    title: str
    period_from: date
    period_to: date
    filters: dict[str, Any]
    created_at: datetime
    created_by: UserRef


class ReportDetail(ReportSummary):
    content: ReportContent


class ReportPage(BaseModel):
    items: list[ReportSummary]
    total: int
    page: int
    page_size: int
