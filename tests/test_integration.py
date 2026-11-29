"""End-to-end factory runs with the scripted fake LLM (plumbing + invariants, not quality)."""
from __future__ import annotations

import json

import pytest

from aether.pipeline import run_factory
from aether.runner.agent_runner import AgentRunner, load_definition
from tests.conftest import HR_DOCS, IT_DOCS, PROC_DOCS

EXPECTED_ARTIFACTS = [
    "brief.md", "01_document_inventory.json", "02_clarification_questions.json", "03_requirements.json",
    "04_grounding_report.json", "05_tool_selection.json", "06_agent_definition.v0.json", "07_eval_set.json",
    "agent_definition.final.json", "scorecard.json", "final_report.md", "final_report.json",
    "iterations/eval_results_iter0.json", "llm_calls.jsonl", "run_manifest.json",
]


@pytest.mark.parametrize("docs,brief", [
    (HR_DOCS, "HR assistant for employees on leave, attendance, benefits and conduct. "
              "UNSUPPORTED_TOPIC: payroll and salary revisions."),
    (PROC_DOCS, "Procurement assistant comparing supplier quotations, prices and part availability. "
                "UNSUPPORTED_TOPIC: supplier delivery performance history."),
    (IT_DOCS, "IT helpdesk assistant for VPN and password questions."),
])
def test_full_factory(fake_llm, tmp_path, docs, brief):
    run_dir, out = run_factory(brief, docs, {"q1": "employees"}, run_id="t", llm=fake_llm, runs_dir=tmp_path)
    assert out["status"] == "complete"
    for a in EXPECTED_ARTIFACTS:
        assert (run_dir / a).exists(), a
    qs = json.loads((run_dir / "02_clarification_questions.json").read_text())
    assert len(qs["questions"]) <= 5
    g = json.loads((run_dir / "04_grounding_report.json").read_text())
    # the fake model over-claims support with an unverifiable quote: the guard must downgrade it
    assert all(t["evidence"] or t["status"] == "unsupported" for t in g["topics"])
    if "UNSUPPORTED_TOPIC" in brief:
        assert g["unsupported"], "unsupported topic must be flagged"
    ev = json.loads((run_dir / "07_eval_set.json").read_text())
    cats = {c["category"] for c in ev["cases"]}
    if docs != IT_DOCS:  # tiny doc set may legitimately produce fewer cases; the report must say so
        assert len(ev["cases"]) >= 20
        assert {"answerable", "out_of_scope"} <= cats
    for c in ev["cases"]:
        if c["expected_behavior"] == "answer":
            assert c["evidence"] and c["expected_sources"]
        if c["category"] == "out_of_scope":
            assert c["expected_behavior"] == "refuse"
    sc = json.loads((run_dir / "scorecard.json").read_text())
    assert len(sc["iterations"]) <= 3
    report = (run_dir / "final_report.md").read_text()
    assert "Known limitations" in report and "Held-out" in report
    if sc["final"]["pass_rate"] < 1.0:
        assert "Remaining failures" in report and "None in this evaluation set" not in report
    if not ev["generation_stats"]["meets_minimum"]:
        assert "survived validation" in report
    # the generic runner loads the generated definition without any demo-specific code
    runner = AgentRunner(load_definition(run_dir / "agent_definition.final.json"), fake_llm)
    r = runner.answer("What is the capital of Mongolia and who won the 1998 football world cup?")
    assert r.refused


def test_tools_selected_per_requirements(fake_llm, tmp_path):
    run_dir, _ = run_factory("HR assistant for leave questions.", HR_DOCS, {}, run_id="h", llm=fake_llm, runs_dir=tmp_path)
    hr = json.loads((run_dir / "agent_definition.final.json").read_text())
    assert "csv_lookup" not in hr["tools"] and "currency_convert" not in hr["tools"]
    run_dir, _ = run_factory("Procurement assistant: compare total price of supplier quotes in different currencies, "
                             "check stock availability by part number.", PROC_DOCS, {}, run_id="p", llm=fake_llm,
                             runs_dir=tmp_path)
    pr = json.loads((run_dir / "agent_definition.final.json").read_text())
    assert {"csv_lookup", "calculator"} <= set(pr["tools"])
    assert all(d["reason"] for d in pr["tool_decisions"])
