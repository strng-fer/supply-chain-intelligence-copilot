-- 004: analytics functions and views (CONTRACTS §3, KPI source of truth).
-- AS_OF = analytics.as_of_date() = ops.dataset_metadata['as_of_date'] (DEC-006).
-- Views evaluate AS_OF once through a one-row CTE.

-- SECURITY DEFINER so scic_reader can resolve AS_OF without any ops privilege.
CREATE OR REPLACE FUNCTION analytics.as_of_date()
RETURNS date
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT (value #>> '{}')::date
    FROM ops.dataset_metadata
    WHERE key = 'as_of_date'
$$;

-- Supplier score band (DEC-004). Percentages are 0..100, unrounded.
CREATE OR REPLACE FUNCTION analytics.score_band(otd_pct numeric, in_full_pct numeric, eligible_lines bigint)
RETURNS text
LANGUAGE sql
IMMUTABLE
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT CASE
        WHEN coalesce(eligible_lines, 0) = 0 THEN 'NA'
        WHEN otd_pct >= 90 AND in_full_pct >= 95 THEN 'GOOD'
        WHEN otd_pct >= 75 AND in_full_pct >= 85 THEN 'WATCH'
        ELSE 'POOR'
    END
$$;

-- Drop in dependency order so column changes re-apply cleanly.
DROP VIEW IF EXISTS analytics.v_daily_kpi_trend;
DROP VIEW IF EXISTS analytics.v_po_open_risk;
DROP VIEW IF EXISTS analytics.v_supplier_scorecard;
DROP VIEW IF EXISTS analytics.v_inventory_risk_7d;
DROP VIEW IF EXISTS analytics.v_inventory_latest;
DROP VIEW IF EXISTS analytics.v_po_line_performance;
DROP VIEW IF EXISTS analytics.v_shipment_performance;

-- ------------------------------------------------ v_shipment_performance
CREATE VIEW analytics.v_shipment_performance AS
WITH asof AS (
    SELECT analytics.as_of_date() AS d
),
line_totals AS (
    SELECT
        sl.shipment_id,
        sum(sl.ordered_qty)::bigint   AS ordered_qty,
        sum(sl.shipped_qty)::bigint   AS shipped_qty,
        sum(sl.delivered_qty)::bigint AS delivered_qty,
        array_agg(DISTINCT p.category ORDER BY p.category) AS categories
    FROM ops.shipment_lines sl
    JOIN ops.products p ON p.sku_id = sl.sku_id
    GROUP BY sl.shipment_id
),
event_totals AS (
    SELECT
        shipment_id,
        count(*)::integer                              AS event_count,
        bool_or(event_type = 'DISPATCHED')             AS has_dispatched,
        bool_or(event_type = 'OUT_FOR_DELIVERY')       AS has_out_for_delivery
    FROM ops.shipment_events
    GROUP BY shipment_id
),
base AS (
    SELECT
        s.shipment_id,
        s.sales_order_id,
        so.customer_id,
        s.warehouse_id,
        w.warehouse_name,
        w.region,
        s.destination_city,
        s.destination_region,
        s.carrier_name,
        s.transport_mode,
        s.dispatch_date,
        s.promised_delivery_date,
        s.actual_delivery_date,
        s.status,
        s.delay_reason_code,
        coalesce(lt.ordered_qty, 0)::bigint   AS ordered_qty,
        coalesce(lt.shipped_qty, 0)::bigint   AS shipped_qty,
        coalesce(lt.delivered_qty, 0)::bigint AS delivered_qty,
        coalesce(lt.categories, ARRAY[]::text[]) AS categories,
        (s.status = 'CANCELLED' OR so.order_status = 'CANCELLED') AS is_cancelled,
        coalesce(et.event_count, 0)           AS event_count,
        coalesce(et.has_dispatched, false)    AS has_dispatched,
        coalesce(et.has_out_for_delivery, false) AS has_out_for_delivery,
        a.d AS as_of
    FROM ops.shipments s
    CROSS JOIN asof a
    JOIN ops.sales_orders so ON so.sales_order_id = s.sales_order_id
    JOIN ops.warehouses w    ON w.warehouse_id = s.warehouse_id
    LEFT JOIN line_totals lt  ON lt.shipment_id = s.shipment_id
    LEFT JOIN event_totals et ON et.shipment_id = s.shipment_id
),
flags AS (
    SELECT
        b.*,
        (NOT b.is_cancelled
            AND (b.actual_delivery_date IS NOT NULL OR b.promised_delivery_date < b.as_of)) AS is_due,
        (b.actual_delivery_date IS NOT NULL
            AND b.actual_delivery_date <= b.promised_delivery_date)                      AS is_on_time,
        (b.delivered_qty = b.ordered_qty)                                                AS is_in_full
    FROM base b
)
SELECT
    f.shipment_id,
    f.sales_order_id,
    f.customer_id,
    f.warehouse_id,
    f.warehouse_name,
    f.region,
    f.destination_city,
    f.destination_region,
    f.carrier_name,
    f.transport_mode,
    f.dispatch_date,
    f.promised_delivery_date,
    f.actual_delivery_date,
    f.status,
    f.delay_reason_code,
    f.ordered_qty,
    f.shipped_qty,
    f.delivered_qty,
    f.categories,
    f.is_cancelled,
    f.is_due,
    f.is_on_time,
    f.is_in_full,
    (f.is_due AND f.is_on_time AND f.is_in_full) AS is_otif,
    (f.is_due AND NOT f.is_on_time)              AS is_late,
    CASE WHEN f.is_due AND NOT f.is_on_time
         THEN greatest(coalesce(f.actual_delivery_date, f.as_of) - f.promised_delivery_date, 0)
         ELSE 0
    END::integer AS delay_days,
    f.event_count,
    (   (f.status IN ('IN_TRANSIT', 'DELAYED', 'DELIVERED') AND NOT f.has_dispatched)
     OR (f.status = 'DELIVERED' AND NOT f.has_out_for_delivery)) AS has_scan_gap
FROM flags f;

-- ------------------------------------------------ v_po_line_performance
CREATE VIEW analytics.v_po_line_performance AS
WITH asof AS (
    SELECT analytics.as_of_date() AS d
),
base AS (
    SELECT
        pol.po_line_id,
        pol.po_id,
        po.supplier_id,
        sup.supplier_name,
        po.warehouse_id,
        w.region,
        pol.sku_id,
        p.category,
        pol.ordered_qty,
        pol.received_qty,
        CASE WHEN pol.line_status = 'CANCELLED' OR po.status = 'CANCELLED' THEN 0
             ELSE greatest(pol.ordered_qty - pol.received_qty, 0)
        END::integer AS outstanding_qty,
        pol.promised_receipt_date,
        pol.actual_receipt_date,
        pol.line_status,
        po.status AS po_status,
        (pol.line_status = 'CANCELLED' OR po.status = 'CANCELLED') AS is_cancelled,
        a.d AS as_of
    FROM ops.purchase_order_lines pol
    CROSS JOIN asof a
    JOIN ops.purchase_orders po ON po.po_id = pol.po_id
    JOIN ops.suppliers sup      ON sup.supplier_id = po.supplier_id
    JOIN ops.warehouses w       ON w.warehouse_id = po.warehouse_id
    JOIN ops.products p         ON p.sku_id = pol.sku_id
)
SELECT
    b.po_line_id,
    b.po_id,
    b.supplier_id,
    b.supplier_name,
    b.warehouse_id,
    b.region,
    b.sku_id,
    b.category,
    b.ordered_qty,
    b.received_qty,
    b.outstanding_qty,
    b.promised_receipt_date,
    b.actual_receipt_date,
    b.line_status,
    b.po_status,
    b.is_cancelled,
    (NOT b.is_cancelled
        AND (b.actual_receipt_date IS NOT NULL OR b.promised_receipt_date < b.as_of)) AS is_eligible,
    (b.actual_receipt_date IS NOT NULL
        AND b.actual_receipt_date <= b.promised_receipt_date)                        AS is_on_time,
    (b.received_qty >= b.ordered_qty)                                                AS is_in_full,
    (b.actual_receipt_date - b.promised_receipt_date)                                AS lead_time_variance_days
FROM base b;

-- ------------------------------------------------- v_supplier_scorecard
CREATE VIEW analytics.v_supplier_scorecard AS
WITH asof AS (
    SELECT analytics.as_of_date() AS d
),
elig AS (
    SELECT
        l.*,
        greatest(coalesce(l.actual_receipt_date, a.d) - l.promised_receipt_date, 0) AS delay_days
    FROM analytics.v_po_line_performance l
    CROSS JOIN asof a
    WHERE l.is_eligible
),
agg AS (
    SELECT
        s.supplier_id,
        count(DISTINCT e.po_id)                                   AS po_count,
        count(e.po_line_id)                                       AS eligible_lines,
        count(e.po_line_id) FILTER (WHERE e.is_on_time)           AS on_time_lines,
        count(e.po_line_id) FILTER (WHERE e.is_in_full)           AS in_full_lines,
        avg(e.lead_time_variance_days)                            AS avg_lead_time_variance_days,
        avg(e.delay_days)                                         AS avg_delay_days,
        coalesce(sum(greatest(e.ordered_qty - e.received_qty, 0)), 0)::bigint AS short_receipt_qty
    FROM ops.suppliers s
    LEFT JOIN elig e ON e.supplier_id = s.supplier_id
    GROUP BY s.supplier_id
),
pct AS (
    SELECT
        g.*,
        100.0 * g.on_time_lines / nullif(g.eligible_lines, 0) AS otd_raw,
        100.0 * g.in_full_lines / nullif(g.eligible_lines, 0) AS in_full_raw
    FROM agg g
)
SELECT
    s.supplier_id,
    s.supplier_name,
    s.supplier_category,
    s.region,
    p.po_count,
    p.eligible_lines,
    p.on_time_lines,
    p.in_full_lines,
    round(p.otd_raw, 2)                         AS otd_pct,
    round(p.in_full_raw, 2)                     AS in_full_pct,
    round(p.avg_lead_time_variance_days, 2)     AS avg_lead_time_variance_days,
    round(p.avg_delay_days, 2)                  AS avg_delay_days,
    p.short_receipt_qty,
    analytics.score_band(p.otd_raw, p.in_full_raw, p.eligible_lines) AS score_band
FROM ops.suppliers s
JOIN pct p ON p.supplier_id = s.supplier_id;

-- --------------------------------------------------- v_inventory_latest
CREATE VIEW analytics.v_inventory_latest AS
WITH asof AS (
    SELECT analytics.as_of_date() AS d
),
latest AS (
    SELECT DISTINCT ON (i.warehouse_id, i.sku_id)
        i.*
    FROM ops.inventory_snapshots i
    CROSS JOIN asof a
    WHERE i.snapshot_date <= a.d
    ORDER BY i.warehouse_id, i.sku_id, i.snapshot_date DESC
)
SELECT
    l.warehouse_id,
    w.warehouse_name,
    w.region,
    l.sku_id,
    p.sku_name,
    p.category,
    p.uom,
    l.snapshot_date,
    l.on_hand_units,
    l.reserved_units,
    l.available_units,
    p.safety_stock_units,
    p.unit_cost_idr,
    (l.on_hand_units::bigint * p.unit_cost_idr)::bigint AS inventory_value_idr
FROM latest l
JOIN ops.warehouses w ON w.warehouse_id = l.warehouse_id
JOIN ops.products p   ON p.sku_id = l.sku_id;

-- -------------------------------------------------- v_inventory_risk_7d
CREATE VIEW analytics.v_inventory_risk_7d AS
WITH asof AS (
    SELECT analytics.as_of_date() AS d
),
inbound AS (
    -- Confirmed inbound from PO lines only; never inventory_snapshots.inbound_open_units.
    SELECT
        po.warehouse_id,
        pol.sku_id,
        sum(greatest(pol.ordered_qty - pol.received_qty, 0))::bigint AS qty
    FROM ops.purchase_order_lines pol
    JOIN ops.purchase_orders po ON po.po_id = pol.po_id
    CROSS JOIN asof a
    WHERE pol.line_status IN ('OPEN', 'IN_TRANSIT', 'PARTIAL')
      AND po.status <> 'CANCELLED'
      AND pol.promised_receipt_date >  a.d
      AND pol.promised_receipt_date <= a.d + 7
    GROUP BY po.warehouse_id, pol.sku_id
),
forecast AS (
    SELECT
        f.warehouse_id,
        f.sku_id,
        sum(f.forecast_qty)::bigint AS qty
    FROM ops.demand_forecasts f
    CROSS JOIN asof a
    WHERE f.forecast_date BETWEEN a.d + 1 AND a.d + 7
    GROUP BY f.warehouse_id, f.sku_id
),
calc AS (
    SELECT
        l.*,
        coalesce(i.qty, 0)::bigint AS confirmed_inbound_7d,
        coalesce(f.qty, 0)::bigint AS forecast_7d
    FROM analytics.v_inventory_latest l
    LEFT JOIN inbound i  ON i.warehouse_id = l.warehouse_id AND i.sku_id = l.sku_id
    LEFT JOIN forecast f ON f.warehouse_id = l.warehouse_id AND f.sku_id = l.sku_id
),
proj AS (
    SELECT
        c.*,
        (c.available_units + c.confirmed_inbound_7d - c.forecast_7d)::bigint AS projected_available_7d
    FROM calc c
)
SELECT
    p.warehouse_id,
    p.warehouse_name,
    p.region,
    p.sku_id,
    p.sku_name,
    p.category,
    p.uom,
    p.snapshot_date,
    p.on_hand_units,
    p.reserved_units,
    p.available_units,
    p.safety_stock_units,
    p.unit_cost_idr,
    p.inventory_value_idr,
    p.confirmed_inbound_7d,
    p.forecast_7d,
    round(p.forecast_7d / 7.0, 2) AS avg_daily_forecast,
    CASE WHEN p.forecast_7d = 0 THEN NULL
         ELSE round(p.available_units * 7.0 / p.forecast_7d, 2)
    END AS stock_cover_days,
    p.projected_available_7d,
    (p.projected_available_7d - p.safety_stock_units)::bigint AS shortfall_vs_safety,
    CASE WHEN p.projected_available_7d < 0                    THEN 'CRITICAL'
         WHEN p.projected_available_7d < p.safety_stock_units THEN 'AT_RISK'
         ELSE 'OK'
    END AS risk_status
FROM proj p;

-- ------------------------------------------------------- v_po_open_risk
CREATE VIEW analytics.v_po_open_risk AS
SELECT
    l.*,
    (l.promised_receipt_date < analytics.as_of_date() AND l.outstanding_qty > 0) AS is_overdue
FROM analytics.v_po_line_performance l
WHERE l.line_status NOT IN ('RECEIVED', 'CANCELLED')
  AND NOT l.is_cancelled;

-- ---------------------------------------------------- v_daily_kpi_trend
-- Non-cancelled shipments only (cancelled are outside every KPI cohort).
CREATE VIEW analytics.v_daily_kpi_trend AS
SELECT
    sp.promised_delivery_date                       AS day,
    sp.warehouse_id,
    sp.region,
    count(*) FILTER (WHERE sp.is_due)::integer      AS due_count,
    count(*) FILTER (WHERE sp.is_otif)::integer     AS otif_count,
    count(*) FILTER (WHERE sp.is_late)::integer     AS late_count,
    sum(sp.ordered_qty)::bigint                     AS ordered_qty,
    sum(sp.delivered_qty)::bigint                   AS delivered_qty
FROM analytics.v_shipment_performance sp
WHERE NOT sp.is_cancelled
GROUP BY sp.promised_delivery_date, sp.warehouse_id, sp.region;
