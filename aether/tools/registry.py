"""Tool registry: four real tools with JSON-schema-like signatures.

Tools are attached to an agent only if the tool selector chose them; the runner refuses to call
any tool that is not in the agent definition.
"""
from __future__ import annotations

import ast
import csv
import datetime as dt
import operator
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

import httpx


class ToolError(RuntimeError):
    pass


@dataclass
class ToolContext:
    docs_dir: Path


@dataclass
class ToolSpec:
    name: str
    description: str
    args_schema: dict[str, str]
    fn: Callable[[ToolContext, dict[str, Any]], Any]
    signals: list[str] = field(default_factory=list)  # requirement keywords that justify this tool
    needs_csv: bool = False


# ------------------------------------------------------------------------- calculator
_OPS: dict[type, Callable[..., Any]] = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}
_FUNCS: dict[str, Callable[..., Any]] = {"round": round, "min": min, "max": max, "abs": abs, "sum": lambda *a: sum(a)}


def safe_eval(expr: str) -> float:
    """Arithmetic only – no names, attributes, calls except a small whitelist. Never uses eval()."""
    if len(expr) > 300:
        raise ToolError("expression too long")

    def ev(n: ast.AST) -> Any:
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            left, right = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and abs(right) > 10:
                raise ToolError("exponent too large")
            return _OPS[type(n.op)](left, right)
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS and not n.keywords:
            return _FUNCS[n.func.id](*[ev(a) for a in n.args])
        raise ToolError(f"unsupported expression element: {type(n).__name__}")

    try:
        tree = ast.parse(re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", expr), mode="eval")
        return float(ev(tree))
    except ZeroDivisionError as e:
        raise ToolError("division by zero") from e
    except SyntaxError as e:
        raise ToolError(f"invalid expression: {expr}") from e


def _calculator(ctx: ToolContext, args: dict[str, Any]) -> Any:
    expr = str(args.get("expression", "")).strip()
    return {"expression": expr, "result": round(safe_eval(expr), 6)}


# ------------------------------------------------------------------------- csv lookup
def _csv_lookup(ctx: ToolContext, args: dict[str, Any]) -> Any:
    files = sorted(p for p in ctx.docs_dir.rglob("*.csv"))
    if not files:
        raise ToolError("no CSV files available to this agent")
    name = args.get("file")
    if name:
        files = [p for p in files if p.name == name] or files
    filters = {str(k).lower(): str(v).lower() for k, v in (args.get("filters") or {}).items()}
    columns = args.get("columns")
    limit = min(int(args.get("limit", 10)), 25)
    out, total = [], 0
    for p in files:
        with p.open(newline="", encoding="utf-8-sig") as f:
            for i, row in enumerate(csv.DictReader(f), start=1):
                low = {k.lower(): (v or "") for k, v in row.items()}
                if any(k not in low for k in filters):
                    raise ToolError(f"unknown column in filters; available: {list(row.keys())}")
                if all(fv in low[fk].lower() for fk, fv in filters.items()):
                    total += 1
                    if len(out) < limit:
                        r = {k: v for k, v in row.items() if not columns or k in columns}
                        out.append({"file": p.name, "row": i, **r})
    return {"matches": total, "rows": out, "truncated": total > len(out)}


# ------------------------------------------------------------------------- date/time
def _datetime(ctx: ToolContext, args: dict[str, Any]) -> Any:
    tz = ZoneInfo(str(args.get("timezone") or "Asia/Kolkata"))
    now = dt.datetime.now(tz)
    op = args.get("op", "now")
    if op == "now":
        return {"now": now.isoformat(timespec="minutes"), "weekday": now.strftime("%A"), "timezone": str(tz)}
    if op == "days_between":
        a = dt.date.fromisoformat(str(args["start"]))
        b = dt.date.fromisoformat(str(args.get("end") or now.date().isoformat()))
        return {"start": a.isoformat(), "end": b.isoformat(), "days": (b - a).days}
    if op == "add_days":
        base = dt.date.fromisoformat(str(args.get("start") or now.date().isoformat()))
        return {"start": base.isoformat(), "result": (base + dt.timedelta(days=int(args["days"]))).isoformat()}
    raise ToolError("op must be one of now | days_between | add_days")


# ------------------------------------------------------------------- currency (public API)
FRANKFURTER_URL = "https://api.frankfurter.app/latest"


def _currency(ctx: ToolContext, args: dict[str, Any]) -> Any:
    """Live ECB reference rates from the keyless Frankfurter API. No offline fake rates: if the
    network is unavailable the tool returns an error and the agent must say so."""
    amount = float(args.get("amount", 1))
    src, dst = str(args["from"]).upper(), str(args["to"]).upper()
    try:
        r = httpx.get(FRANKFURTER_URL, params={"amount": amount, "from": src, "to": dst}, timeout=10)
        r.raise_for_status()
        data = r.json()
    except httpx.HTTPError as e:
        raise ToolError(f"exchange-rate API unavailable: {e}") from e
    return {"amount": amount, "from": src, "to": dst, "converted": data["rates"][dst], "rate_date": data["date"],
            "source": "Frankfurter / European Central Bank reference rates"}


REGISTRY: dict[str, ToolSpec] = {
    "calculator": ToolSpec(
        "calculator", "Evaluate an arithmetic expression exactly (totals, discounts, differences).",
        {"expression": "string, e.g. '6*1840*0.95 + 650'"}, _calculator,
        signals=["calculate", "calculated", "total", "totals", "sum", "cost", "price", "discount", "compare", "cheapest", "difference",
                 "how much", "percentage", "quantity", "budget", "amount"]),
    "csv_lookup": ToolSpec(
        "csv_lookup", "Exact row lookup in the agent's CSV files using case-insensitive column filters.",
        {"file": "optional CSV file name", "filters": "object column->substring",
         "columns": "optional list of columns", "limit": "int <= 25"}, _csv_lookup,
        signals=["catalogue", "catalog", "part number", "inventory", "stock", "availability", "lookup", "sku",
                 "list", "table", "spreadsheet", "supplier"], needs_csv=True),
    "datetime": ToolSpec(
        "datetime", "Current date/time, days between two dates, or date + N days.",
        {"op": "now | days_between | add_days", "start": "YYYY-MM-DD", "end": "YYYY-MM-DD", "days": "int",
         "timezone": "IANA name, default Asia/Kolkata"}, _datetime,
        signals=["today", "date", "deadline", "valid until", "validity", "expiry", "expire", "days until",
                 "how long ago", "notice period", "schedule", "current time"]),
    "currency_convert": ToolSpec(
        "currency_convert", "Convert an amount between currencies using live ECB reference rates (public API).",
        {"amount": "number", "from": "ISO code e.g. EUR", "to": "ISO code e.g. USD"}, _currency,
        signals=["currency", "currencies", "convert", "conversion", "exchange rate", "usd", "eur", "gbp",
                 "foreign"]),
}


def run_tool(name: str, args: dict[str, Any], ctx: ToolContext, allowed: list[str]) -> Any:
    if name not in allowed:
        raise ToolError(f"tool '{name}' is not attached to this agent")
    if name not in REGISTRY:
        raise ToolError(f"unknown tool '{name}'")
    try:
        return REGISTRY[name].fn(ctx, args)
    except ToolError:
        raise
    except (KeyError, ValueError, TypeError) as e:
        raise ToolError(f"bad arguments for {name}: {e}") from e


def describe_tools(names: list[str]) -> str:
    lines = []
    for n in names:
        t = REGISTRY[n]
        lines.append(f"- {t.name}: {t.description} Args: {t.args_schema}")
    return "\n".join(lines) or "(no tools attached)"
