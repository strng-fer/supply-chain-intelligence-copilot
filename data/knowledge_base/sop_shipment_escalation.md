# SOP Demo: Shipment Delay Monitoring and Escalation

> Fictional operational guidance for the demo application. This is not an actual company policy.

## 1. Daily shipment monitoring

The logistics team reviews shipments due on the current day and shipments already past the promised delivery date. Compare promised delivery date, actual delivery date, current shipment status, delivered quantity, and the latest event scan.

A shipment is on time when its actual delivery date is on or before the promised delivery date. A shipment is late when actual delivery occurs after the promised date. A shipment that remains undelivered after its promised date is overdue.

## 2. Event timeline review

Review available event timestamps such as picked, dispatched, arrived at hub, out for delivery, delivery exception, and delivered. A missing scan is a data gap. It must not automatically be treated as proof that the shipment was physically delayed at that stage.

## 3. Delay investigation

A delay investigation may compare:

- Origin warehouse and destination region.
- Carrier and transport mode.
- Promised delivery date and actual delivery date.
- Event scan intervals and missing event records.
- Delivery exception code and event notes.
- Shipment quantity and order completeness.

A pattern across a carrier, lane, or warehouse can be reported as an observed association. It is not a confirmed root cause unless the source data explicitly establishes causality.

## 4. Escalation and recommendation

Prepare a delay investigation summary with affected shipment IDs, lateness in days, supporting event history, evidence gaps, and a recommended follow-up. A human logistics manager must review any escalation before it is sent outside the demo application.

## 5. Data limitations

Synthetic carrier labels, exception codes, locations, and notes are illustrative. If event data is incomplete, state that the timeline is incomplete and avoid inventing missing milestones.
