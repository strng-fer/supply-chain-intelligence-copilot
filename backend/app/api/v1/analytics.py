"""Read-only analytics/domain routers (VIEWER+): meta, overview, inventory, logistics, procurement, suppliers."""
from __future__ import annotations

from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query

from app.analytics.filters import DEFAULT_WINDOW_DAYS, MAX_SPAN_DAYS, as_of_date
from app.analytics.overview import build_meta, overview
from app.analytics.query import Pagination
from app.analytics.scorecard import THRESHOLDS, scorecard_population, supplier_scorecard
from app.api.deps import DbSession, FiltersDep, ViewerUser, pagination
from app.core.errors import validation_error
from app.domain import inventory as inv
from app.domain import logistics as lg
from app.domain import procurement as pr
from app.domain.reference import dataset_metadata, disclaimer_text, reference_data
from app.schemas.analytics import (
    InventoryDetailResponse,
    InventoryRiskPage,
    LogisticsSummaryResponse,
    MetaResponse,
    OverviewResponse,
    ProcurementSummaryResponse,
    PurchaseOrderDetailResponse,
    PurchaseOrderPage,
    ScorecardResponse,
    ShipmentDetailResponse,
    ShipmentPage,
)
from app.schemas.common import ERROR_RESPONSES

router = APIRouter(responses=ERROR_RESPONSES)

IdPath = Annotated[str, Path(min_length=1, max_length=64)]


@router.get("/meta", response_model=MetaResponse, tags=["meta"], summary="AS_OF, disclaimer and filter options")
def get_meta(session: DbSession, _user: ViewerUser) -> dict:
    as_of = as_of_date(session)
    metadata = dataset_metadata(session)
    return {
        "meta": build_meta(None, as_of=as_of, filters={}),
        "as_of_date": as_of,
        "dataset_name": metadata.get("dataset_name"),
        "disclaimer": disclaimer_text(metadata),
        "synthetic": True,
        "default_filters": {
            "date_from": as_of - timedelta(days=DEFAULT_WINDOW_DAYS - 1),
            "date_to": as_of,
            "max_span_days": MAX_SPAN_DAYS,
        },
        **reference_data(session),
    }


@router.get("/overview", response_model=OverviewResponse, tags=["overview"], summary="Overview KPIs, trends, exceptions")
def get_overview(session: DbSession, _user: ViewerUser, f: FiltersDep) -> dict:
    return overview(session, f)


# ---------------------------------------------------------------- inventory

@router.get("/inventory/risks", response_model=InventoryRiskPage, tags=["inventory"],
            summary="7-day inventory risk per SKU-location (at AS_OF)")
def get_inventory_risks(
    session: DbSession,
    _user: ViewerUser,
    f: FiltersDep,
    page: Annotated[Pagination, Depends(pagination(inv.RISK_SORTS, "risk", "asc"))],
    risk_status: Annotated[Literal["CRITICAL", "AT_RISK", "OK"] | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=100, description="SKU id/name search")] = None,
) -> dict:
    result = inv.list_risks(session, f, page, risk_status=risk_status, q=(q or "").strip() or None)
    return {"meta": build_meta(f), **result, "page": page.page, "page_size": page.page_size}


@router.get("/inventory/{warehouse_id}/{sku_id}", response_model=InventoryDetailResponse, tags=["inventory"],
            summary="SKU-location detail: risk, 30-day history, 14-day forecast, open inbound")
def get_inventory_detail(session: DbSession, _user: ViewerUser, warehouse_id: IdPath, sku_id: IdPath) -> dict:
    as_of = as_of_date(session)
    detail = inv.sku_location_detail(session, warehouse_id, sku_id, as_of)
    return {"meta": build_meta(None, as_of=as_of, filters={"warehouse_id": warehouse_id, "sku_id": sku_id}), **detail}


# ---------------------------------------------------------------- logistics

@router.get("/logistics/summary", response_model=LogisticsSummaryResponse, tags=["logistics"])
def get_logistics_summary(session: DbSession, _user: ViewerUser, f: FiltersDep) -> dict:
    return {"meta": build_meta(f), **lg.logistics_summary(session, f)}


@router.get("/logistics/shipments", response_model=ShipmentPage, tags=["logistics"])
def get_shipments(
    session: DbSession,
    _user: ViewerUser,
    f: FiltersDep,
    page: Annotated[Pagination, Depends(pagination(lg.SHIPMENT_SORTS, "promised_delivery_date", "desc"))],
    status: Annotated[Literal["PENDING", "IN_TRANSIT", "DELIVERED", "DELAYED", "CANCELLED"] | None, Query()] = None,
    carrier: Annotated[str | None, Query(max_length=64)] = None,
    late_only: bool = False,
) -> dict:
    carrier = (carrier or "").strip() or None
    if carrier and not lg.carrier_exists(session, carrier):
        raise validation_error("Invalid filters", [{"field": "carrier", "msg": "unknown carrier"}])
    items, total = lg.list_shipments(session, f, page, status=status, carrier=carrier, late_only=late_only)
    return {"meta": build_meta(f), "items": items, "total": total, "page": page.page, "page_size": page.page_size}


@router.get("/logistics/shipments/{shipment_id}", response_model=ShipmentDetailResponse, tags=["logistics"])
def get_shipment(session: DbSession, _user: ViewerUser, shipment_id: IdPath) -> dict:
    as_of = as_of_date(session)
    return {"meta": build_meta(None, as_of=as_of, filters={"shipment_id": shipment_id}),
            **lg.shipment_detail(session, shipment_id)}


# ---------------------------------------------------------------- procurement

@router.get("/procurement/summary", response_model=ProcurementSummaryResponse, tags=["procurement"])
def get_procurement_summary(session: DbSession, _user: ViewerUser, f: FiltersDep) -> dict:
    return {"meta": build_meta(f), **pr.procurement_summary(session, f)}


@router.get("/procurement/purchase-orders", response_model=PurchaseOrderPage, tags=["procurement"])
def get_purchase_orders(
    session: DbSession,
    _user: ViewerUser,
    f: FiltersDep,
    page: Annotated[Pagination, Depends(pagination(pr.PO_SORTS, "promised_receipt_date", "desc"))],
    status: Annotated[Literal["APPROVED", "IN_TRANSIT", "PARTIALLY_RECEIVED", "RECEIVED", "OVERDUE", "CANCELLED"] | None,
                      Query()] = None,
    supplier_id: Annotated[str | None, Query(max_length=64)] = None,
    overdue_only: bool = False,
) -> dict:
    supplier_id = (supplier_id or "").strip() or None
    if supplier_id and not pr.supplier_exists(session, supplier_id):
        raise validation_error("Invalid filters", [{"field": "supplier_id", "msg": "unknown supplier_id"}])
    items, total = pr.list_purchase_orders(session, f, page, status=status, supplier_id=supplier_id,
                                           overdue_only=overdue_only)
    return {"meta": build_meta(f), "items": items, "total": total, "page": page.page, "page_size": page.page_size}


@router.get("/procurement/purchase-orders/{po_id}", response_model=PurchaseOrderDetailResponse, tags=["procurement"])
def get_purchase_order(session: DbSession, _user: ViewerUser, po_id: IdPath) -> dict:
    as_of = as_of_date(session)
    return {"meta": build_meta(None, as_of=as_of, filters={"po_id": po_id}), **pr.purchase_order_detail(session, po_id)}


# ---------------------------------------------------------------- suppliers

@router.get("/suppliers/scorecard", response_model=ScorecardResponse, tags=["suppliers"],
            summary="Supplier OTD / in-full and DEC-004 score band under active filters")
def get_scorecard(session: DbSession, _user: ViewerUser, f: FiltersDep) -> dict:
    rows = supplier_scorecard(session, f)
    return {
        "meta": build_meta(f),
        "items": rows,
        "total": len(rows),
        "population": scorecard_population(rows),
        "thresholds": THRESHOLDS,
        "note": "Score band is a prioritisation aid computed from documented thresholds, not a vendor rating.",
    }
