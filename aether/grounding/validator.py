"""Groundability guard: do the documents actually support what the brief asks for?

For every requested topic:
 1. retrieve the best excerpts (hybrid search);
 2. if even the best excerpt is clearly unrelated (similarity gate) -> unsupported, no LLM call;
 3. otherwise the LLM classifies supported / partial / unsupported and must QUOTE evidence;
 4. code verifies every quote verbatim in the cited excerpt. A "supported" verdict without a
    verified quote is downgraded to "unsupported" – the LLM's word alone is never enough.
"""
from __future__ import annotations

from typing import Callable

from pydantic import BaseModel, Field, field_validator

from aether.ingestion.index import DocumentIndex
from aether.llm.prompts import load_prompt
from aether.llm.provider import LLMClient, LLMError
from aether.schemas.grounding import Evidence, GroundingReport, TopicGrounding
from aether.schemas.requirements import Requirements
from aether.textutil import contains_span, token_recall

SIMILARITY_GATE = 0.15  # below this the best excerpt is unrelated to the topic for any embedder we use


class _Quote(BaseModel):
    chunk_id: str = ""
    quote: str


class _Verdict(BaseModel):
    status: str
    evidence: list[_Quote] = Field(default_factory=list)
    rationale: str = ""

    @field_validator("evidence", mode="before")
    @classmethod
    def _ev(cls, v: object) -> object:
        if v is None:
            return []
        return [{"quote": q} if isinstance(q, str) else q for q in (v if isinstance(v, list) else [v])]


def _topics(req: Requirements) -> list[str]:
    seen, out = set(), []
    for t in req.must_answer_topics + req.supported_knowledge + req.unsupported_knowledge:
        k = t.lower().strip()
        if k and k not in seen:
            seen.add(k)
            out.append(t)
    return out


def assess_topic(llm: LLMClient, index: DocumentIndex, topic: str) -> TopicGrounding:
    hits = index.search(topic, 5, mode="hybrid")
    max_sim = max((h.vector_similarity for h in hits), default=0.0)
    if not hits or max_sim < SIMILARITY_GATE:
        return TopicGrounding(topic=topic, status="unsupported", max_similarity=round(max_sim, 3),
                              rationale="No excerpt is semantically related to this topic.",
                              decided_by="similarity_gate")
    excerpts = "\n\n".join(f"[{h.chunk.chunk_id}] ({h.chunk.doc}) {h.chunk.text}" for h in hits)
    msgs = load_prompt("grounding_topic").render(topic=topic, excerpts=excerpts)
    try:
        v = llm.complete_json("grounding.topic", msgs, _Verdict)
        status = v.status.lower().strip()
        status = status if status in {"supported", "partial", "unsupported"} else "unsupported"
        verified: list[Evidence] = []
        for q in v.evidence:
            cands = [h for h in hits if h.chunk.chunk_id == q.chunk_id] + hits
            for h in cands:
                if contains_span(h.chunk.text, q.quote):
                    verified.append(Evidence(doc=h.chunk.doc, chunk_id=h.chunk.chunk_id, quote=q.quote.strip(),
                                             similarity=round(h.vector_similarity, 3)))
                    break
        rationale = v.rationale
        if status in {"supported", "partial"} and not verified:
            status = "unsupported"
            rationale = f"Downgraded: the model claimed '{v.status}' but none of its quotes could be verified verbatim. {rationale}"
        return TopicGrounding(topic=topic, status=status, max_similarity=round(max_sim, 3),  # type: ignore[arg-type]
                              evidence=verified[:3], rationale=rationale)
    except LLMError as e:
        llm.record_fallback("grounding.topic", str(e))
        best = hits[0]
        rec = token_recall(topic, best.chunk.text)
        status = "partial" if (rec >= 0.6 and max_sim >= 0.35) else "unsupported"
        return TopicGrounding(topic=topic, status=status, max_similarity=round(max_sim, 3),  # type: ignore[arg-type]
                              evidence=[Evidence(doc=best.chunk.doc, chunk_id=best.chunk.chunk_id,
                                                 quote=best.chunk.text[:200], similarity=round(max_sim, 3))] if status == "partial" else [],
                              rationale=f"Deterministic fallback (token recall {rec:.2f}); never marked fully supported without the LLM.",
                              decided_by="deterministic_fallback")


def validate_groundability(llm: LLMClient, index: DocumentIndex, req: Requirements,
                           progress: "Callable[[str], None] | None" = None) -> GroundingReport:
    topics = _topics(req)
    results = []
    for i, t in enumerate(topics, 1):
        if progress:
            progress(f"grounding topic {i}/{len(topics)}: {t}")
        results.append(assess_topic(llm, index, t))
    sup = [r.topic for r in results if r.status == "supported"]
    par = [r.topic for r in results if r.status == "partial"]
    uns = [r.topic for r in results if r.status == "unsupported"]
    must = {t.lower() for t in req.must_answer_topics}
    must_res = [r for r in results if r.topic.lower() in must]
    cov = sum(1.0 if r.status == "supported" else 0.5 if r.status == "partial" else 0.0 for r in must_res)
    coverage = cov / max(1, len(must_res))
    recs = []
    for t in uns:
        recs.append(f"'{t}' is not supported by the documents: add a document that covers it, or keep it in the "
                    f"refusal policy (the generated agent will refuse it rather than invent an answer).")
    for t in par:
        recs.append(f"'{t}' is only partially covered: answers will be limited to what the cited excerpts state.")
    if not sup:
        decision = "block"
        recs.insert(0, "No requested topic is supported by the documents. Agent generation is blocked.")
    elif coverage < 0.25:
        decision = "block"
        recs.insert(0, f"Only {coverage:.0%} of must-answer topics are grounded. Agent generation is blocked.")
    elif par or uns:
        decision = "proceed_with_warnings"
    else:
        decision = "proceed"
    return GroundingReport(topics=results, supported=sup, partial=par, unsupported=uns,
                           coverage_ratio=round(coverage, 3), decision=decision, recommendations=recs)  # type: ignore[arg-type]
