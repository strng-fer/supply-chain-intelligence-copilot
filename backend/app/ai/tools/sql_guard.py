"""AST guard for LLM-generated SQL (SECURITY_PRIVACY §3, TECHNICAL_BLUEPRINT §11).

``guard_sql`` accepts exactly one read-only SELECT (or UNION/INTERSECT/EXCEPT of
SELECTs, CTEs allowed) over the seven allowlisted ``analytics`` views, with an
explicit column, function and node-type allowlist. It never "fixes" a rejected
query; the only rewrite is the LIMIT cap (max_rows + 1 so truncation is visible).

This is defense in depth: the ``scic_reader`` role (read-only, SELECT on these
views only, statement timeout) is the primary control.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp
from sqlglot.dialects.postgres import Postgres
from sqlglot.errors import ParseError, TokenError
from sqlglot.optimizer.normalize_identifiers import normalize_identifiers
from sqlglot.tokens import TokenType

MAX_SQL_CHARS = 4000
SCHEMA = "analytics"

# Hardcoded from migration 004 (tests compare with information_schema).
_SHIPMENT = ("shipment_id sales_order_id customer_id warehouse_id warehouse_name region destination_city "
             "destination_region carrier_name transport_mode dispatch_date promised_delivery_date "
             "actual_delivery_date status delay_reason_code ordered_qty shipped_qty delivered_qty categories "
             "is_cancelled is_due is_on_time is_in_full is_otif is_late delay_days event_count has_scan_gap")
_PO_LINE = ("po_line_id po_id supplier_id supplier_name warehouse_id region sku_id category ordered_qty "
            "received_qty outstanding_qty promised_receipt_date actual_receipt_date line_status po_status "
            "is_cancelled is_eligible is_on_time is_in_full lead_time_variance_days")
_SCORECARD = ("supplier_id supplier_name supplier_category region po_count eligible_lines on_time_lines "
              "in_full_lines otd_pct in_full_pct avg_lead_time_variance_days avg_delay_days short_receipt_qty "
              "score_band")
_INV_LATEST = ("warehouse_id warehouse_name region sku_id sku_name category uom snapshot_date on_hand_units "
               "reserved_units available_units safety_stock_units unit_cost_idr inventory_value_idr")
_INV_RISK = _INV_LATEST + (" confirmed_inbound_7d forecast_7d avg_daily_forecast stock_cover_days "
                           "projected_available_7d shortfall_vs_safety risk_status")
_TREND = "day warehouse_id region due_count otif_count late_count ordered_qty delivered_qty"

ALLOWED_VIEWS: dict[str, frozenset[str]] = {
    "v_shipment_performance": frozenset(_SHIPMENT.split()),
    "v_po_line_performance": frozenset(_PO_LINE.split()),
    "v_supplier_scorecard": frozenset(_SCORECARD.split()),
    "v_inventory_latest": frozenset(_INV_LATEST.split()),
    "v_inventory_risk_7d": frozenset(_INV_RISK.split()),
    "v_po_open_risk": frozenset(_PO_LINE.split() + ["is_overdue"]),
    "v_daily_kpi_trend": frozenset(_TREND.split()),
}
ALLOWED_TABLES = frozenset(f"{SCHEMA}.{v}" for v in ALLOWED_VIEWS)

# Typed sqlglot function nodes that are allowed (postgres parsing maps the names
# count/sum/avg/min/max/round/coalesce/nullif/greatest/least/abs/date_trunc/
# extract/date_part/lower/upper/cast/to_char onto these classes).
_ALLOWED_FUNC_CLASSES: tuple[type[exp.Expression], ...] = tuple(
    c for c in (
        exp.Count, exp.Sum, exp.Avg, exp.Min, exp.Max, exp.Round, exp.Coalesce, exp.Nullif, exp.Greatest,
        exp.Least, exp.Abs, exp.TimestampTrunc, getattr(exp, "DateTrunc", None), exp.Extract, exp.Lower,
        exp.Upper, exp.Cast, exp.TimeToStr, exp.Case, exp.If, exp.Exists,
    ) if c is not None
)
# Same names when a sqlglot version parses them as untyped functions.
ALLOWED_FUNCTION_NAMES = frozenset({
    "count", "sum", "avg", "min", "max", "round", "coalesce", "nullif", "greatest", "least", "abs",
    "date_trunc", "extract", "date_part", "lower", "upper", "cast", "to_char",
})
ALLOWED_QUALIFIED_FUNCTIONS = frozenset({"analytics.as_of_date"})

# Non-function syntax nodes allowed anywhere in the tree.
_ALLOWED_NODES: tuple[type[exp.Expression], ...] = (
    exp.Select, exp.Union, exp.Intersect, exp.Except, exp.With, exp.CTE, exp.Subquery, exp.From, exp.Join,
    exp.Where, exp.Group, exp.Having, exp.Order, exp.Ordered, exp.Limit, exp.Offset, exp.Distinct,
    exp.Alias, exp.TableAlias, exp.Table, exp.Column, exp.Star, exp.Identifier, exp.Literal, exp.Boolean,
    exp.Null, exp.Paren, exp.Placeholder, exp.Var, exp.DataType, exp.DataTypeParam, exp.Interval,
    exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Mod, exp.Neg, exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT,
    exp.LTE, exp.Is, exp.NullSafeEQ, exp.NullSafeNEQ, exp.And, exp.Or, exp.Not, exp.In, exp.Between,
    exp.Like, exp.ILike, exp.Any, exp.All, exp.Tuple, exp.Filter, exp.Window, exp.WindowSpec, exp.Dot,
)
_ALLOWED_NODE_SET = frozenset(_ALLOWED_NODES)

_ALLOWED_CAST_TYPES = frozenset({
    exp.DataType.Type.SMALLINT, exp.DataType.Type.INT, exp.DataType.Type.BIGINT, exp.DataType.Type.DECIMAL,
    exp.DataType.Type.DOUBLE, exp.DataType.Type.FLOAT, exp.DataType.Type.TEXT, exp.DataType.Type.VARCHAR,
    exp.DataType.Type.CHAR, exp.DataType.Type.DATE, exp.DataType.Type.TIMESTAMP,
    exp.DataType.Type.TIMESTAMPTZ, exp.DataType.Type.BOOLEAN, exp.DataType.Type.INTERVAL,
})

_FORBIDDEN_STATEMENT_NAMES = (
    "Insert", "Update", "Delete", "Merge", "Drop", "Create", "Alter", "AlterTable", "TruncateTable", "Copy",
    "Set", "Command", "Transaction", "Commit", "Rollback", "Grant", "Revoke", "Analyze", "Use", "Pragma",
    "Describe", "Kill", "Cache", "Uncache", "Refresh", "LoadData", "Show", "Comment", "Returning",
)
_FORBIDDEN_STATEMENTS: tuple[type[exp.Expression], ...] = tuple(
    getattr(exp, n) for n in _FORBIDDEN_STATEMENT_NAMES if hasattr(exp, n)
)
_PLACEHOLDER_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")


class _DisplayPostgres(Postgres):
    """Renders bind placeholders as ``:name`` (SQLAlchemy style) for evidence and hashing."""

    class Generator(Postgres.Generator):
        def placeholder_sql(self, expression: exp.Placeholder) -> str:
            return f":{expression.name}"


_SENTINEL = "__scic_bind_"
_SENTINEL_RE = re.compile(r"__scic_bind_([A-Za-z_][A-Za-z0-9_]*)__")


class _SentinelPostgres(Postgres):
    """Renders placeholders as sentinels so '%' can be escaped before inserting %(name)s."""

    class Generator(Postgres.Generator):
        def placeholder_sql(self, expression: exp.Placeholder) -> str:
            return f"{_SENTINEL}{expression.name}__"


@dataclass(frozen=True)
class GuardResult:
    ok: bool
    reason_code: str | None = None  # None when ok
    message: str = ""
    normalized_sql: str | None = None  # canonical SQL with :name placeholders (shown in evidence)
    sql_hash: str | None = None  # sha256 of normalized_sql (or of the raw input when rejected)
    truncation_limit: int | None = None  # LIMIT in effect; max_rows + 1 means "detect truncation"
    driver_sql: str | None = field(default=None, repr=False)  # psycopg pyformat form actually executed
    param_names: tuple[str, ...] = ()  # bind placeholders referenced by the query


class _Reject(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_single_statement(sql: str) -> None:
    try:
        tokens = Postgres().tokenize(sql)
    except (TokenError, ParseError) as exc:
        raise _Reject("parse_error", "SQL could not be tokenized") from exc
    seen_semicolon = False
    for tok in tokens:  # comments are not tokens, so "-- ;DROP" cannot smuggle a statement
        if tok.token_type == TokenType.SEMICOLON:
            seen_semicolon = True
        elif seen_semicolon:
            raise _Reject("multi_statement", "Only one SQL statement is allowed")


def _parse(sql: str) -> exp.Expression:
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except (ParseError, TokenError) as exc:
        raise _Reject("parse_error", "SQL could not be parsed") from exc
    if len(statements) != 1:
        raise _Reject("multi_statement" if statements else "parse_error",
                      "Exactly one SQL statement is required")
    return statements[0]


def _check_root(root: exp.Expression) -> None:
    if isinstance(root, _FORBIDDEN_STATEMENTS):
        raise _Reject("forbidden_statement", f"{type(root).__name__} statements are not allowed")
    if not isinstance(root, (exp.Select, exp.SetOperation)):
        raise _Reject("not_select", "Only SELECT queries are allowed")


def _check_statement_nodes(root: exp.Expression) -> None:
    for node in root.walk():
        if isinstance(node, exp.Into):
            raise _Reject("select_into", "SELECT ... INTO is not allowed")
        if isinstance(node, exp.Lock):
            raise _Reject("locking_clause", "FOR UPDATE/SHARE is not allowed")
        if isinstance(node, _FORBIDDEN_STATEMENTS):
            raise _Reject("forbidden_statement", f"{type(node).__name__} is not allowed")
        if isinstance(node, exp.SetOperation):
            for side in (node.this, node.expression):
                if not isinstance(side, (exp.Select, exp.SetOperation, exp.Subquery)):
                    raise _Reject("not_select", "Set operations must combine SELECT queries")


def _qualified_function_name(node: exp.Dot) -> str | None:
    """``analytics.as_of_date()`` parses as Dot(Identifier, Anonymous)."""
    left, right = node.this, node.expression
    if isinstance(left, (exp.Identifier, exp.Var)) and isinstance(right, exp.Anonymous):
        return f"{left.name.lower()}.{right.name.lower()}"
    return None


def _check_functions(root: exp.Expression) -> None:
    approved: set[int] = set()
    for node in root.walk():
        if id(node) in approved:
            continue
        if isinstance(node, exp.Dot):
            name = _qualified_function_name(node)
            if name is None:
                raise _Reject("forbidden_column", "Multi-part column references are not allowed")
            if name not in ALLOWED_QUALIFIED_FUNCTIONS or node.expression.expressions:
                raise _Reject("forbidden_function", f"Function {name} is not allowed")
            approved.add(id(node.expression))
        elif isinstance(node, exp.DataType):
            if node.this not in _ALLOWED_CAST_TYPES:
                raise _Reject("forbidden_function", f"Cast to {node.sql(dialect='postgres')} is not allowed")
        elif type(node) in _ALLOWED_NODE_SET:  # e.g. And/Or are Func subclasses in sqlglot
            continue
        elif isinstance(node, exp.Func):
            if type(node) in _ALLOWED_FUNC_CLASSES:
                continue
            if isinstance(node, exp.Anonymous) and node.name.lower() in ALLOWED_FUNCTION_NAMES:
                continue
            fname = node.name if isinstance(node, exp.Anonymous) else (node.sql_name() or type(node).__name__)
            raise _Reject("forbidden_function", f"Function {str(fname).lower()} is not allowed")


def _cte_names(root: exp.Expression) -> set[str]:
    return {cte.alias_or_name.lower() for cte in root.find_all(exp.CTE) if cte.alias_or_name}


def _check_tables(root: exp.Expression, cte_names: set[str]) -> dict[str, frozenset[str]]:
    """Returns {alias_or_name: columns} for every allowlisted view referenced."""
    view_aliases: dict[str, frozenset[str]] = {}
    for table in root.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise _Reject("forbidden_function", "Table functions are not allowed")
        name, schema, catalog = table.name, table.db, table.catalog
        if catalog:
            raise _Reject("forbidden_table", f"Table {catalog}.{schema}.{name} is not allowed")
        if not schema:
            if name in cte_names:
                continue
            raise _Reject("forbidden_table", f"Table {name} is not allowed (use analytics.<view>)")
        if schema != SCHEMA or name not in ALLOWED_VIEWS:
            raise _Reject("forbidden_table", f"Table {schema}.{name} is not allowed")
        view_aliases[table.alias_or_name] = ALLOWED_VIEWS[name]
    return view_aliases


def _derived_names(root: exp.Expression) -> tuple[set[str], set[str]]:
    """(relation aliases of CTEs/subqueries, output column names defined inside the query)."""
    relations: set[str] = set()
    columns: set[str] = set()
    for node in root.walk():
        if isinstance(node, exp.Alias) and node.alias:
            columns.add(node.alias)
        elif isinstance(node, exp.TableAlias):
            if node.name and not isinstance(node.parent, exp.Table):
                relations.add(node.name)
            columns.update(c.name for c in node.columns)
        elif isinstance(node, exp.CTE) and node.alias_or_name:
            relations.add(node.alias_or_name)
    return relations, columns


def _check_columns(root: exp.Expression, view_aliases: dict[str, frozenset[str]], cte_names: set[str]) -> None:
    relations, derived_cols = _derived_names(root)
    relations |= cte_names
    referenced_cols = frozenset().union(*view_aliases.values()) if view_aliases else frozenset()
    all_view_cols = frozenset().union(*ALLOWED_VIEWS.values())
    for col in root.find_all(exp.Column):
        if col.args.get("db") or col.args.get("catalog"):
            raise _Reject("forbidden_column", "Multi-part column references are not allowed")
        is_star = isinstance(col.this, exp.Star)
        name, qualifier = col.name, col.table
        if qualifier:
            if qualifier in view_aliases:
                if is_star or name in view_aliases[qualifier]:
                    continue
            elif qualifier in relations:
                if is_star or name in all_view_cols or name in derived_cols:
                    continue
            else:
                raise _Reject("forbidden_column", f"Unknown table reference {qualifier}")
            raise _Reject("forbidden_column", f"Column {qualifier}.{name} is not allowed")
        if is_star or name in referenced_cols or name in derived_cols:
            continue
        raise _Reject("forbidden_column", f"Column {name} is not allowed")


def _check_nodes(root: exp.Expression) -> tuple[str, ...]:
    names: list[str] = []
    allowed = set(_ALLOWED_NODES)
    for node in root.walk():
        if isinstance(node, exp.Func) or type(node) in allowed:
            if isinstance(node, exp.Placeholder):
                pname = node.name
                if not pname or not _PLACEHOLDER_NAME.match(pname):
                    raise _Reject("parse_error", "Only named bind parameters (:name) are allowed")
                names.append(pname)
            elif isinstance(node, exp.Identifier) and "%" in node.name:
                raise _Reject("parse_error", "Identifiers may not contain '%'")
            continue
        raise _Reject("forbidden_statement", f"Unsupported SQL construct: {type(node).__name__}")
    return tuple(dict.fromkeys(names))


def _apply_limit(root: exp.Expression, max_rows: int) -> int:
    """Keep a literal LIMIT <= max_rows; otherwise LIMIT max_rows + 1 (truncation detection)."""
    limit = root.args.get("limit")
    current = None
    if isinstance(limit, exp.Limit):
        value = limit.expression
        if isinstance(value, exp.Literal) and not value.is_string and value.this.isdigit():
            current = int(value.this)
    if current is not None and current <= max_rows:
        return current
    cap = max_rows + 1
    root.set("limit", exp.Limit(expression=exp.Literal.number(cap)))
    return cap


def _driver_sql(root: exp.Expression) -> str:
    """psycopg pyformat SQL: placeholders as %(name)s and every other '%' doubled."""
    text = root.sql(dialect=_SentinelPostgres, comments=False).replace("%", "%%")
    return _SENTINEL_RE.sub(lambda m: f"%({m.group(1)})s", text)


def guard_sql(sql: str, *, max_rows: int) -> GuardResult:
    """Validate one LLM-generated query. Never raises for bad input; returns ``ok=False`` + reason."""
    raw = sql if isinstance(sql, str) else ""
    try:
        if not raw.strip():
            raise _Reject("parse_error", "SQL is empty")
        if len(raw) > MAX_SQL_CHARS:
            raise _Reject("too_long", f"SQL exceeds {MAX_SQL_CHARS} characters")
        if _SENTINEL in raw.lower():
            raise _Reject("parse_error", "SQL contains a reserved token")
        _check_single_statement(raw)
        root = _parse(raw)
        _check_root(root)
        root = normalize_identifiers(root, dialect="postgres")
        _check_statement_nodes(root)
        _check_functions(root)
        ctes = _cte_names(root)
        views = _check_tables(root, ctes)
        _check_columns(root, views, ctes)
        param_names = _check_nodes(root)
        limit = _apply_limit(root, max(1, int(max_rows)))
        normalized = root.sql(dialect=_DisplayPostgres, comments=False)
        driver = _driver_sql(root)
    except _Reject as rej:
        return GuardResult(ok=False, reason_code=rej.code, message=rej.message, sql_hash=_hash(raw))
    except Exception:  # noqa: BLE001 - any parser/generator surprise is a rejection, never a pass
        return GuardResult(ok=False, reason_code="parse_error", message="SQL could not be validated",
                           sql_hash=_hash(raw))
    return GuardResult(ok=True, reason_code=None, message="accepted", normalized_sql=normalized,
                       sql_hash=_hash(normalized), truncation_limit=limit, driver_sql=driver,
                       param_names=param_names)


REASON_CODES = ("too_long", "parse_error", "multi_statement", "not_select", "forbidden_statement",
                "forbidden_table", "forbidden_column", "forbidden_function", "select_into", "locking_clause")

__all__ = ["ALLOWED_TABLES", "ALLOWED_VIEWS", "GuardResult", "MAX_SQL_CHARS", "REASON_CODES", "guard_sql"]
