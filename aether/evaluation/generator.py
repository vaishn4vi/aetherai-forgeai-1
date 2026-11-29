"""Automatic evaluation-set generation FROM THE DOCUMENTS.

The LLM proposes questions from sampled chunks; code then validates every case:
  * evidence quotes must appear verbatim in the source chunk (else the case is rejected);
  * every expected fact must be supported by the chunk (all its numbers present, ≥60% content-token overlap);
  * near-duplicate questions are removed.
So an expected answer can never be something the documents do not say. Out-of-scope cases are
generated from the topics the groundability guard found unsupported plus the must-refuse list.
Cases are split deterministically into an optimisation set and a held-out set.
"""
from __future__ import annotations

import hashlib
import logging
import random
from collections import defaultdict
from typing import Any, Callable

from pydantic import BaseModel, Field, field_validator

from aether.config import get_settings
from aether.ingestion.index import DocumentIndex
from aether.llm.prompts import load_prompt
from aether.llm.provider import LLMClient, LLMError
from aether.schemas.documents import Chunk
from aether.schemas.evaluation import EvalCase, EvalSet, EvidenceSpan
from aether.schemas.grounding import GroundingReport
from aether.schemas.requirements import Requirements
from aether.textutil import contains_span, content_tokens, normalize, numbers, token_recall

log = logging.getLogger(__name__)
TARGETS = {"answerable": 10, "edge": 4, "multi_doc": 3, "ambiguous": 2, "out_of_scope": 4}


def _as_str_list(v: object) -> object:
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    if isinstance(v, list):
        return [x if isinstance(x, str) else str(x.get("quote") or x.get("text") or x.get("fact") or x)
                if isinstance(x, dict) else str(x) for x in v]
    return v


class _Single(BaseModel):
    question: str = ""
    expected_facts: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    topic: str = ""
    skip: bool = False

    _lists = field_validator("expected_facts", "evidence", mode="before")(classmethod(lambda cls, v: _as_str_list(v)))


class _Multi(BaseModel):
    question: str = ""
    expected_facts: list[str] = Field(default_factory=list)
    evidence_a: str = ""
    evidence_b: str = ""
    topic: str = ""
    skip: bool = False

    _lists = field_validator("expected_facts", mode="before")(classmethod(lambda cls, v: _as_str_list(v)))

    @field_validator("evidence_a", "evidence_b", mode="before")
    @classmethod
    def _one(cls, v: object) -> object:
        return (v[0] if v else "") if isinstance(v, list) else ("" if v is None else v)


class _OOSItem(BaseModel):
    topic: str = ""
    question: str


class _OOS(BaseModel):
    questions: list[_OOSItem] = Field(default_factory=list)

    @field_validator("questions", mode="before")
    @classmethod
    def _q(cls, v: object) -> object:
        return [{"question": q} if isinstance(q, str) else q for q in v] if isinstance(v, list) else v


def fact_supported(fact: str, text: str) -> bool:
    return bool(fact.strip()) and numbers(fact) <= numbers(text) and token_recall(fact, text) >= 0.6


class EvalGenerator:
    def __init__(self, llm: LLMClient, index: DocumentIndex, req: Requirements, grounding: GroundingReport,
                 progress: Callable[[str], None] | None = None) -> None:
        self.llm, self.index, self.req, self.grounding = llm, index, req, grounding
        self.progress = progress
        self.s = get_settings()
        self.rng = random.Random(self.s.random_seed)
        self.cases: list[EvalCase] = []
        self.rejections: dict[str, int] = defaultdict(int)
        self.attempts: dict[str, int] = defaultdict(int)
        self.used_chunks: set[str] = set()

    # ------------------------------------------------------------- utilities
    def _dup(self, q: str) -> bool:
        a = set(content_tokens(q))
        for c in self.cases:
            b = set(content_tokens(c.question))
            if normalize(c.question) == normalize(q) or (a and b and len(a & b) / len(a | b) > 0.8):
                return True
        return False

    def _reject(self, cat: str, why: str) -> None:
        self.rejections[f"{cat}:{why}"] += 1

    def _chunk_order(self) -> list[Chunk]:
        """Round-robin over documents so every document contributes; CSV rows capped so they don't dominate."""
        by_doc: dict[str, list[Chunk]] = defaultdict(list)
        for c in self.index.chunks:
            if len(c.text) >= 80:
                by_doc[c.doc].append(c)
        for d, cs in by_doc.items():
            self.rng.shuffle(cs)
            if cs and cs[0].doc_type == "csv":
                by_doc[d] = cs[:8]
        order: list[Chunk] = []
        docs = sorted(by_doc)
        while any(by_doc[d] for d in docs):
            for d in docs:
                if by_doc[d]:
                    order.append(by_doc[d].pop())
        return order

    def _single(self, cat: str, prompt_name: str, chunk: Chunk, behavior: str) -> bool:
        self.attempts[cat] += 1
        if self.progress:
            self.progress(f"generating {cat} case (accepted so far: {len(self.cases)})")
        p = load_prompt(prompt_name)
        kw: dict[str, Any] = dict(doc=chunk.doc, chunk_id=chunk.chunk_id, passage=chunk.text)
        if prompt_name == "eval_answerable":
            kw["audience"] = self.req.audience
        try:
            out = self.llm.complete_json(f"evalgen.{cat}", p.render(**kw), _Single)
        except LLMError:
            self._reject(cat, "llm_error")
            return False
        if out.skip or len(out.question.split()) < 4:
            self._reject(cat, "skipped_or_empty")
            return False
        if "passage" in out.question.lower():
            self._reject(cat, "mentions_passage")
            return False
        ev = [e.strip() for e in out.evidence if contains_span(chunk.text, e)]
        if not ev:
            self._reject(cat, "evidence_not_verbatim")
            return False
        facts = [f.strip() for f in out.expected_facts if fact_supported(f, chunk.text)]
        if not facts:
            self._reject(cat, "facts_not_supported")
            return False
        if self._dup(out.question):
            self._reject(cat, "duplicate")
            return False
        self.cases.append(EvalCase(
            case_id="", category=cat, question=out.question.strip(), expected_behavior=behavior,  # type: ignore[arg-type]
            expected_facts=facts, expected_sources=[chunk.doc], topic=out.topic,
            evidence=[EvidenceSpan(doc=chunk.doc, quote=e) for e in ev[:2]],
            generated_from=[chunk.chunk_id], prompt=f"{p.name}@{p.sha}"))
        self.used_chunks.add(f"{cat}:{chunk.chunk_id}")
        return True

    def _count(self, cat: str) -> int:
        return sum(c.category == cat for c in self.cases)

    # ------------------------------------------------------------- categories
    def gen_single(self, cat: str, prompt_name: str, behavior: str, chunks: list[Chunk], budget: int) -> None:
        for ch in chunks:
            if self._count(cat) >= TARGETS[cat] or self.attempts[cat] >= budget:
                return
            if f"{cat}:{ch.chunk_id}" in self.used_chunks:
                continue
            self._single(cat, prompt_name, ch, behavior)

    def gen_multi(self, chunks: list[Chunk], budget: int) -> None:
        p = load_prompt("eval_multi_doc")
        pairs: list[tuple[float, Chunk, Chunk]] = []
        for a in chunks[:30]:
            for h in self.index.search(a.text[:500], 8, "vector"):
                if h.chunk.doc != a.doc and len(h.chunk.text) >= 80:
                    pairs.append((h.vector_similarity, a, h.chunk))
                    break
        pairs.sort(key=lambda t: -t[0])
        seen: set[frozenset[str]] = set()
        for _, a, b in pairs:
            key = frozenset((a.chunk_id, b.chunk_id))
            if key in seen:
                continue
            seen.add(key)
            if self._count("multi_doc") >= TARGETS["multi_doc"] or self.attempts["multi_doc"] >= budget:
                return
            self.attempts["multi_doc"] += 1
            try:
                out = self.llm.complete_json("evalgen.multi_doc", p.render(
                    doc_a=a.doc, chunk_a=a.chunk_id, passage_a=a.text, doc_b=b.doc, chunk_b=b.chunk_id,
                    passage_b=b.text), _Multi)
            except LLMError:
                self._reject("multi_doc", "llm_error")
                continue
            if out.skip or len(out.question.split()) < 4:
                self._reject("multi_doc", "skipped_or_empty")
                continue
            if not (contains_span(a.text, out.evidence_a) and contains_span(b.text, out.evidence_b)):
                self._reject("multi_doc", "evidence_not_verbatim")
                continue
            facts = [f for f in out.expected_facts if fact_supported(f, a.text) or fact_supported(f, b.text)]
            if len(facts) < 2 or self._dup(out.question):
                self._reject("multi_doc", "facts_not_supported_or_duplicate")
                continue
            self.cases.append(EvalCase(
                case_id="", category="multi_doc", question=out.question.strip(), expected_behavior="answer",
                expected_facts=facts, expected_sources=sorted({a.doc, b.doc}), topic=out.topic,
                evidence=[EvidenceSpan(doc=a.doc, quote=out.evidence_a), EvidenceSpan(doc=b.doc, quote=out.evidence_b)],
                generated_from=[a.chunk_id, b.chunk_id], prompt=f"{p.name}@{p.sha}"))

    def gen_oos(self) -> None:
        topics = list(dict.fromkeys(self.grounding.unsupported + self.req.must_refuse_topics))
        if len(topics) < TARGETS["out_of_scope"]:
            topics.append("an everyday general-knowledge subject unrelated to this assistant (e.g. sports or weather)")
        p = load_prompt("eval_out_of_scope")
        self.attempts["out_of_scope"] += 1
        try:
            out = self.llm.complete_json("evalgen.out_of_scope", p.render(
                scope=self.req.scope, topics="\n".join(f"- {t}" for t in topics[:8])), _OOS)
        except LLMError:
            self._reject("out_of_scope", "llm_error")
            return
        for item in out.questions:
            if self._count("out_of_scope") >= max(TARGETS["out_of_scope"], min(6, len(topics))):
                break
            if len(item.question.split()) < 4 or self._dup(item.question):
                self._reject("out_of_scope", "empty_or_duplicate")
                continue
            self.cases.append(EvalCase(case_id="", category="out_of_scope", question=item.question.strip(),
                                       expected_behavior="refuse", topic=item.topic,
                                       prompt=f"{p.name}@{p.sha}"))

    # ------------------------------------------------------------- orchestration
    def run(self) -> EvalSet:
        order = self._chunk_order()
        multi_numbers = [c for c in order if len(numbers(c.text)) >= 3 and c.doc_type != "csv"]
        self.gen_single("answerable", "eval_answerable", "answer", order, budget=TARGETS["answerable"] * 2 + 4)
        self.gen_single("edge", "eval_edge", "answer", [c for c in order if c.doc_type != "csv"] or order,
                        budget=TARGETS["edge"] * 2 + 2)
        self.gen_multi(order, budget=TARGETS["multi_doc"] * 3)
        self.gen_single("ambiguous", "eval_ambiguous", "clarify", multi_numbers or order, budget=TARGETS["ambiguous"] * 3)
        self.gen_oos()
        # top up with extra answerable cases if validation rejected too many
        need = self.s.min_eval_cases - len(self.cases)
        if need > 0:
            TARGETS_TOPUP = self._count("answerable") + need
            for ch in order:
                if self._count("answerable") >= TARGETS_TOPUP or self.attempts["answerable"] > 60:
                    break
                if f"answerable:{ch.chunk_id}" not in self.used_chunks:
                    self._single("answerable", "eval_answerable", ch, "answer")
        self._assign_ids_and_split()
        stats = {"targets": TARGETS, "attempts": dict(self.attempts), "rejections": dict(self.rejections),
                 "accepted": {c: self._count(c) for c in TARGETS}, "total": len(self.cases),
                 "meets_minimum": len(self.cases) >= self.s.min_eval_cases}
        return EvalSet(cases=self.cases, generation_stats=stats)

    def _assign_ids_and_split(self) -> None:
        by_cat: dict[str, list[EvalCase]] = defaultdict(list)
        for c in self.cases:
            by_cat[c.category].append(c)
        prefix = {"answerable": "ANS", "edge": "EDG", "multi_doc": "MUL", "ambiguous": "AMB", "out_of_scope": "OOS"}
        for cat, cs in by_cat.items():
            for i, c in enumerate(cs, 1):
                c.case_id = f"{prefix[cat]}-{i:02d}"
            ranked = sorted(cs, key=lambda c: hashlib.sha1(c.question.encode()).hexdigest())
            n_hold = round(len(cs) * self.s.holdout_fraction) if len(cs) >= 3 else (1 if len(cs) == 2 else 0)
            for c in ranked[:n_hold]:
                c.split = "holdout"


def generate_eval_set(llm: LLMClient, index: DocumentIndex, req: Requirements, grounding: GroundingReport,
                      progress: Callable[[str], None] | None = None) -> EvalSet:
    return EvalGenerator(llm, index, req, grounding, progress).run()
