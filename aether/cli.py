"""Command-line interface.

  python -m aether.cli run   --brief demos/hr_policy/brief.md --docs demos/hr_policy/docs \
                             --answers demos/hr_policy/answers.json --run-id hr_policy_demo
  python -m aether.cli run   --brief my_brief.md --docs my_docs/            # interactive questions
  python -m aether.cli chat  --agent runs/hr_policy_demo/agent_definition.final.json
  python -m aether.cli ask   --agent <definition.json> "question"
  python -m aether.cli check                                                  # environment check
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import httpx

from aether.config import get_settings
from aether.llm.provider import LLMClient
from aether.pipeline import complete_run, start_run
from aether.runner.agent_runner import AgentRunner, load_definition


def _print_response(r) -> None:  # type: ignore[no-untyped-def]
    tag = "REFUSED" if r.refused else ("CLARIFY" if r.needs_clarification else "ANSWER")
    print(f"\n[{tag}] {r.answer}")
    if r.clarification_question:
        print(f"  ? {r.clarification_question}")
    for c in r.citations:
        loc = f"p.{c.page}" if c.page else (f"row {c.row}" if c.row else "")
        print(f"  ↳ {c.doc} {loc}: \"{c.quote[:110]}\"")
    for t in r.tool_calls:
        print(f"  ⚙ {t.tool}({json.dumps(t.args)}) -> {t.error or json.dumps(t.result)[:150]}")
    if r.refusal_reason:
        print(f"  reason: {r.refusal_reason}")


def cmd_run(a: argparse.Namespace) -> int:
    brief = Path(a.brief).read_text(encoding="utf-8")
    llm = LLMClient()
    run_dir, qs, inv = start_run(brief, Path(a.docs), a.run_id, llm)
    print(f"Run directory: {run_dir}\nDocuments: {', '.join(d.name for d in inv.documents)}")
    answers: dict[str, str] = {}
    if a.answers:
        answers = json.loads(Path(a.answers).read_text(encoding="utf-8"))
        print(f"Using scripted answers from {a.answers}")
    print("\nClarification questions:")
    for q in qs.questions:
        print(f"  {q.id}. {q.question}\n      (default: {q.default_assumption})")
        if not a.answers and sys.stdin.isatty():
            ans = input("      your answer (Enter = default): ").strip()
            if ans:
                answers[q.id] = ans
    out = complete_run(run_dir, answers, llm, progress=lambda m: print("  ·", m))
    if out["status"] == "blocked":
        print("\nBLOCKED by groundability guard. See", run_dir / "final_report.md")
        return 2
    sc = out["report"]["final_scorecard"]
    print(f"\nDone. Final pass rate {sc['pass_rate']:.1%} (held-out {sc['holdout_pass_rate']:.1%}).")
    print("Report:", run_dir / "final_report.md")
    return 0


def cmd_chat(a: argparse.Namespace) -> int:
    runner = AgentRunner(load_definition(a.agent), LLMClient())
    print(f"Chatting with {runner.defn.name} (v{runner.defn.version}). Ctrl-D to exit.")
    history: list[tuple[str, str]] = []
    while True:
        try:
            q = input("\nyou> ").strip()
        except EOFError:
            return 0
        if q:
            r = runner.answer(q, history)
            _print_response(r)
            history.append((q, r.answer))


def cmd_ask(a: argparse.Namespace) -> int:
    runner = AgentRunner(load_definition(a.agent), LLMClient())
    r = runner.answer(a.question)
    print(r.model_dump_json(indent=2) if a.json else "")
    if not a.json:
        _print_response(r)
    return 0


def cmd_check(_: argparse.Namespace) -> int:
    s = get_settings()
    ok = True
    print(f"LLM provider: {s.llm_provider}  generator={s.gen_model}  judge={s.judge_model}")
    if s.llm_provider == "ollama":
        try:
            tags = httpx.get(f"{s.ollama_base_url}/api/tags", timeout=5).json()
            names = {m["name"] for m in tags.get("models", [])}
            for m in {s.gen_model, s.judge_model}:
                present = m in names or f"{m}:latest" in names
                ok &= present
                print(f"  model {m}: {'OK' if present else 'MISSING -> run: ollama pull ' + m}")
        except httpx.HTTPError as e:
            ok = False
            print(f"  Ollama not reachable at {s.ollama_base_url}: {e}  -> start it with `ollama serve`")
    print(f"Embeddings: {s.embedding_backend} ({s.embedding_model})")
    if s.embedding_backend == "sentence_transformers":
        try:
            from aether.ingestion.index import get_embedder
            get_embedder(s.embedding_backend, s.embedding_model).embed(["test"])
            print("  embedding model OK")
        except Exception as e:
            ok = False
            print(f"  embedding model failed: {e}")
    if s.judge_model == s.gen_model:
        print("  WARNING: judge model equals generator model (self-preference bias not mitigated)")
    print("READY" if ok else "NOT READY")
    return 0 if ok else 1


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(prog="aether", description="AetherAI – ForgeAI agent factory")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the full factory")
    r.add_argument("--brief", required=True)
    r.add_argument("--docs", required=True)
    r.add_argument("--answers", help="JSON: {question_id: answer} and/or {'__notes__': 'free text'}")
    r.add_argument("--run-id")
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("chat", help="chat with any generated agent")
    c.add_argument("--agent", required=True)
    c.set_defaults(fn=cmd_chat)
    k = sub.add_parser("ask", help="ask one question")
    k.add_argument("--agent", required=True)
    k.add_argument("question")
    k.add_argument("--json", action="store_true")
    k.set_defaults(fn=cmd_ask)
    sub.add_parser("check", help="check environment").set_defaults(fn=cmd_check)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
