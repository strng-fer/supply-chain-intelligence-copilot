# Synthetic Demo Dataset

Semua record di direktori ini adalah **dummy/synthetic** untuk demonstrasi Supply Chain Intelligence Copilot. Data tidak merepresentasikan perusahaan, supplier, toko, pelanggan, transaksi, harga, biaya, maupun kinerja operasional yang sebenarnya.

## Demo context

- Demo company: Nusantara Distribusi Pangan (NDP), fictional.
- Coverage: Jakarta, Bandung, Semarang, Surabaya, Bandar Lampung, Medan, Makassar.
- Currency: IDR.
- Timezone: Asia/Jakarta.
- Product categories: beverages, instant food, cooking ingredients, dairy, personal care, household.
- Synthetic patterns: fluctuating demand, stock risk, late supplier receipt, short delivery, late shipment, incomplete event scan.

## Generate CSV files

From project root:

```bash
python scripts/generate_demo_data.py --output data/generated --as-of 2026-12-06 --seed 42
```

For a smaller sample:

```bash
python scripts/generate_demo_data.py --output data/generated --as-of 2026-12-06 --seed 42 --scale small
```

Scale options: `small`, `medium`, `large`. Medium is the default. The generator uses Python standard library only and does not make network calls.

## Output files

`warehouses.csv`, `products.csv`, `suppliers.csv`, `customers.csv`, `inventory_snapshots.csv`, `purchase_orders.csv`, `purchase_order_lines.csv`, `sales_orders.csv`, `sales_order_lines.csv`, `shipments.csv`, `shipment_lines.csv`, `shipment_events.csv`, `demand_forecasts.csv`, plus `metadata.json`.

## Important caveats

- The synthetic generator creates plausible operational patterns to exercise application features; it is not a market benchmark.
- Delay reason codes and event notes are generated examples, not proof of root cause.
- Prices, capacity, lead time, safety stock, and forecast values are illustrative assumptions.
- The generated dataset should always be labeled “Synthetic demo data” in the UI and exports.
