"""Runs an agent definition against an eval set: runner -> judge -> classifier -> scorecard."""
from __future__ import annotations

import logging
from typing import Callable

from aether.evaluation.classifier import classify_all
from aether.evaluation.judge import Judge, build_scorecard
from aether.llm.provider import LLMClient
from aether.runner.agent_runner import AgentRunner
from aether.schemas.agent import AgentDefinition
from aether.schemas.evaluation import AgentResponse, EvalRun, EvalSet

log = logging.getLogger(__name__)
Progress = Callable[[str], None]


def evaluate(defn: AgentDefinition, evalset: EvalSet, llm: LLMClient, iteration: int,
             progress: Progress | None = None) -> EvalRun:
    runner = AgentRunner(defn, llm)
    judge = Judge(llm)
    results = []
    for i, case in enumerate(evalset.cases, 1):
        if progress:
            progress(f"iteration {iteration}: case {i}/{len(evalset.cases)} ({case.case_id})")
        try:
            resp = runner.answer(case.question)
        except Exception as e:  # one broken case must not kill the run; it is recorded as a failure
            log.exception("runner crashed on %s", case.case_id)
            resp = AgentResponse(answer="", error=f"runner exception: {e}")
        results.append(judge.judge(case, resp, runner.index))
    classify_all(results)
    sc = build_scorecard(results, iteration, defn.version)
    return EvalRun(iteration=iteration, agent_version=defn.version, results=results, scorecard=sc)
