-- 002: operational tables, one per CSV, same column names (DATA_DICTIONARY §3).

CREATE TABLE IF NOT EXISTS ops.warehouses (
    warehouse_id    text PRIMARY KEY,
    warehouse_name  text NOT NULL,
    city            text NOT NULL,
    province        text NOT NULL,
    region          text NOT NULL,
    warehouse_type  text NOT NULL,
    capacity_units  integer NOT NULL CHECK (capacity_units >= 0),
    is_active       boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS ops.products (
    sku_id                  text PRIMARY KEY,
    sku_name                text NOT NULL,
    brand_name              text NOT NULL,
    category                text NOT NULL,
    subcategory             text NOT NULL,
    uom                     text NOT NULL,
    unit_cost_idr           bigint NOT NULL CHECK (unit_cost_idr >= 0),
    unit_price_idr          bigint NOT NULL CHECK (unit_price_idr >= 0),
    shelf_life_days         integer NOT NULL CHECK (shelf_life_days >= 0),
    default_lead_time_days  integer NOT NULL CHECK (default_lead_time_days >= 0),
    safety_stock_units      integer NOT NULL CHECK (safety_stock_units >= 0)
);

CREATE TABLE IF NOT EXISTS ops.suppliers (
    supplier_id         text PRIMARY KEY,
    supplier_name       text NOT NULL,
    origin_city         text NOT NULL,
    origin_province     text NOT NULL,
    region              text NOT NULL,
    supplier_category   text NOT NULL,
    payment_terms_days  integer NOT NULL CHECK (payment_terms_days >= 0),
    is_active           boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS ops.customers (
    customer_id     text PRIMARY KEY,
    customer_name   text NOT NULL,
    customer_type   text NOT NULL,
    city            text NOT NULL,
    province        text NOT NULL,
    region          text NOT NULL,
    service_tier    text NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.inventory_snapshots (
    snapshot_id         text PRIMARY KEY,
    snapshot_date       date NOT NULL,
    warehouse_id        text NOT NULL REFERENCES ops.warehouses (warehouse_id),
    sku_id              text NOT NULL REFERENCES ops.products (sku_id),
    on_hand_units       integer NOT NULL CHECK (on_hand_units >= 0),
    reserved_units      integer NOT NULL CHECK (reserved_units >= 0),
    available_units     integer NOT NULL,
    inbound_open_units  integer NOT NULL CHECK (inbound_open_units >= 0),
    stock_value_idr     bigint NOT NULL CHECK (stock_value_idr >= 0),
    snapshot_source     text NOT NULL,
    CONSTRAINT inventory_snapshots_available_chk
        CHECK (available_units = greatest(on_hand_units - reserved_units, 0)),
    CONSTRAINT inventory_snapshots_date_wh_sku_key
        UNIQUE (snapshot_date, warehouse_id, sku_id)
);
CREATE INDEX IF NOT EXISTS inventory_snapshots_wh_sku_date_idx
    ON ops.inventory_snapshots (warehouse_id, sku_id, snapshot_date DESC);

CREATE TABLE IF NOT EXISTS ops.purchase_orders (
    po_id                   text PRIMARY KEY,
    supplier_id             text NOT NULL REFERENCES ops.suppliers (supplier_id),
    warehouse_id            text NOT NULL REFERENCES ops.warehouses (warehouse_id),
    created_date            date NOT NULL,
    requested_receipt_date  date NOT NULL,
    status                  text NOT NULL CHECK (status IN
        ('APPROVED', 'IN_TRANSIT', 'PARTIALLY_RECEIVED', 'RECEIVED', 'OVERDUE', 'CANCELLED')),
    currency                text NOT NULL,
    created_by              text NOT NULL
);
CREATE INDEX IF NOT EXISTS purchase_orders_supplier_idx ON ops.purchase_orders (supplier_id);
CREATE INDEX IF NOT EXISTS purchase_orders_warehouse_idx ON ops.purchase_orders (warehouse_id);

CREATE TABLE IF NOT EXISTS ops.purchase_order_lines (
    po_line_id              text PRIMARY KEY,
    po_id                   text NOT NULL REFERENCES ops.purchase_orders (po_id),
    line_number             integer NOT NULL CHECK (line_number >= 1),
    sku_id                  text NOT NULL REFERENCES ops.products (sku_id),
    ordered_qty             integer NOT NULL CHECK (ordered_qty >= 0),
    received_qty            integer NOT NULL CHECK (received_qty >= 0),
    unit_cost_idr           bigint NOT NULL CHECK (unit_cost_idr >= 0),
    promised_receipt_date   date NOT NULL,
    actual_receipt_date     date,
    line_status             text NOT NULL CHECK (line_status IN
        ('OPEN', 'IN_TRANSIT', 'PARTIAL', 'RECEIVED', 'OVERDUE', 'CANCELLED')),
    CONSTRAINT purchase_order_lines_received_chk CHECK (received_qty <= ordered_qty),
    CONSTRAINT purchase_order_lines_po_line_key UNIQUE (po_id, line_number)
);
CREATE INDEX IF NOT EXISTS purchase_order_lines_sku_idx ON ops.purchase_order_lines (sku_id);
CREATE INDEX IF NOT EXISTS purchase_order_lines_promised_idx ON ops.purchase_order_lines (promised_receipt_date);

CREATE TABLE IF NOT EXISTS ops.sales_orders (
    sales_order_id          text PRIMARY KEY,
    customer_id             text NOT NULL REFERENCES ops.customers (customer_id),
    warehouse_id            text NOT NULL REFERENCES ops.warehouses (warehouse_id),
    order_date              date NOT NULL,
    requested_delivery_date date NOT NULL,
    order_status            text NOT NULL CHECK (order_status IN
        ('OPEN', 'ALLOCATED', 'SHIPPED', 'PARTIALLY_DELIVERED', 'DELIVERED', 'CANCELLED')),
    channel                 text NOT NULL
);

CREATE TABLE IF NOT EXISTS ops.sales_order_lines (
    order_line_id   text PRIMARY KEY,
    sales_order_id  text NOT NULL REFERENCES ops.sales_orders (sales_order_id),
    line_number     integer NOT NULL CHECK (line_number >= 1),
    sku_id          text NOT NULL REFERENCES ops.products (sku_id),
    ordered_qty     integer NOT NULL CHECK (ordered_qty >= 0),
    unit_price_idr  bigint NOT NULL CHECK (unit_price_idr >= 0),
    CONSTRAINT sales_order_lines_so_line_key UNIQUE (sales_order_id, line_number)
);

CREATE TABLE IF NOT EXISTS ops.shipments (
    shipment_id             text PRIMARY KEY,
    sales_order_id          text NOT NULL REFERENCES ops.sales_orders (sales_order_id),
    warehouse_id            text NOT NULL REFERENCES ops.warehouses (warehouse_id),
    carrier_name            text NOT NULL,
    transport_mode          text NOT NULL CHECK (transport_mode IN ('TRUCK', 'VAN', 'THIRD_PARTY')),
    dispatch_date           date,
    promised_delivery_date  date NOT NULL,
    actual_delivery_date    date,
    status                  text NOT NULL CHECK (status IN
        ('PENDING', 'IN_TRANSIT', 'DELIVERED', 'DELAYED', 'CANCELLED')),
    delay_reason_code       text,
    destination_city        text NOT NULL,
    destination_province    text NOT NULL,
    destination_region      text NOT NULL
);
CREATE INDEX IF NOT EXISTS shipments_sales_order_idx ON ops.shipments (sales_order_id);
CREATE INDEX IF NOT EXISTS shipments_warehouse_idx ON ops.shipments (warehouse_id);
CREATE INDEX IF NOT EXISTS shipments_promised_idx ON ops.shipments (promised_delivery_date);

CREATE TABLE IF NOT EXISTS ops.shipment_lines (
    shipment_line_id    text PRIMARY KEY,
    shipment_id         text NOT NULL REFERENCES ops.shipments (shipment_id),
    order_line_id       text NOT NULL REFERENCES ops.sales_order_lines (order_line_id),
    sku_id              text NOT NULL REFERENCES ops.products (sku_id),
    ordered_qty         integer NOT NULL,
    shipped_qty         integer NOT NULL,
    delivered_qty       integer NOT NULL,
    CONSTRAINT shipment_lines_qty_chk
        CHECK (0 <= delivered_qty AND delivered_qty <= shipped_qty AND shipped_qty <= ordered_qty)
);
CREATE INDEX IF NOT EXISTS shipment_lines_shipment_idx ON ops.shipment_lines (shipment_id);

CREATE TABLE IF NOT EXISTS ops.shipment_events (
    event_id        text PRIMARY KEY,
    shipment_id     text NOT NULL REFERENCES ops.shipments (shipment_id),
    event_type      text NOT NULL,
    event_timestamp timestamptz NOT NULL,
    event_location  text NOT NULL,
    event_note      text NOT NULL
);
CREATE INDEX IF NOT EXISTS shipment_events_shipment_idx
    ON ops.shipment_events (shipment_id, event_timestamp);

CREATE TABLE IF NOT EXISTS ops.demand_forecasts (
    forecast_id     text PRIMARY KEY,
    forecast_date   date NOT NULL,
    warehouse_id    text NOT NULL REFERENCES ops.warehouses (warehouse_id),
    sku_id          text NOT NULL REFERENCES ops.products (sku_id),
    forecast_qty    integer NOT NULL CHECK (forecast_qty >= 0),
    forecast_method text NOT NULL,
    generated_at    timestamptz NOT NULL,
    CONSTRAINT demand_forecasts_date_wh_sku_key UNIQUE (forecast_date, warehouse_id, sku_id)
);
CREATE INDEX IF NOT EXISTS demand_forecasts_wh_sku_date_idx
    ON ops.demand_forecasts (warehouse_id, sku_id, forecast_date);

CREATE TABLE IF NOT EXISTS ops.dataset_metadata (
    key     text PRIMARY KEY,
    value   jsonb NOT NULL
);
