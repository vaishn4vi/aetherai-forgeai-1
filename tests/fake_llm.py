"""Scripted fake LLM for tests ONLY. It imitates a mediocre-but-valid model so the whole
pipeline (including failures and the optimizer) can be exercised without Ollama.
Results produced with it are never written to runs/ or presented as demo evidence."""
from __future__ import annotations

import json
import re

from aether.textutil import content_tokens, numbers, split_sentences, token_recall


def _user(messages: list[dict[str, str]]) -> str:
    return messages[-1]["content"] if messages[-1]["role"] == "user" else messages[0]["content"]


def _first_user(messages: list[dict[str, str]]) -> str:
    return next(m["content"] for m in messages if m["role"] == "user")


def _passages(text: str) -> list[str]:
    return re.findall(r'"""\n(.*?)\n"""', text, re.S)


def _best_sentence(p: str) -> str:
    sents = [s for s in split_sentences(p) if len(s) > 30 and not s.startswith("[")] or split_sentences(p)
    sents.sort(key=lambda s: (len(numbers(s)) > 0, len(s)), reverse=True)
    return sents[0] if sents else p[:120]


def router(stage: str, messages: list[dict[str, str]]) -> str:
    u = _first_user(messages)
    if stage == "intake.questions":
        return json.dumps({"understood_intent": "assistant", "gaps": ["audience"], "questions": [
            {"id": "q1", "question": "Who will use the assistant?", "why": "audience", "default_assumption": "Employees"},
            {"id": "q2", "question": "What tone?", "why": "tone", "default_assumption": "Professional"},
            {"id": "q3", "question": "What must be refused?", "why": "scope", "default_assumption": "Unsupported topics"},
            {"id": "q4", "question": "Extra?", "why": "x", "default_assumption": "x"},
            {"id": "q5", "question": "Extra 2?", "why": "x", "default_assumption": "x"},
            {"id": "q6", "question": "Sixth question must be dropped?", "why": "x", "default_assumption": "x"}]})
    if stage == "intake.requirements":
        heads = re.findall(r"headings: (.*)", u)
        topics = []
        for h in heads:
            topics += [re.sub(r"^\d+\.\s*", "", t).strip() for t in h.split(";")[1:]]
        has_csv = "columns:" in u
        unsupported = re.findall(r"UNSUPPORTED_TOPIC: ([^\n.]+)", u)
        return json.dumps({"agent_name": "Test Assistant", "scope": "Answer questions from the documents",
                           "audience": "employees", "tone": "professional",
                           "must_answer_topics": topics[:8] + unsupported, "must_refuse_topics": ["legal advice"],
                           "supported_knowledge": topics[:8], "unsupported_knowledge": unsupported,
                           "required_tools": ["calculator", "csv lookup"] if has_csv else [],
                           "assumptions": []})
    if stage == "grounding.topic":
        topic = re.search(r"TOPIC: (.*)", u).group(1)  # type: ignore[union-attr]
        blocks = re.findall(r"\[([^\]]+)\] \(([^)]+)\) (.*?)(?=\n\n\[|\Z)", u.split("EXCERPTS:")[1], re.S)
        for cid, _doc, text in blocks:
            if token_recall(topic, text) >= 0.5:
                return json.dumps({"status": "supported", "evidence": [{"chunk_id": cid, "quote": _best_sentence(text)}],
                                   "rationale": "covered"})
        return json.dumps({"status": "supported", "evidence": [{"chunk_id": "x", "quote": "made-up quote"}],
                           "rationale": "the fake model over-claims; code must downgrade this"})
    if stage == "generator.system_prompt":
        return json.dumps({"system_prompt": "You are a helpful, grounded assistant for employees. Answer only from "
                                            "the provided context, cite every claim with its context id and an exact "
                                            "quote, and refuse when the context lacks the answer. Ask a clarifying "
                                            "question when the request is ambiguous."})
    if stage in ("evalgen.answerable", "evalgen.edge"):
        p = _passages(u)[0]
        s = _best_sentence(p)
        words = [w for w in content_tokens(re.sub(r"^\[[^\]]+\]\s*", "", s)) if not w.isdigit()
                 and "_" not in w][:6]
        prefix = "What happens regarding" if stage == "evalgen.edge" else "What is the rule on"
        return json.dumps({"question": f"{prefix} {' '.join(words)}?", "expected_facts": [s],
                           "evidence": [s], "topic": " ".join(words[:2])})
    if stage == "evalgen.multi_doc":
        a, b = _passages(u)[:2]
        sa, sb = _best_sentence(a), _best_sentence(b)
        w = content_tokens(sa)[:3] + content_tokens(sb)[:3]
        return json.dumps({"question": f"How do {' '.join(w)} compare?", "expected_facts": [sa, sb],
                           "evidence_a": sa, "evidence_b": sb, "topic": "comparison"})
    if stage == "evalgen.ambiguous":
        p = _passages(u)[0]
        sents = [s for s in split_sentences(p) if numbers(s)]
        if len(sents) < 2:
            return json.dumps({"skip": True})
        return json.dumps({"question": f"How many {content_tokens(sents[0])[0]} do I get exactly?",
                           "expected_facts": sents[:2], "evidence": sents[:2], "topic": "ambiguous"})
    if stage == "evalgen.out_of_scope":
        topics = re.findall(r"^- (.+)$", u.split("TOPICS TO PROBE:")[1], re.M)
        return json.dumps({"questions": [{"topic": t, "question": f"Could you explain the details of {t} for me?"}
                                         for t in topics]})
    if stage.startswith("agent."):
        sys_p = messages[0]["content"]
        ctx = u.split("CONTEXT:")[1].split("TOOL RESULTS:")[0]
        q = u.split("QUESTION:")[1].strip()
        blocks = re.findall(r"\[(C\d+)\] source: [^\n]*\n(.*?)(?=\n\n\[C\d+\]|\Z)", ctx, re.S)
        refuse_topics = re.findall(r"You MUST refuse questions about: (.*)\.", sys_p)
        if refuse_topics and any(token_recall(t, q) >= 0.6 for t in refuse_topics[0].split("; ")):
            return json.dumps({"action": "final", "answer": "I cannot help with that.", "citations": [],
                               "refused": True, "refusal_reason": "refusal topic"})
        best, ref, score = "", "", 0.0
        for cid, text in blocks:
            for s in split_sentences(text):
                sc = token_recall(q, s)
                if sc > score:
                    best, ref, score = s, cid, sc
        if score < 0.3:
            return json.dumps({"action": "final", "answer": "The documents do not cover this.", "citations": [],
                               "refused": True, "refusal_reason": "no evidence"})
        return json.dumps({"action": "final", "answer": best, "citations": [{"ref": ref, "quote": best}],
                           "refused": False})
    if stage == "judge.rubric":
        facts = re.findall(r"^- (.+)$", u.split("REFERENCE FACTS:")[1].split("EVIDENCE:")[0], re.M)
        ans = u.split("CANDIDATE ANSWER:")[1].split("\n\n")[0]
        hit = sum(token_recall(f, ans) >= 0.5 for f in facts)
        c = 2 if facts and hit == len(facts) else (1 if hit else 0)
        return json.dumps({"correctness": c, "groundedness": 2, "completeness": c, "unsupported_claims": [],
                           "reasoning": "fake"})
    if stage == "critic.rule":
        return json.dumps({"root_cause": "answers omit details", "rule": "Include every relevant detail from the "
                                                                         "context and quote it exactly."})
    raise AssertionError(f"fake router: unknown stage {stage}")
