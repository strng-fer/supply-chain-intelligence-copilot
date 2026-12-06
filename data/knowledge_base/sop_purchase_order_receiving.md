# SOP Demo: Purchase Order Receiving

> Fictional operational guidance for the demo application. This is not an actual company policy.

## 1. Receipt verification

At receipt, compare the purchase order, supplier delivery information, SKU, ordered quantity, received quantity, and promised receipt date. Record actual receipt date only when the quantity is physically received and verified.

## 2. Partial receipt

When received quantity is lower than ordered quantity, record the partial receipt and outstanding quantity separately. Do not mark the PO line as fully received until the received quantity satisfies the ordered quantity or an authorized exception is recorded.

## 3. Late receipt

A receipt is late when its actual receipt date is after the promised receipt date. For an open PO line past its promised date with no receipt record, classify it as overdue and request a status check. Do not fabricate an actual receipt date.

## 4. Analytics handling

The dashboard should show both PO header status and PO-line status. Supplier on-time and in-full calculations should be based on clearly defined eligible PO lines, not a mixture of line counts and quantities.

## 5. Demo limitation

The application is read-only with respect to procurement operations. It may explain or draft a receiving-related recommendation, but it cannot post a goods receipt or change a PO.
