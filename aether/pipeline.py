"""ForgeAI factory orchestration.

Stage A (`start_run`):  ingest -> inventory -> clarification questions           (needs a human)
Stage B (`complete_run`): requirements -> groundability guard -> tool selection -> agent v0 ->
                          eval set -> critic/optimizer loop (≤3) -> final report

Every stage writes its artifact into runs/<run_id>/ so any run can be inspected, diffed and committed.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import platform
import re
import time
from pathlib import Path
from typing import Callable

from aether.config import REPO_ROOT, get_settings
from aether.evaluation.generator import generate_eval_set
from aether.generator.agent_generator import generate_agent
from aether.grounding.validator import validate_groundability
from aether.ingestion.index import get_index
from aether.intake.interviewer import analyze_requirements, generate_questions, resolve_answers
from aether.llm.provider import LLMClient
from aether.optimizer.loop import optimize
from aether.reporting.report import build_report
from aether.schemas.documents import DocumentInventory
from aether.schemas.requirements import IntakeQuestions
from aether.tools.selector import select_tools

log = logging.getLogger(__name__)
Progress = Callable[[str], None]
INVENTORY_CHUNK = (800, 120)


def _write(path: Path, obj: object) -> None:
    text = obj.model_dump_json(indent=2) if hasattr(obj, "model_dump_json") else json.dumps(obj, indent=2, ensure_ascii=False)  # type: ignore[union-attr]
    path.write_text(text, encoding="utf-8")


def _rel(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(p.resolve())


def _status(run_dir: Path, stage: str, **extra: object) -> None:
    f = run_dir / "status.json"
    st = json.loads(f.read_text()) if f.exists() else {"history": []}
    st["stage"] = stage
    st["updated"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    st["history"].append({"stage": stage, "at": st["updated"], **extra})
    st.update(extra)
    _write(f, st)


def new_run_id(label: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:30] or "run"
    return f"{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}_{slug}"


def start_run(brief: str, docs_dir: Path, run_id: str | None = None, llm: LLMClient | None = None,
              runs_dir: Path | None = None) -> tuple[Path, IntakeQuestions, DocumentInventory]:
    s = get_settings()
    run_dir = Path(runs_dir or s.runs_dir) / (run_id or new_run_id(brief[:30]))
    run_dir.mkdir(parents=True, exist_ok=True)
    llm = llm or LLMClient()
    llm.attach_run(run_dir)
    (run_dir / "brief.md").write_text(brief.strip() + "\n", encoding="utf-8")
    index = get_index(docs_dir, *INVENTORY_CHUNK)
    inv = index.inventory
    _write(run_dir / "01_document_inventory.json", inv)
    qs = generate_questions(llm, brief, inv, s.max_questions)
    _write(run_dir / "02_clarification_questions.json", qs)
    manifest = {"run_id": run_dir.name, "docs_dir": _rel(docs_dir), "started": time.time(),
                "settings": {k: str(v) for k, v in s.model_dump().items() if "key" not in k},
                "python": platform.python_version()}
    _write(run_dir / "run_manifest.json", manifest)
    _status(run_dir, "awaiting_answers", n_questions=len(qs.questions))
    return run_dir, qs, inv


def complete_run(run_dir: Path, answers: dict[str, str], llm: LLMClient | None = None,
                 progress: Progress | None = None, stop_on_block: bool = True) -> dict:
    s = get_settings()
    llm = llm or LLMClient()
    llm.attach_run(run_dir)
    say = progress or (lambda m: log.info(m))
    manifest = json.loads((run_dir / "run_manifest.json").read_text())
    docs_dir = Path(manifest["docs_dir"])
    docs_dir = docs_dir if docs_dir.is_absolute() else REPO_ROOT / docs_dir
    brief = (run_dir / "brief.md").read_text(encoding="utf-8")
    qs = IntakeQuestions.model_validate_json((run_dir / "02_clarification_questions.json").read_text())
    inv = DocumentInventory.model_validate_json((run_dir / "01_document_inventory.json").read_text())
    index = get_index(docs_dir, *INVENTORY_CHUNK)
    t0 = time.time()

    say("Analysing requirements")
    clar = resolve_answers(qs, answers)
    _write(run_dir / "02b_clarification_answers.json", [c.model_dump() for c in clar])
    req = analyze_requirements(llm, brief, inv, clar)
    _write(run_dir / "03_requirements.json", req)

    say("Running groundability guard")
    grounding = validate_groundability(llm, index, req, say)
    _write(run_dir / "04_grounding_report.json", grounding)
    _status(run_dir, "grounded", decision=grounding.decision)
    if grounding.decision == "block" and stop_on_block:
        _status(run_dir, "blocked")
        (run_dir / "final_report.md").write_text(
            "# ForgeAI Report — generation BLOCKED\n\nThe groundability guard found that the documents do not "
            "support the requested assistant.\n\n" + "\n".join(f"- {r}" for r in grounding.recommendations) + "\n",
            encoding="utf-8")
        return {"status": "blocked", "grounding": grounding.model_dump()}

    say("Selecting tools")
    decisions = select_tools(req, inv, brief)
    _write(run_dir / "05_tool_selection.json", [d.model_dump() for d in decisions])

    say("Generating agent definition")
    v0 = generate_agent(llm, req, grounding, inv, decisions, docs_dir)
    _write(run_dir / "06_agent_definition.v0.json", v0)

    say("Generating evaluation set from the documents")
    eval_index = get_index(docs_dir, v0.retrieval.chunk_size, v0.retrieval.chunk_overlap,
                           v0.retrieval.embedding_backend, v0.retrieval.embedding_model)
    evalset = generate_eval_set(llm, eval_index, req, grounding, say)
    _write(run_dir / "07_eval_set.json", evalset)
    _status(run_dir, "evaluating", n_cases=len(evalset.cases))

    final_defn, runs, logs, final, stop_reason = optimize(v0, evalset, llm, run_dir, say)
    _write(run_dir / "agent_definition.final.json", final_defn)
    _write(run_dir / "08_eval_results.final.json", final)
    _write(run_dir / "scorecard.json", {"initial": runs[0].scorecard.model_dump(),
                                        "iterations": [r.scorecard.model_dump() for r in runs[1:]],
                                        "final": final.scorecard.model_dump(), "stop_reason": stop_reason})
    say("Writing final report")
    data = build_report(run_dir, brief, req, grounding, v0, final_defn, evalset, runs, logs, final, llm, stop_reason)
    manifest.update({"finished": time.time(), "duration_s": round(time.time() - t0, 1), "llm_stats": llm.stats})
    _write(run_dir / "run_manifest.json", manifest)
    _status(run_dir, "complete", final_pass_rate=final.scorecard.pass_rate,
            holdout_pass_rate=final.scorecard.holdout_pass_rate, iterations=len(logs))
    return {"status": "complete", "report": data}


def run_factory(brief: str, docs_dir: Path, answers: dict[str, str], run_id: str | None = None,
                llm: LLMClient | None = None, progress: Progress | None = None, runs_dir: Path | None = None) -> tuple[Path, dict]:
    llm = llm or LLMClient()
    run_dir, _, _ = start_run(brief, docs_dir, run_id, llm, runs_dir)
    return run_dir, complete_run(run_dir, answers, llm, progress)
