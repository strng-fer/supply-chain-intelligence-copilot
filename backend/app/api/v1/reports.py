from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.analytics.filters import resolve_filters
from app.analytics.query import Pagination
from app.api.deps import AnalystUser, DbSession, pagination
from app.audit import record_event
from app.core.errors import not_found
from app.reports import repository as repo
from app.reports.builder import WEEKLY_DAYS, build_weekly_report
from app.reports.export import to_csv, to_markdown, to_pdf
from app.schemas.common import ERROR_RESPONSES
from app.schemas.reports import ReportDetail, ReportPage, WeeklyReportRequest

router = APIRouter(prefix="/reports", tags=["reports"], responses=ERROR_RESPONSES)


def _detail(row: dict) -> dict:
    return {
        "id": row["id"], "title": row["title"], "period_from": row["period_from"], "period_to": row["period_to"],
        "filters": row["filters"], "created_at": row["created_at"],
        "created_by": {"id": row["created_by_id"], "username": row["created_by_username"],
                       "display_name": row["created_by_name"]},
        **({"content": row["content"]} if "content" in row else {}),
    }


def _load(session, report_id: uuid.UUID) -> dict:
    row = repo.get_report(session, report_id)
    if row is None:
        raise not_found("Report not found", {"report_id": str(report_id)})
    return row


def _create_and_store_weekly(body: WeeklyReportRequest, session: DbSession, user: AnalystUser) -> tuple[uuid.UUID, dict]:
    fp = body.filters
    f = resolve_filters(
        session,
        date_from=fp.date_from if fp else None, date_to=fp.date_to if fp else None,
        region=fp.region if fp else None, warehouse_id=fp.warehouse_id if fp else None,
        category=fp.category if fp else None, default_days=WEEKLY_DAYS,
    )
    report_id = uuid.uuid4()
    content = repo.jsonable(build_weekly_report(session, f, compare=body.compare, report_id=report_id))
    repo.insert_report(session, report_id, user.id, content)
    record_event(session, event_type="report.generate", user=user, resource=f"report:{report_id}", action="create",
                 details={"filters": content["filters"], "compare": body.compare})
    return report_id, content


def _report_filename(content: dict, report_id: uuid.UUID, ext: str) -> str:
    return f"weekly-report-{content['period']['date_to']}-{str(report_id)[:8]}.{ext}"


@router.post("/weekly", response_model=ReportDetail, status_code=201,
             summary="Generate and save a weekly report (default: 7 days ending AS_OF, vs preceding 7 days)")
def create_weekly_report(body: WeeklyReportRequest, session: DbSession, user: AnalystUser) -> dict:
    report_id, _content = _create_and_store_weekly(body, session, user)
    return _detail(_load(session, report_id))


@router.post(
    "/weekly/pdf",
    summary="Generate, save, and directly export a weekly report as PDF",
    responses={200: {"content": {"application/pdf": {}}}},
    response_class=Response,
)
def create_and_export_weekly_pdf(body: WeeklyReportRequest, session: DbSession, user: AnalystUser) -> Response:
    report_id, content = _create_and_store_weekly(body, session, user)
    pdf_bytes = to_pdf(content)
    record_event(session, event_type="report.export", user=user, resource=f"report:{report_id}", action="export",
                 details={"format": "pdf", "direct": True})
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{_report_filename(content, report_id, "pdf")}"',
            "X-Report-Id": str(report_id),
        },
    )


@router.get("", response_model=ReportPage, summary="List saved reports")
def list_reports(
    session: DbSession,
    _user: AnalystUser,
    page: Annotated[Pagination, Depends(pagination(repo.REPORT_SORTS, "created_at", "desc"))],
) -> dict:
    items, total = repo.list_reports(session, page)
    return {"items": [_detail(r) for r in items], "total": total, "page": page.page, "page_size": page.page_size}


@router.get("/{report_id}", response_model=ReportDetail, summary="Fetch a saved report")
def get_report(report_id: uuid.UUID, session: DbSession, _user: AnalystUser) -> dict:
    return _detail(_load(session, report_id))


@router.get(
    "/{report_id}/export",
    summary="Export a saved report as Markdown, CSV, or PDF",
    responses={200: {"content": {"text/markdown": {}, "text/csv": {}, "application/pdf": {}}}},
    response_class=Response,
)
def export_report(
    report_id: uuid.UUID,
    session: DbSession,
    user: AnalystUser,
    format: Annotated[Literal["md", "csv", "pdf"], Query()] = "md",
) -> Response:
    row = _load(session, report_id)
    content = row["content"]
    body: str | bytes
    if format == "csv":
        body, media = to_csv(content), "text/csv; charset=utf-8"
    elif format == "pdf":
        body, media = to_pdf(content), "application/pdf"
    else:
        body, media = to_markdown(content), "text/markdown; charset=utf-8"
    filename = _report_filename(content, report_id, format)
    record_event(session, event_type="report.export", user=user, resource=f"report:{report_id}", action="export",
                 details={"format": format})
    return Response(content=body, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
