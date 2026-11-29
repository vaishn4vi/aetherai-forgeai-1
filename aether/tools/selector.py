"""Deterministic, explainable tool selection.

A tool is attached when its prerequisites hold (e.g. csv_lookup needs a CSV in the document set)
AND either the requirements explicitly ask for it, or at least two independent requirement
signals point to it. Text from *must-refuse* topics is excluded so that, e.g., "salary amounts"
in an HR refusal list cannot pull in a calculator. Every decision – including rejections – is logged
with its reason.
"""
from __future__ import annotations

import re

from aether.schemas.agent import ToolDecision
from aether.schemas.documents import DocumentInventory
from aether.schemas.requirements import Requirements
from aether.tools.registry import REGISTRY

_ALIASES = {
    "calculator": ("calc", "arithmetic", "math", "compute"),
    "csv_lookup": ("csv", "lookup", "catalog", "catalogue", "table", "spreadsheet"),
    "datetime": ("date", "time", "calendar", "clock"),
    "currency_convert": ("currency", "exchange", "fx", "convert"),
}


def _requested(required: list[str]) -> tuple[set[str], list[str]]:
    hits, unknown = set(), []
    for r in required:
        low = r.lower()
        matched = [name for name, al in _ALIASES.items() if any(a in low for a in al)]
        hits.update(matched)
        if not matched:
            unknown.append(r)
    return hits, unknown


def select_tools(req: Requirements, inventory: DocumentInventory, brief: str) -> list[ToolDecision]:
    answers = " ".join(c.answer for c in req.clarifications if c.source == "user")
    text = " ".join([brief, req.scope, " ".join(req.must_answer_topics), " ".join(req.supported_knowledge),
                     answers]).lower()
    has_csv = any(d.doc_type == "csv" for d in inventory.documents)
    requested, unknown = _requested(req.required_tools)
    decisions: list[ToolDecision] = []
    for name, spec in REGISTRY.items():
        signals = sorted({s for s in spec.signals if re.search(rf"\b{re.escape(s)}\b", text)})
        prereq_ok = has_csv or not spec.needs_csv
        explicit = name in requested
        if not prereq_ok:
            selected, reason = False, "Prerequisite missing: the document set contains no CSV file to look up."
        elif explicit:
            selected, reason = True, f"Explicitly required by the requirements ({', '.join(req.required_tools)})."
        elif len(signals) >= 2:
            selected, reason = True, f"{len(signals)} independent requirement signals: {', '.join(signals)}."
        elif signals:
            selected, reason = False, f"Only one weak signal ({signals[0]}); not enough to justify attaching it."
        else:
            selected, reason = False, "No requirement needs this capability."
        if name == "csv_lookup" and has_csv and not selected:
            selected, reason = True, "The document set contains CSV data; exact row lookups are more reliable than semantic search for tabular data."
            signals = signals + ["csv_present"]
        decisions.append(ToolDecision(name=name, selected=selected, reason=reason, signals=signals))
    for u in unknown:
        decisions.append(ToolDecision(name=u, selected=False,
                                      reason="Requested capability is not in the tool registry; it was not faked."))
    return decisions
