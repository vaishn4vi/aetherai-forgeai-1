"""REST API over the same core package the UI uses.

  uvicorn api.main:app --reload
  POST /runs                    {brief, docs_dir, run_id?}      -> run_id + clarification questions
  POST /runs/{run_id}/complete  {answers: {q1: "..."}}          -> starts stage B in the background
  GET  /runs | /runs/{run_id} | /runs/{run_id}/artifacts/{path}
  POST /agents/chat             {definition_path, question}     -> grounded answer with citations
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from aether.config import REPO_ROOT, get_settings
from aether.llm.provider import LLMClient, LLMError
from aether.pipeline import complete_run, start_run
from aether.runner.agent_runner import AgentRunner, load_definition
from aether.schemas.evaluation import AgentResponse

app = FastAPI(title="AetherAI – ForgeAI agent factory", version="1.0.0")


class StartRun(BaseModel):
    brief: str = Field(min_length=10)
    docs_dir: str
    run_id: str | None = None


class Answers(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict)


class ChatRequest(BaseModel):
    definition_path: str
    question: str = Field(min_length=1)
    history: list[tuple[str, str]] = Field(default_factory=list)


def _run_dir(run_id: str) -> Path:
    d = (Path(get_settings().runs_dir) / run_id).resolve()
    if not d.is_dir() or Path(get_settings().runs_dir).resolve() not in d.parents:
        raise HTTPException(404, "run not found")
    return d


def _safe_repo_path(p: str) -> Path:
    path = (REPO_ROOT / p).resolve() if not Path(p).is_absolute() else Path(p).resolve()
    if REPO_ROOT not in path.parents and path != REPO_ROOT:
        raise HTTPException(400, "path must be inside the repository")
    return path


@app.get("/health")
def health() -> dict:
    s = get_settings()
    return {"status": "ok", "llm_provider": s.llm_provider, "gen_model": s.gen_model, "judge_model": s.judge_model}


@app.post("/runs")
def create_run(body: StartRun) -> dict:
    docs = _safe_repo_path(body.docs_dir)
    try:
        run_dir, qs, inv = start_run(body.brief, docs, body.run_id, LLMClient())
    except (LLMError, RuntimeError) as e:
        raise HTTPException(502, str(e)) from e
    return {"run_id": run_dir.name, "questions": qs.model_dump(), "documents": [d.name for d in inv.documents]}


@app.post("/runs/{run_id}/complete")
def finish_run(run_id: str, body: Answers, bg: BackgroundTasks) -> dict:
    d = _run_dir(run_id)
    bg.add_task(complete_run, d, body.answers, LLMClient())
    return {"run_id": run_id, "status": "started", "poll": f"/runs/{run_id}"}


@app.get("/runs")
def list_runs() -> list[dict]:
    root = Path(get_settings().runs_dir)
    out = []
    for d in sorted(root.glob("*/status.json")):
        out.append({"run_id": d.parent.name, **json.loads(d.read_text())})
    return out


@app.get("/runs/{run_id}")
def get_run(run_id: str) -> dict:
    d = _run_dir(run_id)
    sc = d / "scorecard.json"
    return {"status": json.loads((d / "status.json").read_text()),
            "scorecard": json.loads(sc.read_text()) if sc.exists() else None,
            "artifacts": sorted(str(p.relative_to(d)) for p in d.rglob("*") if p.is_file())}


@app.get("/runs/{run_id}/artifacts/{path:path}")
def get_artifact(run_id: str, path: str) -> FileResponse:
    d = _run_dir(run_id)
    f = (d / path).resolve()
    if d not in f.parents or not f.is_file():
        raise HTTPException(404, "artifact not found")
    return FileResponse(f)


@app.post("/agents/chat", response_model=AgentResponse)
def chat(body: ChatRequest) -> AgentResponse:
    path = _safe_repo_path(body.definition_path)
    if not path.is_file():
        raise HTTPException(404, "definition not found")
    try:
        return AgentRunner(load_definition(path), LLMClient()).answer(body.question, body.history)
    except LLMError as e:
        raise HTTPException(502, str(e)) from e
