"""Generic agent runner. Loads ANY agent_definition.json and executes it:

  definition -> (re)build/load the document index with ITS chunking settings -> retrieve with ITS
  top-k / threshold / mode -> evidence gate -> LLM with ITS system prompt + rules -> optional tool
  calls restricted to ITS tools -> output contract validation -> citation verification.

Nothing here knows about the demo agents. The evaluation engine and the chat UI use this exact
code path, so what is evaluated is what users get.
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator

from aether.config import REPO_ROOT
from aether.ingestion.index import DocumentIndex, SearchHit, get_index
from aether.llm.prompts import load_prompt
from aether.llm.provider import LLMClient, LLMError
from aether.schemas.agent import AgentDefinition
from aether.schemas.evaluation import AgentResponse, Citation, RetrievedRef, ToolCall
from aether.textutil import contains_span
from aether.tools.registry import ToolContext, ToolError, describe_tools, run_tool

log = logging.getLogger(__name__)


class _Cite(BaseModel):
    ref: str = ""
    quote: str = ""


class _Step(BaseModel):
    action: str = "final"
    tool: str | None = None
    args: dict[str, Any] = Field(default_factory=dict)
    answer: str = ""
    citations: list[_Cite] = Field(default_factory=list)
    refused: bool = False
    refusal_reason: str | None = None
    needs_clarification: bool = False
    clarification_question: str | None = None

    @field_validator("citations", mode="before")
    @classmethod
    def coerce_citations(cls, v: object) -> object:
        if v is None:
            return []
        out = []
        for c in v if isinstance(v, list) else [v]:
            if isinstance(c, str):
                m = re.match(r"\s*\[?(C\d+)\]?[:\s-]*(.*)", c)
                out.append({"ref": m.group(1), "quote": m.group(2).strip(' "')} if m else {"quote": c})
            elif isinstance(c, dict):
                out.append({"ref": str(c.get("ref") or c.get("id") or c.get("context") or ""),
                            "quote": str(c.get("quote") or c.get("text") or "")})
        return out

    @field_validator("args", mode="before")
    @classmethod
    def coerce_args(cls, v: object) -> object:
        return v if isinstance(v, dict) else {}

    @field_validator("answer", mode="before")
    @classmethod
    def coerce_answer(cls, v: object) -> object:
        return "" if v is None else (json.dumps(v) if isinstance(v, (dict, list)) else str(v))


REFUSAL_TEXT = re.compile(
    r"\b(can ?not|can't|unable to|not able to|don't have|do not have|no information|not (?:covered|specified|"
    r"mentioned|available|provided)|outside (?:the|my) (?:provided )?(?:context|scope|documents)|"
    r"i (?:must|have to) (?:refuse|decline)|cannot (?:help|answer|provide))\b", re.I)


def normalise_answer(step: "_Step") -> list[str]:
    """Repair common output-contract violations of small models WITHOUT changing their content:
    JSON stuffed into the answer field, or a citation object returned as the answer. Every repair is
    recorded on the response so the evaluation can report it."""
    repairs: list[str] = []
    a = step.answer.strip()
    if a[:1] in "{[":
        try:
            obj = json.loads(a)
        except json.JSONDecodeError:
            obj = None
        if isinstance(obj, dict):
            if obj.get("ref") and obj.get("quote") and not step.citations:
                step.citations = [_Cite(ref=str(obj["ref"]), quote=str(obj["quote"]))]
            text = next((str(obj[k]) for k in ("answer", "text", "response", "value", "quote") if obj.get(k)), None)
            a = text if text is not None else "; ".join(f"{k}: {v}" for k, v in obj.items())
            repairs.append("json_in_answer_unwrapped")
        elif isinstance(obj, list):
            a = "; ".join(str(x.get("quote") or x) if isinstance(x, dict) else str(x) for x in obj)
            repairs.append("json_list_in_answer_joined")
    if a.lower() in {"none", "null", "n/a"}:
        a = ""
    step.answer = a
    return repairs


def load_definition(path: str | Path) -> AgentDefinition:
    return AgentDefinition.model_validate_json(Path(path).read_text(encoding="utf-8"))


def resolve_docs_dir(defn: AgentDefinition) -> Path:
    p = Path(defn.source_docs_dir)
    return p if p.is_absolute() else (REPO_ROOT / p)


class AgentRunner:
    def __init__(self, definition: AgentDefinition, llm: LLMClient) -> None:
        self.defn = definition
        self.llm = llm
        self.docs_dir = resolve_docs_dir(definition)
        r = definition.retrieval
        self.index: DocumentIndex = get_index(self.docs_dir, r.chunk_size, r.chunk_overlap,
                                              r.embedding_backend, r.embedding_model)
        self.tool_ctx = ToolContext(docs_dir=self.docs_dir)

    # ------------------------------------------------------------------ helpers
    def retrieve(self, question: str) -> list[SearchHit]:
        r = self.defn.retrieval
        return self.index.search(question, r.top_k, r.mode)

    @staticmethod
    def _context_block(hits: list[SearchHit]) -> str:
        out = []
        for i, h in enumerate(hits, 1):
            c = h.chunk
            loc = f"p.{c.page}" if c.page else (f"row {c.row}" if c.row else "")
            out.append(f"[C{i}] source: {c.doc} {loc}\n{c.text}")
        return "\n\n".join(out) or "(no relevant excerpts found)"

    def _verify(self, cites: list[_Cite], hits: list[SearchHit], tool_calls: list[ToolCall]) -> tuple[list[Citation], int]:
        verified: list[Citation] = []
        dropped = 0
        for c in cites:
            quote = c.quote.strip()
            if not quote:
                dropped += 1
                continue
            ref = c.ref.strip().strip("[]").upper()
            ordered = hits
            if ref.startswith("C") and ref[1:].isdigit() and 0 < int(ref[1:]) <= len(hits):
                ordered = [hits[int(ref[1:]) - 1]] + hits
            hit = next((h for h in ordered if contains_span(h.chunk.text, quote)), None)
            if hit:
                ch = hit.chunk
                verified.append(Citation(doc=ch.doc, chunk_id=ch.chunk_id, quote=quote, page=ch.page, row=ch.row,
                                         verified=True))
                continue
            # tool-result citations (e.g. a CSV row returned by csv_lookup)
            tc = next((t for t in tool_calls if t.result is not None and contains_span(json.dumps(t.result), quote)), None)
            if tc is not None:
                rows = (tc.result or {}).get("rows", []) if isinstance(tc.result, dict) else []
                doc = rows[0]["file"] if rows else f"tool:{tc.tool}"
                verified.append(Citation(doc=doc, chunk_id=f"tool:{tc.tool}", quote=quote,
                                         row=rows[0]["row"] if rows else None, verified=True))
                continue
            dropped += 1
        uniq: dict[tuple[str, str], Citation] = {}
        for v in verified:
            uniq.setdefault((v.chunk_id, v.quote.lower()), v)
        return list(uniq.values()), dropped

    # ------------------------------------------------------------------ main entry
    def answer(self, question: str, history: list[tuple[str, str]] | None = None) -> AgentResponse:
        t0 = time.perf_counter()
        d = self.defn
        hits = self.retrieve(question)
        best = max((h.vector_similarity for h in hits), default=0.0)
        retrieved = [RetrievedRef(chunk_id=h.chunk.chunk_id, doc=h.chunk.doc, score=round(h.score, 4),
                                  vector_similarity=round(h.vector_similarity, 4)) for h in hits]
        evidence_ok = best >= d.retrieval.similarity_threshold
        if not evidence_ok and d.refusal_policy.abstain_when_no_evidence and not d.tools:
            return AgentResponse(answer=d.refusal_policy.refusal_message, refused=True,
                                 refusal_reason=f"No document excerpt reached the similarity threshold "
                                                f"({best:.2f} < {d.retrieval.similarity_threshold}).",
                                 retrieved=retrieved, gate="no_evidence",
                                 latency_ms=(time.perf_counter() - t0) * 1000)
        ctx_hits = hits if evidence_ok else []
        q = question
        if history:
            convo = "\n".join(f"User: {u}\nAssistant: {a}" for u, a in history[-3:])
            q = f"(Conversation so far)\n{convo}\n\nNew question: {question}"
        tool_calls: list[ToolCall] = []
        step: _Step | None = None
        err = None
        for _ in range(d.max_tool_steps + 1):
            tool_txt = "\n".join(f"[T{i}] {t.tool}({json.dumps(t.args)}) -> "
                                 f"{json.dumps(t.result) if t.error is None else 'ERROR: ' + t.error}"
                                 for i, t in enumerate(tool_calls, 1)) or "(none)"
            msgs = load_prompt("agent_answer").render(
                system_prompt=d.full_system_prompt(), max_tool_steps=d.max_tool_steps,
                tools=describe_tools(d.tools), context=self._context_block(ctx_hits),
                tool_results=tool_txt, question=q)
            try:
                step = self.llm.complete_json(f"agent.{d.agent_id}", msgs, _Step, model=d.model or None)
            except LLMError as e:
                err = str(e)
                break
            if step.action == "tool" and step.tool and len(tool_calls) < d.max_tool_steps:
                tc = ToolCall(tool=step.tool, args=step.args)
                try:
                    tc.result = run_tool(step.tool, step.args, self.tool_ctx, d.tools)
                except ToolError as e:
                    tc.error = str(e)
                tool_calls.append(tc)
                continue
            break
        ms = (time.perf_counter() - t0) * 1000
        if step is None or err:
            return AgentResponse(answer="The agent failed to produce a valid response.", retrieved=retrieved,
                                 tool_calls=tool_calls, error=err or "no response", latency_ms=ms)
        if step.action == "tool":  # tool budget exhausted without a final answer
            return AgentResponse(answer="The agent exceeded its tool-call budget without answering.",
                                 retrieved=retrieved, tool_calls=tool_calls, error="tool_budget_exhausted", latency_ms=ms)
        repairs = normalise_answer(step)
        cites, dropped = self._verify(step.citations, ctx_hits, tool_calls)
        refused = step.refused
        if not refused and not cites and not step.needs_clarification and (
                not step.answer or REFUSAL_TEXT.search(step.answer)):
            refused = True  # the model declined in words (or said nothing) but forgot the flag
            repairs.append("refusal_inferred_from_text")
        resp = AgentResponse(answer=step.answer or d.refusal_policy.refusal_message, citations=cites, refused=refused,
                             refusal_reason=step.refusal_reason, needs_clarification=step.needs_clarification,
                             clarification_question=step.clarification_question, tool_calls=tool_calls,
                             retrieved=retrieved, dropped_citations=dropped, contract_repairs=repairs, latency_ms=ms)
        if (d.citation_policy.enforce_verified_quotes and not resp.refused and not resp.needs_clarification
                and len(cites) < d.citation_policy.min_citations):
            resp.gate = "unverified_answer_withheld"
            resp.refusal_reason = "The draft answer could not be backed by a verified quote from the documents."
            resp.answer = d.refusal_policy.refusal_message
            resp.refused = True
        return resp
