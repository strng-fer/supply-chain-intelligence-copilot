"""id-ID display formatting (PRODUCT_DESIGN §9): `Rp 12.500.000`, `26,05%`, `06 Des 2026`."""
from __future__ import annotations

from datetime import date
from typing import Any

NA = "N/A"
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")


def _group(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def fmt_int(value: Any) -> str:
    if value is None:
        return NA
    n = int(round(float(value)))
    return ("-" if n < 0 else "") + _group(abs(n))


def fmt_decimal(value: Any, places: int = 2) -> str:
    if value is None:
        return NA
    v = float(value)
    whole, frac = f"{abs(v):.{places}f}".split(".")
    return ("-" if v < 0 else "") + _group(int(whole)) + "," + frac


def fmt_pct(value: Any) -> str:
    return NA if value is None else fmt_decimal(value) + "%"


def fmt_idr(value: Any) -> str:
    return NA if value is None else "Rp " + fmt_int(value)


def fmt_date(value: Any) -> str:
    if value is None:
        return NA
    d = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    return f"{d.day:02d} {_MONTHS[d.month - 1]} {d.year}"


def fmt_value(value: Any, unit: str) -> str:
    if value is None:
        return NA
    if unit == "%":
        return fmt_pct(value)
    if unit == "IDR":
        return fmt_idr(value)
    if unit == "days":
        return fmt_decimal(value) + " hari"
    return fmt_int(value)


def fmt_change(value: Any, unit: str) -> str:
    """Signed change; percentage KPIs change in percentage points (pp)."""
    if value is None:
        return NA
    sign = "+" if float(value) > 0 else ""
    if unit == "%":
        return sign + fmt_decimal(value) + " pp"
    if unit == "IDR":
        return ("+" if float(value) > 0 else "-" if float(value) < 0 else "") + "Rp " + fmt_int(abs(float(value)))
    if unit == "days":
        return sign + fmt_decimal(value) + " hari"
    return sign + fmt_int(value)


def filters_text(filters: dict[str, Any]) -> str:
    return (
        f"Region: {filters.get('region') or 'Semua'}; "
        f"Gudang: {filters.get('warehouse_id') or 'Semua'}; "
        f"Kategori: {filters.get('category') or 'Semua'}"
    )


def period_text(period: dict[str, Any] | None) -> str:
    if not period:
        return "Tidak ada"
    return f"{fmt_date(period['date_from'])} s.d. {fmt_date(period['date_to'])} ({period['days']} hari)"
