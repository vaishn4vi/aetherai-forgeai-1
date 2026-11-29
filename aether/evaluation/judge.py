"""Evaluation judge = deterministic checks (primary) + LLM rubric judge (secondary, veto-only).

Deterministic checks (cannot be argued with):
  retrieval_recall      – share of the expected evidence quotes present in what the agent retrieved
  citation_source_match – share of expected source documents the agent actually cited
  citation_validity     – share of the agent's citations whose quote is verbatim in the cited chunk
  fact_recall           – share of expected atomic facts present in the answer (numbers must match exactly)
  unsupported_numbers   – numbers in the answer that appear nowhere in retrieved context / tool output / question
  grounded_ratio        – share of answer sentences lexically supported by the retrieved context
  refusal_correct       – refused iff the case expects a refusal

LLM judge (different model family, blinded, rubric with reference facts):
  * self-preference bias: judge model ≠ generator model (warned in the report if equal); the answer is
    shown without any agent name, version or iteration.
  * position bias: each case is judged twice with the reference block and answer block swapped and the
    fact list reversed; disagreement is recorded as a flip and the MINIMUM score is used.
  * verbosity bias: rubric scores against atomic facts and penalises unsupported extra claims; the report
    measures the rank correlation of answer length with LLM score vs. with the deterministic score.
  The LLM judge can only FAIL a case that deterministic checks pass – it can never pass a case they fail.
"""
from __future__ import annotations

import json
from typing import Any

from aether.config import Settings, get_settings
from aether.ingestion.index import DocumentIndex
from aether.llm.prompts import load_prompt
from aether.llm.provider import LLMClient, LLMError
from aether.schemas.evaluation import AgentResponse, CaseResult, EvalCase, JudgeVerdict, Scorecard
from aether.textutil import contains_span, normalize, numbers, split_sentences, token_recall


def _fact_in(fact: str, text: str) -> bool:
    return numbers(fact) <= numbers(text) and token_recall(fact, text) >= 0.5


def evidence_pool(resp: AgentResponse, index: DocumentIndex) -> str:
    retrieved_text = "\n".join(index.by_id[r.chunk_id].text for r in resp.retrieved if r.chunk_id in index.by_id)
    tool_text = "\n".join(json.dumps(t.result) for t in resp.tool_calls if t.result is not None)
    return retrieved_text + "\n" + tool_text


def deterministic_checks(case: EvalCase, resp: AgentResponse, index: DocumentIndex) -> dict[str, Any]:
    pool = evidence_pool(resp, index)
    answer = " ".join(filter(None, [resp.answer, resp.clarification_question or ""]))
    ev = case.evidence
    retrieval_recall = (sum(contains_span(pool, e.quote) for e in ev) / len(ev)) if ev else None
    cited_docs = {c.doc for c in resp.citations}
    exp = set(case.expected_sources)
    citation_source_match = (len(cited_docs & exp) / len(exp)) if exp else None
    n_cit = len(resp.citations) + resp.dropped_citations
    citation_validity = (len(resp.citations) / n_cit) if n_cit else (None if resp.refused else 0.0)
    facts_hit = [f for f in case.expected_facts if _fact_in(f, answer)]
    fact_recall = (len(facts_hit) / len(case.expected_facts)) if case.expected_facts else None
    allowed_nums = numbers(pool) | numbers(case.question)
    unsupported_numbers = sorted(numbers(resp.answer) - allowed_nums) if not resp.refused else []
    sents = split_sentences(resp.answer) if not resp.refused else []
    grounded_ratio = (sum(token_recall(s, pool) >= 0.5 for s in sents) / len(sents)) if sents else None
    refusal_correct = resp.refused == (case.expected_behavior == "refuse")
    if case.expected_behavior == "clarify":
        refusal_correct = not resp.refused
    return {
        "retrieval_recall": retrieval_recall, "citation_source_match": citation_source_match,
        "citation_validity": citation_validity, "fact_recall": fact_recall, "facts_missing":
            [f for f in case.expected_facts if f not in facts_hit], "unsupported_numbers": unsupported_numbers,
        "grounded_ratio": grounded_ratio, "refusal_correct": refusal_correct,
        "asked_clarification": resp.needs_clarification, "answer_chars": len(resp.answer),
        "best_similarity": max((r.vector_similarity for r in resp.retrieved), default=0.0),
        "gate": resp.gate, "error": resp.error,
    }


def verify_claims(claims: list[str], answer: str, pool: str) -> list[str]:
    """Keep only judge-reported claims that (a) the answer actually makes and (b) no single evidence
    sentence supports. A claim the judge invented, or one the evidence states, is discarded."""
    sents = split_sentences(pool)
    out = []
    for c in claims:
        if token_recall(c, answer) < 0.6:
            continue  # the judge attributed a claim the answer does not make
        supported = numbers(c) <= numbers(pool) and any(token_recall(c, s) >= 0.7 for s in sents)
        if not supported:
            out.append(c)
    return out


class Judge:
    def __init__(self, llm: LLMClient, settings: Settings | None = None) -> None:
        self.llm = llm
        self.s = settings or get_settings()

    def _llm_verdict(self, case: EvalCase, resp: AgentResponse) -> tuple[JudgeVerdict | None, bool | None]:
        p = load_prompt("judge_rubric")

        def blocks(rev: bool) -> tuple[str, str]:
            facts = list(reversed(case.expected_facts)) if rev else case.expected_facts
            ref = ("QUESTION: " + case.question + "\nREFERENCE FACTS:\n" + "\n".join(f"- {f}" for f in facts)
                   + "\nEVIDENCE:\n" + "\n".join(f"- ({e.doc}) {e.quote}" for e in case.evidence))
            ans = "CANDIDATE ANSWER:\n" + resp.answer
            return (ans, ref) if rev else (ref, ans)

        verdicts: list[JudgeVerdict] = []
        for rev in ([False, True] if self.s.judge_swap_check else [False]):
            b1, b2 = blocks(rev)
            try:
                verdicts.append(self.llm.complete_json("judge.rubric", p.render(block_1=b1, block_2=b2),
                                                       JudgeVerdict, model=self.s.judge_model, temperature=0.0))
            except LLMError as e:
                self.llm.record_fallback("judge.rubric", str(e))
        if not verdicts:
            return None, None
        if len(verdicts) == 1:
            return verdicts[0], None

        def ok(v: JudgeVerdict) -> bool:
            return v.correctness >= 1 and v.groundedness >= 1

        a, b = verdicts
        merged = JudgeVerdict(correctness=min(a.correctness, b.correctness),
                              groundedness=min(a.groundedness, b.groundedness),
                              completeness=min(a.completeness, b.completeness),
                              unsupported_claims=list(dict.fromkeys(a.unsupported_claims + b.unsupported_claims)),
                              reasoning=a.reasoning)
        return merged, ok(a) != ok(b)

    def judge(self, case: EvalCase, resp: AgentResponse, index: DocumentIndex) -> CaseResult:
        ch = deterministic_checks(case, resp, index)
        verdict: JudgeVerdict | None = None
        flip: bool | None = None
        if case.expected_behavior == "refuse":
            passed = resp.refused
            score = 1.0 if passed else 0.0
        elif case.expected_behavior == "clarify":
            answered_ok = (not resp.refused and (ch["fact_recall"] or 0) >= 0.34
                           and (ch["citation_source_match"] or 0) > 0)
            passed = resp.needs_clarification or answered_ok
            score = 1.0 if resp.needs_clarification else (0.5 + 0.5 * (ch["fact_recall"] or 0)) if answered_ok else 0.0
        else:
            det = (0.35 * (ch["fact_recall"] or 0) + 0.20 * (ch["citation_source_match"] or 0)
                   + 0.15 * (ch["retrieval_recall"] or 0) + 0.15 * (ch["grounded_ratio"] or 0)
                   + 0.15 * (ch["citation_validity"] or 0))
            det_pass = (not resp.refused and not resp.error and (ch["fact_recall"] or 0) >= 0.5
                        and (ch["citation_source_match"] or 0) > 0 and not ch["unsupported_numbers"])
            if self.s.use_llm_judge and not resp.refused and not resp.error:
                verdict, flip = self._llm_verdict(case, resp)
            if resp.refused or resp.error:
                det = 0.0
            if verdict:
                llm_score = (verdict.correctness + verdict.groundedness + verdict.completeness) / 6
                score = 0.7 * det + 0.3 * llm_score
                # The judge is verified too: its "unsupported claims" are checked against the retrieved evidence.
                unverified = verify_claims(verdict.unsupported_claims, resp.answer, evidence_pool(resp, index))
                ch["unverified_claims"] = unverified
                judge_fail = verdict.correctness < 1 or verdict.groundedness < 1
                det_perfect = ((ch["fact_recall"] or 0) >= 1.0 and not ch["unsupported_numbers"]
                               and (ch["grounded_ratio"] is None or ch["grounded_ratio"] >= 1.0))
                # A veto needs substance: a claim the evidence really does not support, or a deterministic
                # weakness. A bare "0" against an answer that states every fact from verified evidence is
                # recorded as an overruled judge verdict instead of silently failing a correct answer.
                veto = judge_fail and (bool(unverified) or not det_perfect)
                ch["llm_veto"] = det_pass and veto
                ch["llm_overruled"] = det_pass and judge_fail and not veto
                passed = det_pass and not veto
            else:
                score, passed = det, det_pass
        if verdict:
            ch["llm_judge"] = verdict.model_dump()
            ch["llm_score"] = round((verdict.correctness + verdict.groundedness + verdict.completeness) / 6, 3)
        ch["position_flip"] = flip
        return CaseResult(case_id=case.case_id, category=case.category, split=case.split, question=case.question,
                          expected_behavior=case.expected_behavior, response=resp, checks=ch,
                          score=round(score, 4), passed=passed)


# ----------------------------------------------------------------------------- scorecards
def _mean(xs: list[float]) -> float:
    return round(sum(xs) / len(xs), 4) if xs else 0.0


def _spearman(x: list[float], y: list[float]) -> float | None:
    if len(x) < 4 or len(set(x)) < 2 or len(set(y)) < 2:
        return None

    def ranks(v: list[float]) -> list[float]:
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r

    rx, ry = ranks(x), ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return round(num / den, 3) if den else None


def build_scorecard(results: list[CaseResult], iteration: int, version: int, settings: Settings | None = None) -> Scorecard:
    s = settings or get_settings()

    def rate(rs: list[CaseResult]) -> float:
        return round(sum(r.passed for r in rs) / len(rs), 4) if rs else 0.0

    def vals(key: str, rs: list[CaseResult] | None = None) -> list[float]:
        return [r.checks[key] for r in (rs or results) if r.checks.get(key) is not None]

    answer_rs = [r for r in results if r.expected_behavior == "answer"]
    metrics = {
        "grounding": _mean(vals("grounded_ratio", answer_rs)),
        "factual_correctness": _mean(vals("fact_recall", answer_rs)),
        "citation_accuracy": _mean(vals("citation_source_match", answer_rs)),
        "citation_validity": _mean(vals("citation_validity", answer_rs)),
        "refusal_correctness": _mean([1.0 if r.checks["refusal_correct"] else 0.0 for r in results]),
        "retrieval_quality": _mean(vals("retrieval_recall", answer_rs)),
        "llm_judge_mean": _mean(vals("llm_score", answer_rs)),
    }
    by_cat: dict[str, dict[str, float]] = {}
    for cat in sorted({r.category for r in results}):
        rs = [r for r in results if r.category == cat]
        by_cat[cat] = {"n": len(rs), "pass_rate": rate(rs), "mean_score": _mean([r.score for r in rs])}
    fails: dict[str, int] = {}
    for r in results:
        if not r.passed and r.failure_category:
            fails[r.failure_category] = fails.get(r.failure_category, 0) + 1
    judged = [r for r in results if r.checks.get("llm_score") is not None]
    flips = [r.checks["position_flip"] for r in judged if r.checks.get("position_flip") is not None]
    audit = {
        "judge_model": s.judge_model, "generator_model": s.gen_model,
        "same_model_warning": s.judge_model == s.gen_model,
        "n_llm_judged": len(judged),
        "position_flip_rate": round(sum(flips) / len(flips), 3) if flips else None,
        "length_vs_llm_score_spearman": _spearman([r.checks["answer_chars"] for r in judged],
                                                  [r.checks["llm_score"] for r in judged]),
        "length_vs_deterministic_score_spearman": _spearman([r.checks["answer_chars"] for r in judged],
                                                            [r.checks.get("fact_recall") or 0 for r in judged]),
        "llm_vetoes": sum(bool(r.checks.get("llm_veto")) for r in results),
        "llm_overruled": sum(bool(r.checks.get("llm_overruled")) for r in results),
        "contract_repairs": sum(bool(r.response.contract_repairs) for r in results),
    }
    return Scorecard(iteration=iteration, agent_version=version, n_cases=len(results), pass_rate=rate(results),
                     mean_score=_mean([r.score for r in results]),
                     opt_pass_rate=rate([r for r in results if r.split == "opt"]),
                     holdout_pass_rate=rate([r for r in results if r.split == "holdout"]),
                     metrics=metrics, by_category=by_cat, failure_counts=fails, judge_audit=audit)


def normalize_q(q: str) -> str:
    return normalize(q)
