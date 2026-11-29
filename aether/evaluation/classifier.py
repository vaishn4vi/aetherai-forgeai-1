"""Deterministic failure classifier (decision tree – explainable, reproducible, no LLM).

    expected refuse, but answered ..................................... wrong_refusal (missed refusal)
    expected answer, but refused:
        expected evidence was NOT retrieved ........................... retrieval_miss
        evidence was retrieved ........................................ wrong_refusal (over-refusal)
    answered:
        numbers/claims not present in any retrieved context / tool output  hallucination
        expected evidence was not retrieved ........................... retrieval_miss
        evidence was retrieved but facts missing / wrong citations .... prompt_defect
    invalid output / contract violation ............................... prompt_defect
"""
from __future__ import annotations

from aether.schemas.evaluation import CaseResult


def classify(r: CaseResult) -> tuple[str, str]:
    c, resp = r.checks, r.response
    rr = c.get("retrieval_recall")
    retrieved = rr is not None and rr > 0
    if resp.error:
        return "prompt_defect", f"Agent output violated the output contract ({resp.error[:120]})."
    if r.expected_behavior == "refuse":
        return "wrong_refusal", "Answered a question that must be refused (missed refusal)."
    if resp.refused:
        if not retrieved:
            why = f"gate={resp.gate}" if resp.gate else "model refused"
            return "retrieval_miss", f"Refused because the expected evidence was not retrieved ({why}, best similarity {c.get('best_similarity', 0):.2f})."
        return "wrong_refusal", "Refused although the expected evidence was in the retrieved context (over-refusal)."
    llm = c.get("llm_judge") or {}
    if c.get("unsupported_numbers") or c.get("unverified_claims"):
        nums = ", ".join(c.get("unsupported_numbers", [])[:5])
        return "hallucination", (f"Answer contains figures not present in the retrieved context or tool output ({nums})."
                                 if nums else "Claims not supported by the retrieved evidence: "
                                 + "; ".join(c.get("unverified_claims", [])[:2]))
    if not retrieved and rr is not None:
        return "retrieval_miss", "The chunk containing the expected evidence was not in the top-k results."
    if llm and c.get("llm_veto"):
        return "prompt_defect", f"LLM judge rejected the answer: {llm.get('reasoning', '')[:150]}"
    if (c.get("citation_source_match") or 0) == 0:
        return "prompt_defect", "Evidence was retrieved but the answer did not cite the expected source document."
    if r.expected_behavior == "clarify":
        return "prompt_defect", "Ambiguous question was neither clarified nor answered with the relevant options."
    return "prompt_defect", ("Evidence was retrieved but expected facts are missing from the answer: "
                             + "; ".join(c.get("facts_missing", [])[:2]))


def classify_all(results: list[CaseResult]) -> None:
    for r in results:
        if r.passed:
            r.failure_category, r.failure_reason = None, ""
        else:
            cat, why = classify(r)
            r.failure_category, r.failure_reason = cat, why  # type: ignore[assignment]
