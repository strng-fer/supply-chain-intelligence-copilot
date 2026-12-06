"""Response models for analytics/domain endpoints (source of docs/openapi.json)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel

from app.schemas.common import Kpi, Meta


# ---------------------------------------------------------------- /meta

class WarehouseRef(BaseModel):
    id: str
    name: str
    city: str
    region: str


class SupplierRef(BaseModel):
    id: str
    name: str


class DefaultFilters(BaseModel):
    date_from: date
    date_to: date
    max_span_days: int


class MetaResponse(BaseModel):
    meta: Meta
    as_of_date: date
    dataset_name: str | None
    disclaimer: str
    synthetic: bool = True
    default_filters: DefaultFilters
    regions: list[str]
    warehouses: list[WarehouseRef]
    categories: list[str]
    carriers: list[str]
    suppliers: list[SupplierRef]


# ---------------------------------------------------------------- /overview

class TrendPoint(BaseModel):
    day: date
    due: int
    otif: int
    late: int
    otif_pct: float | None
    delay_rate_pct: float | None


class StockoutRow(BaseModel):
    warehouse_id: str
    warehouse_name: str
    region: str
    sku_id: str
    sku_name: str
    category: str
    uom: str
    available_units: int
    safety_stock_units: int
    forecast_7d: int
    confirmed_inbound_7d: int
    projected_available_7d: int
    shortfall_vs_safety: int
    stock_cover_days: float | None
    risk_status: str


class DelayedRow(BaseModel):
    shipment_id: str
    sales_order_id: str
    warehouse_id: str
    warehouse_name: str
    region: str
    destination_city: str
    destination_region: str
    carrier_name: str
    promised_delivery_date: date
    actual_delivery_date: date | None
    status: str
    delay_reason_code: str | None
    delay_days: int
    has_scan_gap: bool


class WarehouseBreakdown(BaseModel):
    warehouse_id: str
    name: str
    region: str
    due: int
    otif: int
    late: int
    otif_pct: float | None
    delay_rate_pct: float | None
    at_risk_count: int
    inventory_value_idr: int


class CategoryMix(BaseModel):
    category: str
    sku_locations: int
    inventory_value_idr: int
    at_risk_count: int


class OverviewResponse(BaseModel):
    meta: Meta
    kpis: dict[str, Kpi]
    otif_trend: list[TrendPoint]
    delay_trend: list[TrendPoint]
    top_stockout: list[StockoutRow]
    top_delayed: list[DelayedRow]
    by_warehouse: list[WarehouseBreakdown]
    category_mix: list[CategoryMix]


# ---------------------------------------------------------------- inventory

class InventoryRiskRow(BaseModel):
    warehouse_id: str
    warehouse_name: str
    region: str
    sku_id: str
    sku_name: str
    category: str
    uom: str
    snapshot_date: date
    on_hand_units: int
    reserved_units: int
    available_units: int
    safety_stock_units: int
    unit_cost_idr: int
    inventory_value_idr: int
    confirmed_inbound_7d: int
    forecast_7d: int
    avg_daily_forecast: float
    stock_cover_days: float | None
    projected_available_7d: int
    shortfall_vs_safety: int
    risk_status: str


class InventoryRiskPage(BaseModel):
    meta: Meta
    summary: dict[str, Kpi]
    items: list[InventoryRiskRow]
    total: int
    page: int
    page_size: int


class SnapshotPoint(BaseModel):
    snapshot_date: date
    on_hand_units: int
    reserved_units: int
    available_units: int
    inbound_open_units: int


class ForecastPoint(BaseModel):
    forecast_date: date
    forecast_qty: int
    forecast_method: str


class InboundLine(BaseModel):
    po_id: str
    po_line_id: str
    supplier_id: str
    supplier_name: str
    ordered_qty: int
    received_qty: int
    outstanding_qty: int
    promised_receipt_date: date
    line_status: str
    po_status: str
    is_overdue: bool
    counts_as_confirmed_7d: bool


class InventoryDetailResponse(BaseModel):
    meta: Meta
    position: InventoryRiskRow
    safety_stock_units: int
    history: list[SnapshotPoint]
    forecast: list[ForecastPoint]
    open_inbound: list[InboundLine]


# ---------------------------------------------------------------- logistics

class StatusCount(BaseModel):
    status: str
    count: int


class CarrierLeadTime(BaseModel):
    carrier_name: str
    due: int
    late: int
    on_time: int
    delivered_count: int
    avg_lead_time_days: float | None
    on_time_pct: float | None
    delay_rate_pct: float | None


class OriginDelay(BaseModel):
    warehouse_id: str
    warehouse_name: str
    region: str
    due: int
    late: int
    avg_delay_days: float | None
    delay_rate_pct: float | None


class DestinationDelay(BaseModel):
    destination_region: str
    due: int
    late: int
    avg_delay_days: float | None
    delay_rate_pct: float | None


class LogisticsCharts(BaseModel):
    by_status: list[StatusCount]
    on_time_trend: list[TrendPoint]
    lead_time_by_carrier: list[CarrierLeadTime]
    delay_by_origin_warehouse: list[OriginDelay]
    delay_by_destination_region: list[DestinationDelay]


class LogisticsSummaryResponse(BaseModel):
    meta: Meta
    kpis: dict[str, Kpi]
    charts: LogisticsCharts


class ShipmentRow(BaseModel):
    shipment_id: str
    sales_order_id: str
    customer_id: str
    warehouse_id: str
    warehouse_name: str
    region: str
    destination_city: str
    destination_region: str
    carrier_name: str
    transport_mode: str
    dispatch_date: date | None
    promised_delivery_date: date
    actual_delivery_date: date | None
    status: str
    delay_reason_code: str | None
    ordered_qty: int
    shipped_qty: int
    delivered_qty: int
    categories: list[str]
    is_cancelled: bool
    is_due: bool
    is_on_time: bool
    is_in_full: bool
    is_otif: bool
    is_late: bool
    delay_days: int
    event_count: int
    has_scan_gap: bool


class ShipmentPage(BaseModel):
    meta: Meta
    items: list[ShipmentRow]
    total: int
    page: int
    page_size: int


class ShipmentLine(BaseModel):
    shipment_line_id: str
    order_line_id: str
    sku_id: str
    sku_name: str
    category: str
    uom: str
    ordered_qty: int
    shipped_qty: int
    delivered_qty: int
    short_qty: int


class ShipmentEvent(BaseModel):
    event_id: str
    event_type: str
    event_timestamp: datetime
    event_location: str
    event_note: str


class ScanGap(BaseModel):
    has_scan_gap: bool
    missing_events: list[str]
    note: str


class OrderReference(BaseModel):
    sales_order_id: str
    order_date: date
    requested_delivery_date: date
    order_status: str
    channel: str
    customer_id: str
    customer_name: str
    customer_type: str
    customer_city: str
    customer_region: str
    service_tier: str


class ShipmentDetailResponse(BaseModel):
    meta: Meta
    shipment: ShipmentRow
    lines: list[ShipmentLine]
    events: list[ShipmentEvent]
    scan_gap: ScanGap
    order_reference: OrderReference | None


# ---------------------------------------------------------------- procurement

class ProcurementSummaryResponse(BaseModel):
    meta: Meta
    kpis: dict[str, Kpi]


class PurchaseOrderRow(BaseModel):
    po_id: str
    supplier_id: str
    supplier_name: str
    warehouse_id: str
    region: str
    status: str
    created_date: date
    requested_receipt_date: date
    line_count: int
    ordered_qty: int
    received_qty: int
    outstanding_qty: int
    promised_receipt_date: date
    last_receipt_date: date | None
    is_overdue: bool
    categories: list[str]


class PurchaseOrderPage(BaseModel):
    meta: Meta
    items: list[PurchaseOrderRow]
    total: int
    page: int
    page_size: int


class PurchaseOrderHeader(BaseModel):
    po_id: str
    supplier_id: str
    supplier_name: str
    supplier_category: str
    warehouse_id: str
    warehouse_name: str
    region: str
    created_date: date
    requested_receipt_date: date
    status: str
    currency: str
    created_by: str


class PurchaseOrderLine(BaseModel):
    po_line_id: str
    line_number: int
    sku_id: str
    sku_name: str
    category: str
    uom: str
    ordered_qty: int
    received_qty: int
    outstanding_qty: int
    unit_cost_idr: int
    promised_receipt_date: date
    actual_receipt_date: date | None
    line_status: str
    is_eligible: bool
    is_on_time: bool
    is_in_full: bool
    lead_time_variance_days: int | None
    is_overdue: bool


class PurchaseOrderTotals(BaseModel):
    line_count: int
    ordered_qty: int
    received_qty: int
    outstanding_qty: int
    overdue_lines: int


class PurchaseOrderDetailResponse(BaseModel):
    meta: Meta
    purchase_order: PurchaseOrderHeader
    lines: list[PurchaseOrderLine]
    totals: PurchaseOrderTotals


# ---------------------------------------------------------------- suppliers

class SupplierScoreRow(BaseModel):
    supplier_id: str
    supplier_name: str
    supplier_category: str
    region: str
    po_count: int
    eligible_lines: int
    on_time_lines: int
    in_full_lines: int
    otd_pct: float | None
    in_full_pct: float | None
    avg_lead_time_variance_days: float | None
    avg_delay_days: float | None
    short_receipt_qty: int
    score_band: str


class ScorecardPopulation(BaseModel):
    suppliers: int
    suppliers_with_eligible_lines: int
    eligible_lines: int


class ScorecardResponse(BaseModel):
    meta: Meta
    items: list[SupplierScoreRow]
    total: int
    population: ScorecardPopulation
    thresholds: dict[str, Any]
    note: str
