# SOP Demo: Inventory Monitoring and Replenishment

> Fictional operational guidance for the demo application. This is not an actual company policy.

## 1. Daily inventory review

Inventory planners review the latest stock snapshot for each active SKU and warehouse. The review should compare on-hand quantity, reserved quantity, available quantity, safety stock, open inbound purchase orders, and forecast demand.

Available stock is calculated as on-hand quantity minus reserved quantity, with a floor of zero. Planners should not treat open inbound purchase orders as available stock until the expected receipt date and quantity are confirmed.

## 2. Stock cover and risk

Stock cover is a planning indicator. Divide current available stock by average daily forecast demand for the selected horizon. When forecast demand is zero or missing, show the metric as unavailable rather than infinite.

For the seven-day risk review, estimate projected available stock by adding confirmed inbound expected within the next seven days and subtracting forecast demand for those seven days. A projected balance below safety stock should be flagged as at risk. A negative projected balance should be treated as critical.

## 3. Replenishment review

Before preparing a replenishment recommendation, verify:

- Latest stock snapshot timestamp and data freshness.
- Existing open PO quantity and expected receipt date.
- Recent demand movement and forecast horizon.
- Product shelf-life and storage constraints.
- Warehouse capacity and any transfer options that are supported by data.

The recommendation must show its assumptions and source records. A planner must review the recommendation before any purchase order is created in a real system.

## 4. Escalation

Escalate critical stock risk to the inventory manager for review. The demo system may create a recommendation draft for review, but it must not create or modify a real purchase order.

## 5. Data limitations

If snapshots, inbound PO status, or demand forecasts are missing or stale, mark the result as incomplete and state what data is needed. Do not infer stock availability from old snapshots without clearly disclosing the snapshot date.
