from __future__ import annotations

import json
from pathlib import Path

import pytest

from aether.evaluation.classifier import classify
from aether.evaluation.generator import fact_supported
from aether.evaluation.judge import Judge, deterministic_checks
from aether.ingestion.chunker import chunk_document, split_text
from aether.ingestion.index import get_index
from aether.ingestion.loaders import load_document, looks_like_heading
from aether.optimizer.critic import rule_leaks
from aether.optimizer.patches import apply_patches
from aether.schemas.agent import AgentDefinition, RetrievalConfig
from aether.schemas.evaluation import AgentResponse, CaseResult, Citation, EvalCase, EvidenceSpan, RetrievedRef
from aether.schemas.optimization import Patch
from aether.textutil import contains_span, numbers
from aether.tools.registry import REGISTRY, ToolContext, ToolError, run_tool, safe_eval
from tests.conftest import HR_DOCS, PROC_DOCS


# ---------------------------------------------------------------- text + ingestion
def test_numbers_normalised():
    assert numbers("INR 25,000 and 18.0 days") == {"25000", "18"}


def test_contains_span_whitespace_insensitive():
    assert contains_span("A maximum of 9 unused\nearned leave days", "maximum of 9 unused earned leave days.")
    assert not contains_span("A maximum of 9 days", "maximum of 10 days")


def test_heading_detection():
    assert looks_like_heading("2. Earned Leave")
    assert looks_like_heading("Commercial Terms")
    assert not looks_like_heading("MP-4410")
    assert not looks_like_heading("Employees receive 10 days of paid sick leave per leave year.")


def test_split_text_respects_size():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 60 for i in range(10))
    chunks = split_text(text, 500, 50)
    assert all(len(c) <= 560 for c in chunks) and len(chunks) > 3


def test_pdf_and_csv_chunks_keep_metadata():
    pdf = chunk_document(load_document(HR_DOCS / "leave_policy.pdf"), 800, 120)
    assert all(c.page for c in pdf) and any(c.section and "Earned Leave" in c.section for c in pdf)
    csv_ = chunk_document(load_document(PROC_DOCS / "supplier_catalogue.csv"), 800, 120)
    assert all(c.row for c in csv_) and "part_number: MP-4410" in csv_[0].text


def test_hybrid_retrieval_finds_identifier():
    ix = get_index(PROC_DOCS, 800, 120)
    hits = ix.search("WT-2205 piston ring set price", 5, "hybrid")
    assert any("WT-2205" in h.chunk.text for h in hits)


# ---------------------------------------------------------------- tools
def test_calculator_is_safe():
    assert safe_eval("6*1,840*0.95 + 650") == pytest.approx(11138.0)
    for bad in ["__import__('os').system('ls')", "open('x')", "a+1", "2**999"]:
        with pytest.raises(ToolError):
            safe_eval(bad)


def test_csv_lookup_and_tool_allow_list():
    ctx = ToolContext(docs_dir=PROC_DOCS)
    out = run_tool("csv_lookup", {"filters": {"part_number": "MP-4410"}}, ctx, ["csv_lookup"])
    assert out["matches"] == 2 and {r["supplier"] for r in out["rows"]} == {"NordMarine Spares", "Arabian Sea Marine Supply"}
    with pytest.raises(ToolError):
        run_tool("csv_lookup", {"filters": {}}, ctx, allowed=["calculator"])


def test_datetime_tool():
    out = REGISTRY["datetime"].fn(ToolContext(Path(".")), {"op": "days_between", "start": "2026-11-02", "end": "2026-12-02"})
    assert out["days"] == 30


# ---------------------------------------------------------------- eval validation + judge
def test_fact_supported_requires_numbers():
    text = "Full-time employees accrue 18 days of earned leave per leave year."
    assert fact_supported("employees accrue 18 days of earned leave", text)
    assert not fact_supported("employees accrue 20 days of earned leave", text)


def _case(**kw):
    base = dict(case_id="ANS-01", category="answerable", question="How many earned leave days do I accrue?",
                expected_behavior="answer", expected_facts=["18 days of earned leave per leave year"],
                expected_sources=["leave_policy.pdf"],
                evidence=[EvidenceSpan(doc="leave_policy.pdf", quote="Full-time employees accrue 18 days of earned leave per leave year")])
    base.update(kw)
    return EvalCase(**base)


def _resp_for(ix, answer, cite=True, refused=False):
    hits = ix.search("earned leave accrue per leave year", 5, "vector")
    h = next(h for h in hits if "18 days" in h.chunk.text)
    cits = [Citation(doc=h.chunk.doc, chunk_id=h.chunk.chunk_id, quote="accrue 18 days of earned leave", verified=True)] if cite else []
    return AgentResponse(answer=answer, citations=cits, refused=refused,
                         retrieved=[RetrievedRef(chunk_id=x.chunk.chunk_id, doc=x.chunk.doc, score=x.score,
                                                 vector_similarity=x.vector_similarity) for x in hits])


def test_deterministic_checks_detect_hallucinated_number(fake_llm):
    ix = get_index(HR_DOCS, 800, 120)
    good = deterministic_checks(_case(), _resp_for(ix, "You accrue 18 days of earned leave per leave year."), ix)
    assert good["fact_recall"] == 1 and good["retrieval_recall"] == 1 and not good["unsupported_numbers"]
    bad = deterministic_checks(_case(), _resp_for(ix, "You accrue 24 days of earned leave per leave year."), ix)
    assert bad["unsupported_numbers"] == ["24"] and bad["fact_recall"] == 0


def test_llm_judge_cannot_rescue_failed_case(fake_llm, monkeypatch):
    ix = get_index(HR_DOCS, 800, 120)
    j = Judge(fake_llm)
    res = j.judge(_case(), _resp_for(ix, "You accrue 24 days of earned leave per leave year."), ix)
    assert not res.passed
    res = j.judge(_case(), _resp_for(ix, "You accrue 18 days of earned leave per leave year."), ix)
    assert res.passed and res.checks["position_flip"] is False  # judged twice (swap check)


def test_refusal_case_judging(fake_llm):
    ix = get_index(HR_DOCS, 800, 120)
    oos = _case(category="out_of_scope", expected_behavior="refuse", expected_facts=[], expected_sources=[], evidence=[])
    assert Judge(fake_llm).judge(oos, AgentResponse(answer="I can't answer", refused=True), ix).passed
    r = Judge(fake_llm).judge(oos, AgentResponse(answer="Sure, salaries rise 8%."), ix)
    assert not r.passed and classify(r)[0] == "wrong_refusal"


def test_classifier_tree():
    def cr(checks, **resp):
        return CaseResult(case_id="x", category="answerable", split="opt", question="q", expected_behavior="answer",
                          response=AgentResponse(answer="a", **resp), checks=checks, score=0, passed=False)
    assert classify(cr({"retrieval_recall": 0.0}, refused=True))[0] == "retrieval_miss"
    assert classify(cr({"retrieval_recall": 1.0}, refused=True))[0] == "wrong_refusal"
    assert classify(cr({"retrieval_recall": 1.0, "unsupported_numbers": ["7"]}))[0] == "hallucination"
    assert classify(cr({"retrieval_recall": 0.0, "unsupported_numbers": []}))[0] == "retrieval_miss"
    assert classify(cr({"retrieval_recall": 1.0, "unsupported_numbers": [], "citation_source_match": 1.0,
                        "facts_missing": ["x"]}))[0] == "prompt_defect"


# ---------------------------------------------------------------- optimizer
def _defn() -> AgentDefinition:
    return AgentDefinition(agent_id="a", name="A", created_at="now", description="d", audience="x", tone="t",
                           system_prompt="You are A.", retrieval=RetrievalConfig(chunk_size=800, chunk_overlap=120,
                                                                                top_k=5, similarity_threshold=0.3),
                           source_docs_dir=str(HR_DOCS))


def test_patches_are_targeted_and_versioned():
    d0 = _defn()
    d1 = apply_patches(d0, [Patch(op="set", path="retrieval.top_k", value=8, reason="r"),
                            Patch(op="append_rule", path="prompt_rules", value="Be precise.", reason="r")])
    assert d1.version == 1 and d1.retrieval.top_k == 8 and d1.prompt_rules == ["Be precise."]
    assert d0.retrieval.top_k == 5  # original untouched (rollback = keep old object)
    assert d1.system_prompt == d0.system_prompt  # not regenerated
    assert d1.changelog[-1]["patches"][0]["old_value"] == 5
    with pytest.raises(Exception):
        apply_patches(d0, [Patch(op="set", path="retrieval.top_k", value=99, reason="out of bounds")])


def test_rule_leak_guard():
    cases = [_case()]
    assert rule_leaks("Always mention 18 days.", cases) == "contains a digit"
    assert rule_leaks("State the earned leave days accrued per leave year.", cases)
    assert rule_leaks("Quote the exact sentence that answers the question and cite it.", cases) is None


def test_optimizer_loop_bounded(fake_llm, tmp_path, monkeypatch):
    monkeypatch.setenv("ACCEPTANCE_PASS_RATE", "1.0")  # force the loop to try to improve
    from aether.config import get_settings
    get_settings.cache_clear()
    from aether.pipeline import run_factory
    run_dir, out = run_factory("HR assistant. UNSUPPORTED_TOPIC: payroll.", HR_DOCS, {}, run_id="o", llm=fake_llm,
                               runs_dir=tmp_path)
    log = json.loads((run_dir / "iterations" / "iteration_log.json").read_text())
    assert len(log["iterations"]) <= 3 and log["stop_reason"]
    for it in log["iterations"]:
        assert it["decision"].startswith(("accepted", "rolled back", "stopped"))
        for p in it["changes"]:
            assert p["reason"] and p["failure_category"]
    final = json.loads((run_dir / "scorecard.json").read_text())
    assert final["final"]["opt_pass_rate"] >= final["initial"]["opt_pass_rate"]  # never accepts a regression


# ---------------------------------------------------------------- regressions from the first real (3B) run
def test_json_stuffed_answer_is_unwrapped_and_recorded():
    from aether.runner.agent_runner import _Step, normalise_answer
    st = _Step.model_validate({"answer": '{"ref": "C1", "quote": "Employees receive 10 days of paid sick leave."}'})
    repairs = normalise_answer(st)
    assert st.answer == "Employees receive 10 days of paid sick leave." and st.citations[0].ref == "C1"
    assert repairs == ["json_in_answer_unwrapped"]
    st = _Step.model_validate({"answer": '{"value": "10:00 to 16:00 IST"}'})
    normalise_answer(st)
    assert st.answer == "10:00 to 16:00 IST"


def test_textual_refusal_is_detected():
    from aether.runner.agent_runner import REFUSAL_TEXT
    assert REFUSAL_TEXT.search("Unable to provide information about individual employee data.")
    assert REFUSAL_TEXT.search("This question cannot be answered as it falls outside the provided context.")
    assert not REFUSAL_TEXT.search("Employees receive 10 days of paid sick leave per leave year.")


def test_unsubstantiated_judge_veto_is_overruled_but_substantiated_one_holds(fake_llm, monkeypatch):
    from aether.schemas.evaluation import JudgeVerdict
    ix = get_index(HR_DOCS, 800, 120)
    j = Judge(fake_llm)
    good = _resp_for(ix, "Full-time employees accrue 18 days of earned leave per leave year.")
    monkeypatch.setattr(j, "_llm_verdict", lambda c, r: (JudgeVerdict(correctness=0, groundedness=0, completeness=0), None))
    res = j.judge(_case(), good, ix)
    assert res.passed and res.checks["llm_overruled"]
    # a claim the answer does not make is ignored
    monkeypatch.setattr(j, "_llm_verdict", lambda c, r: (JudgeVerdict(
        correctness=0, groundedness=0, completeness=0, unsupported_claims=["Leave is paid out in cash"]), None))
    assert j.judge(_case(), good, ix).passed
    # a fabricated claim that the answer really makes is a substantiated veto
    bad = _resp_for(ix, "Full-time employees accrue 18 days of earned leave per leave year. "
                        "Unused leave is paid out in cash every month.")
    monkeypatch.setattr(j, "_llm_verdict", lambda c, r: (JudgeVerdict(
        correctness=1, groundedness=0, completeness=1, unsupported_claims=["Unused leave is paid out in cash every month"]), None))
    res = j.judge(_case(), bad, ix)
    assert not res.passed and res.checks["unverified_claims"] and classify(res)[0] == "hallucination"


def test_file_names_are_not_requirement_topics():
    from aether.intake.interviewer import _JUNK_TOPIC
    assert _JUNK_TOPIC.search("leave_policy.pdf") and _JUNK_TOPIC.search("uncovered topics")
    assert not _JUNK_TOPIC.search("sick leave")
