"""Agent definition generator.

* System prompt: written by the LLM from the requirements (fallback: a requirements-driven template).
* Retrieval configuration: deterministic heuristics from document statistics, each with a recorded reason.
* Tools: from the tool selector. Refusal policy: must-refuse topics + topics the groundability guard
  found unsupported – so gaps in the documents become refusals instead of hallucinations.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from pathlib import Path

from pydantic import BaseModel

from aether.config import REPO_ROOT, get_settings
from aether.llm.prompts import load_prompt
from aether.llm.provider import LLMClient, LLMError
from aether.schemas.agent import AgentDefinition, CitationPolicy, RefusalPolicy, RetrievalConfig, ToolDecision
from aether.schemas.documents import DocumentInventory
from aether.schemas.grounding import GroundingReport
from aether.schemas.requirements import Requirements

_ID_PATTERN = re.compile(r"\b[A-Z]{1,4}-?\d{2,}[A-Z0-9-]*\b")


class _SP(BaseModel):
    system_prompt: str


def rag_config(inv: DocumentInventory) -> tuple[RetrievalConfig, dict[str, str]]:
    s = get_settings()
    why: dict[str, str] = {}
    prose = [d for d in inv.documents if d.doc_type != "csv"]
    has_csv = any(d.doc_type == "csv" for d in inv.documents)
    avg_section = 0.0
    if prose:
        avg_section = sum(d.chars / max(1, len(d.headings) or 1) for d in prose) / len(prose)
    chunk = 800 if avg_section == 0 else int(min(1200, max(500, avg_section * 0.9)) // 50 * 50)
    why["chunk_size"] = (f"Average section length ≈{avg_section:.0f} chars; chunk size {chunk} keeps most "
                         f"sections whole so a rule and its exceptions stay together.")
    overlap = int(chunk * 0.15)
    why["chunk_overlap"] = "15% overlap so sentences split at a boundary remain retrievable."
    top_k = 6 if (has_csv or inv.total_chunks > 60) else 5
    why["top_k"] = f"{inv.total_chunks} chunks in total; top-{top_k} balances recall against prompt length."
    thr = 0.20 if s.embedding_backend == "hashing" else 0.30
    why["similarity_threshold"] = (f"Below {thr} cosine similarity ({s.embedding_backend} embedder) the best excerpt is "
                                   f"typically unrelated, so the agent abstains instead of answering from noise.")
    ids = sum(len(_ID_PATTERN.findall(" ".join(d.key_terms + d.headings).upper())) for d in inv.documents)
    mode = "hybrid" if (has_csv or ids >= 3) else "vector"
    why["mode"] = ("Hybrid (BM25 + vector) because the data contains identifiers / tabular rows that semantic "
                   "embeddings match poorly." if mode == "hybrid" else "Vector search: prose policy documents.")
    cfg = RetrievalConfig(chunk_size=chunk, chunk_overlap=overlap, top_k=top_k, similarity_threshold=thr, mode=mode,
                          embedding_backend=s.embedding_backend, embedding_model=s.embedding_model)
    return cfg, why


def _template_prompt(req: Requirements) -> str:
    return (f"You are {req.agent_name}, an assistant for {req.audience}. Your purpose: {req.scope}\n"
            f"Tone: {req.tone}.\n"
            f"You answer questions about: {', '.join(req.must_answer_topics)}.\n"
            "Answer ONLY from the provided context excerpts and tool results. Cite every factual statement "
            "with the context id and an exact quote. If the context does not contain the answer, say that "
            "you cannot answer from the available documents and refuse; never guess or use outside knowledge. "
            "If a question is ambiguous and the answer depends on which case the user means, ask one short "
            "clarifying question.")


def _rel(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(p.resolve())


def generate_agent(llm: LLMClient, req: Requirements, grounding: GroundingReport, inv: DocumentInventory,
                   tool_decisions: list[ToolDecision], docs_dir: Path) -> AgentDefinition:
    tools = [t.name for t in tool_decisions if t.selected]
    msgs = load_prompt("agent_system_prompt").render(requirements=req.model_dump_json(indent=2,
                                                                                      exclude={"clarifications"}),
                                                     tools=", ".join(tools) or "none")
    try:
        sp = llm.complete_json("generator.system_prompt", msgs, _SP).system_prompt.strip()
        if len(sp) < 80:
            raise LLMError("system prompt too short")
    except LLMError as e:
        llm.record_fallback("generator.system_prompt", str(e))
        sp = _template_prompt(req)
    cfg, why = rag_config(inv)
    slug = re.sub(r"[^a-z0-9]+", "_", req.agent_name.lower()).strip("_")[:40] or "agent"
    agent_id = f"{slug}_{hashlib.sha1((req.scope + str(docs_dir)).encode()).hexdigest()[:6]}"
    return AgentDefinition(
        agent_id=agent_id, name=req.agent_name, version=0,
        created_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        description=req.scope, audience=req.audience, tone=req.tone, system_prompt=sp,
        retrieval=cfg, tools=tools, tool_decisions=tool_decisions,
        refusal_policy=RefusalPolicy(must_refuse_topics=req.must_refuse_topics,
                                     unsupported_topics=grounding.unsupported),
        citation_policy=CitationPolicy(),
        source_docs_dir=_rel(docs_dir), source_docs=[d.name for d in inv.documents],
        model=get_settings().gen_model,
        changelog=[{"version": 0, "change": "created by ForgeAI generator", "retrieval_rationale": why}],
    )
