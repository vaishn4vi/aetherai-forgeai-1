"""Critic: turns classified failures into targeted patches.

Retrieval and refusal problems get deterministic parameter fixes (explainable, bounded).
Prompt defects and hallucinations get ONE general rule written by the LLM critic. To stop the
optimizer from overfitting to the test set, a rule is rejected automatically if it contains a digit
or any 3-word sequence from ANY evaluation question or expected fact (including the held-out set);
a rejected rule is replaced by a generic rule from a fixed library.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from pydantic import BaseModel

from aether.llm.prompts import load_prompt
from aether.llm.provider import LLMClient, LLMError
from aether.optimizer.patches import patch_key
from aether.schemas.agent import AgentDefinition
from aether.schemas.evaluation import CaseResult, EvalCase
from aether.schemas.optimization import Patch
from aether.textutil import content_tokens

RULE_LIBRARY = {
    "prompt_defect": "Before answering, read every context block, include every fact that answers the question, "
                     "and cite each fact with its context id and an exact quote copied from that block.",
    "hallucination": "Never state a figure, date, name or condition unless it appears word-for-word in a context "
                     "block or tool result; if it does not, say the documents do not specify it.",
    "wrong_refusal_over": "If any context block contains information that answers the question, answer with what "
                          "it states and cite it; refuse only when no block is relevant.",
    "wrong_refusal_missed": "If the question is about a topic you must refuse, or no context block directly "
                            "addresses it, refuse even if you know the answer from general knowledge.",
    "clarify": "If the answer differs between several cases in the context and the question does not say which "
               "case applies, ask one clarifying question and briefly list the cases with citations.",
}


class _Critique(BaseModel):
    root_cause: str = ""
    rule: str


def _ngrams(text: str, n: int = 3) -> set[tuple[str, ...]]:
    t = content_tokens(text)
    return {tuple(t[i:i + n]) for i in range(len(t) - n + 1)}


def rule_leaks(rule: str, cases: list[EvalCase]) -> str | None:
    if any(ch.isdigit() for ch in rule):
        return "contains a digit"
    if len(rule.split()) > 60:
        return "longer than 60 words"
    grams = _ngrams(rule)
    for c in cases:
        for src in [c.question, *c.expected_facts]:
            if grams & _ngrams(src):
                return f"copies wording from eval case {c.case_id}"
    return None


class Critic:
    def __init__(self, llm: LLMClient, all_cases: list[EvalCase]) -> None:
        self.llm = llm
        self.cases = all_cases
        self.by_id = {c.case_id: c for c in all_cases}
        self.rejected_rules: list[dict[str, str]] = []
        self._used_rules: set[str] = set()

    def _rule(self, category: str, failed: list[CaseResult], defn: AgentDefinition, lib_key: str) -> tuple[str, str]:
        txt = "\n\n".join(
            f"- Q: {r.question}\n  agent answer: {r.response.answer[:300]}\n  diagnosis: {r.failure_reason}"
            for r in failed[:5])
        try:
            out = self.llm.complete_json("critic.rule", load_prompt("critic_rule").render(
                category=category, system_prompt=defn.full_system_prompt(), cases=txt), _Critique)
            rule = out.rule.strip()
            leak = rule_leaks(rule, self.cases)
            if not leak and rule and rule not in defn.prompt_rules and rule not in self._used_rules:
                self._used_rules.add(rule)
                return rule, out.root_cause or category
            self.rejected_rules.append({"rule": rule, "reason": leak or "empty or already tried"})
        except LLMError as e:
            self.llm.record_fallback("critic.rule", str(e))
        lib = RULE_LIBRARY[lib_key]
        self._used_rules.add(lib)
        return lib, f"{category} (generic rule from library)"

    def propose(self, defn: AgentDefinition, failed: list[CaseResult], tried: set[str]) -> tuple[list[Patch], list[str]]:
        groups: dict[str, list[CaseResult]] = defaultdict(list)
        for r in failed:
            if r.failure_category:
                groups[r.failure_category].append(r)
        patches: list[Patch] = []
        causes: list[str] = []
        r_cfg = defn.retrieval

        def add(p: Patch) -> bool:
            if patch_key(p) in tried or any(patch_key(x) == patch_key(p) for x in patches):
                return False
            patches.append(p)
            return True

        for cat, rs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            ids = [r.case_id for r in rs]
            if cat == "retrieval_miss":
                gated = sum(r.response.gate == "no_evidence" for r in rs)
                cands = []
                if gated * 2 >= len(rs) and r_cfg.similarity_threshold > 0.1:
                    cands.append(Patch(op="set", path="retrieval.similarity_threshold",
                                       value=round(max(0.1, r_cfg.similarity_threshold - 0.05), 2),
                                       reason=f"{gated}/{len(rs)} misses were refused by the evidence gate although "
                                              f"documents exist; lowering the abstain threshold slightly."))
                if r_cfg.top_k < 12:
                    cands.append(Patch(op="set", path="retrieval.top_k", value=min(12, r_cfg.top_k + 3),
                                       reason="Expected evidence was outside the top-k; widening retrieval."))
                if r_cfg.mode == "vector":
                    cands.append(Patch(op="set", path="retrieval.mode", value="hybrid",
                                       reason="Adding BM25 keyword matching for exact terms/identifiers missed by embeddings."))
                if r_cfg.chunk_size > 500:
                    cands.append(Patch(op="set", path="retrieval.chunk_size", value=r_cfg.chunk_size - 200,
                                       reason="Smaller chunks give more focused embeddings for specific facts."))
                for p in cands:
                    p.addresses, p.failure_category = ids, cat
                    if add(p):
                        causes.append(f"retrieval_miss ×{len(rs)}: {rs[0].failure_reason}")
                        break
            elif cat == "hallucination":
                if not defn.citation_policy.enforce_verified_quotes:
                    p = Patch(op="set", path="citation_policy.enforce_verified_quotes", value=True,
                              reason="Answers with figures absent from the context: withhold any answer that "
                                     "cannot be backed by a verified verbatim quote.", addresses=ids, failure_category=cat)
                else:
                    rule, cause = self._rule(cat, rs, defn, "hallucination")
                    p = Patch(op="append_rule", path="prompt_rules", value=rule, reason=cause, addresses=ids,
                              failure_category=cat)
                if add(p):
                    causes.append(f"hallucination ×{len(rs)}: {rs[0].failure_reason}")
            elif cat == "wrong_refusal":
                missed = [r for r in rs if r.expected_behavior == "refuse"]
                over = [r for r in rs if r.expected_behavior != "refuse"]
                if missed:
                    topics = [self.by_id[r.case_id].topic for r in missed if self.by_id[r.case_id].topic]
                    existing = {t.lower() for t in defn.refusal_policy.must_refuse_topics + defn.refusal_policy.unsupported_topics}
                    new_topic = next((t for t, _ in Counter(topics).most_common() if t.lower() not in existing), None)
                    if new_topic:
                        p = Patch(op="add_refusal_topic", path="refusal_policy.must_refuse_topics", value=new_topic,
                                  reason="Agent answered questions on a topic the documents do not support.",
                                  addresses=[r.case_id for r in missed], failure_category=cat)
                    else:
                        rule, cause = self._rule("wrong_refusal (answered out-of-scope questions)", missed, defn,
                                                 "wrong_refusal_missed")
                        p = Patch(op="append_rule", path="prompt_rules", value=rule, reason=cause,
                                  addresses=[r.case_id for r in missed], failure_category=cat)
                    if add(p):
                        causes.append(f"missed refusal ×{len(missed)}")
                if over:
                    rule, cause = self._rule("wrong_refusal (refused answerable questions)", over, defn,
                                             "wrong_refusal_over")
                    if add(Patch(op="append_rule", path="prompt_rules", value=rule, reason=cause,
                                 addresses=[r.case_id for r in over], failure_category=cat)):
                        causes.append(f"over-refusal ×{len(over)}")
            elif cat == "prompt_defect":
                key = "clarify" if all(r.expected_behavior == "clarify" for r in rs) else "prompt_defect"
                rule, cause = self._rule(cat, rs, defn, key)
                if add(Patch(op="append_rule", path="prompt_rules", value=rule, reason=cause, addresses=ids,
                             failure_category=cat)):
                    causes.append(f"prompt_defect ×{len(rs)}: {cause}")
            if len(patches) >= 3:  # small, attributable change sets
                break
        return patches, causes
