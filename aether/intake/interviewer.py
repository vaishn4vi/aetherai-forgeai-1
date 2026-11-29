"""Intake interviewer + requirements analyzer.

LLM is used for the reasoning (what is missing, how to phrase requirements). Code enforces the
hard constraints (≤5 questions, schema, non-empty topics) and provides a deterministic fallback
that is recorded in the run log whenever it is used.
"""
from __future__ import annotations

import json
import re

from aether.llm.prompts import load_prompt
from aether.llm.provider import LLMClient, LLMError
from aether.schemas.documents import DocumentInventory
from aether.schemas.requirements import ClarificationAnswer, ClarifyingQuestion, IntakeQuestions, Requirements
from aether.textutil import content_tokens


_JUNK_TOPIC = re.compile(r"\.(pdf|csv|txt|md|docx?)$|^(un)?(covered|supported) topics?$|^(none|n/a|other|misc)$", re.I)


def _fallback_questions(brief: str, inv: DocumentInventory) -> IntakeQuestions:
    low = brief.lower()
    qs = []
    if not re.search(r"\b(employees?|staff|customers?|engineers?|officers?|managers?|users?|team)\b", low):
        qs.append(ClarifyingQuestion(question="Who are the primary users of this assistant?",
                                     why="Audience determines vocabulary and level of detail.",
                                     default_assumption="Internal staff of the organisation."))
    if "tone" not in low:
        qs.append(ClarifyingQuestion(question="What tone should the assistant use?",
                                     why="Tone was not specified.", default_assumption="Professional, concise and friendly."))
    qs.append(ClarifyingQuestion(question="Which topics must the assistant refuse to answer?",
                                 why="Refusal boundaries prevent unsafe or unsupported answers.",
                                 default_assumption="Anything not covered by the provided documents, plus personal or confidential data."))
    if any(d.doc_type == "csv" for d in inv.documents):
        qs.append(ClarifyingQuestion(question="Should the assistant perform calculations (totals, comparisons) on the tabular data?",
                                     why="A CSV file is present.", default_assumption="Yes, using a calculator tool."))
    qs.append(ClarifyingQuestion(question="Where should users be redirected when the assistant cannot answer?",
                                 why="Refusals should be actionable.", default_assumption="The responsible internal team."))
    for i, q in enumerate(qs, 1):
        q.id = f"q{i}"
    return IntakeQuestions(understood_intent=brief[:200], gaps=[q.why for q in qs], questions=qs[:5])


def generate_questions(llm: LLMClient, brief: str, inv: DocumentInventory, max_q: int = 5) -> IntakeQuestions:
    msgs = load_prompt("intake_questions").render(brief=brief, inventory=inv.as_prompt_text())
    try:
        out = llm.complete_json("intake.questions", msgs, IntakeQuestions)
    except LLMError as e:
        llm.record_fallback("intake.questions", str(e))
        out = _fallback_questions(brief, inv)
    out.questions = [q for q in out.questions if q.question.strip()][:max_q]
    for i, q in enumerate(out.questions, 1):
        q.id = q.id or f"q{i}"
    return out


def resolve_answers(questions: IntakeQuestions, answers: dict[str, str]) -> list[ClarificationAnswer]:
    """`answers` maps question id OR question text -> answer. Unanswered questions use the default
    assumption and are marked as such (never silently treated as user input)."""
    out = []
    notes = (answers.get("__notes__") or "").strip()
    if notes:  # free-text stakeholder answers (used for scripted, reproducible demo runs)
        out.append(ClarificationAnswer(question="Stakeholder notes (answers given up-front)", answer=notes, source="user"))
    for q in questions.questions:
        a = (answers.get(q.id) or answers.get(q.question) or "").strip()
        if a:
            out.append(ClarificationAnswer(question=q.question, answer=a, source="user"))
        else:
            out.append(ClarificationAnswer(question=q.question, answer=q.default_assumption or "No preference.",
                                           source="default_assumption"))
    return out


def _fallback_requirements(brief: str, inv: DocumentInventory, clar: list[ClarificationAnswer]) -> Requirements:
    topics = []
    for d in inv.documents:
        topics += [re.sub(r"^\d+(\.\d+)*\.?\s*", "", h) for h in d.headings[1:] if len(h) < 60]
        if len(d.headings) <= 1:
            topics += d.key_terms[:3]
        if d.doc_type == "csv":
            topics.append(f"{d.name.rsplit('.', 1)[0].replace('_', ' ')} data")
    topics = list(dict.fromkeys(t for t in topics if t))[:12] or ["questions about the provided documents"]
    return Requirements(
        agent_name="Document Assistant", scope=brief[:400], audience="Internal staff",
        tone="Professional and concise", must_answer_topics=topics,
        must_refuse_topics=["topics not covered by the provided documents", "personal or confidential data"],
        supported_knowledge=topics, unsupported_knowledge=[],
        required_tools=["csv_lookup", "calculator"] if any(d.doc_type == "csv" for d in inv.documents) else [],
        assumptions=["Requirements derived deterministically from document headings (LLM unavailable)."],
        clarifications=clar)


def analyze_requirements(llm: LLMClient, brief: str, inv: DocumentInventory,
                         clar: list[ClarificationAnswer]) -> Requirements:
    clar_txt = "\n".join(f"- {c.question} -> {c.answer} [{c.source}]" for c in clar) or "(none)"
    msgs = load_prompt("requirements").render(brief=brief, inventory=inv.as_prompt_text(), clarifications=clar_txt)
    try:
        req = llm.complete_json("intake.requirements", msgs, Requirements)
    except LLMError as e:
        llm.record_fallback("intake.requirements", str(e))
        req = _fallback_requirements(brief, inv, clar)
    req.clarifications = clar
    doc_names = {d.name.lower() for d in inv.documents} | {d.name.rsplit(".", 1)[0].lower() for d in inv.documents}
    # normalise + dedupe lists, keep them short noun phrases
    for field in ("must_answer_topics", "must_refuse_topics", "supported_knowledge", "unsupported_knowledge",
                  "required_tools"):
        vals = [str(v).strip().rstrip(".") for v in getattr(req, field) if str(v).strip()]
        if field != "required_tools":
            vals = [v for v in vals if not _JUNK_TOPIC.search(v) and v.lower() not in doc_names]
        setattr(req, field, list(dict.fromkeys(vals))[:15])
    if not req.must_answer_topics:
        req.must_answer_topics = req.supported_knowledge[:8] or ["questions about the provided documents"]
    return req


def brief_keywords(brief: str) -> list[str]:
    return list(dict.fromkeys(content_tokens(brief)))[:40]


def dumps(obj: object) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False)
