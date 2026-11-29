"""Critic–optimizer loop (max 3 iterations).

Iteration 0 is the baseline evaluation. Each iteration: classify opt-set failures -> propose ≤3
targeted patches -> re-evaluate ALL cases -> keep the patches only if the OPTIMISATION-set result
improved (pass rate up, or equal pass rate with a higher mean score); otherwise roll back and never
retry those patches. The held-out split is reported but never used for decisions.
Stops when acceptance criteria are met, no new patch can be proposed, or the budget is exhausted.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from aether.config import get_settings
from aether.evaluation.engine import evaluate
from aether.llm.provider import LLMClient
from aether.optimizer.critic import Critic
from aether.optimizer.patches import apply_patches, patch_key
from aether.schemas.agent import AgentDefinition
from aether.schemas.evaluation import EvalRun, EvalSet
from aether.schemas.optimization import IterationLog


def _opt_mean(run: EvalRun) -> float:
    rs = [r.score for r in run.results if r.split == "opt"]
    return sum(rs) / len(rs) if rs else 0.0


def acceptance_met(run: EvalRun) -> bool:
    s = get_settings()
    halluc = any(r.failure_category == "hallucination" for r in run.results if r.split == "opt")
    return run.scorecard.opt_pass_rate >= s.acceptance_pass_rate and not halluc


def optimize(defn: AgentDefinition, evalset: EvalSet, llm: LLMClient, run_dir: Path,
             progress: Callable[[str], None] | None = None) -> tuple[AgentDefinition, list[EvalRun], list[IterationLog], EvalRun, str]:
    s = get_settings()
    it_dir = run_dir / "iterations"
    it_dir.mkdir(exist_ok=True)
    current = evaluate(defn, evalset, llm, 0, progress)
    (it_dir / "eval_results_iter0.json").write_text(current.model_dump_json(indent=2), encoding="utf-8")
    runs, logs = [current], []
    critic = Critic(llm, evalset.cases)
    tried: set[str] = set()
    stop_reason = f"iteration budget exhausted ({s.max_iterations} iterations)"
    for it in range(1, s.max_iterations + 1):
        if acceptance_met(current):
            stop_reason = (f"acceptance criteria met before iteration {it} (opt pass rate "
                           f"{current.scorecard.opt_pass_rate:.1%} ≥ {s.acceptance_pass_rate:.0%}, no hallucinations)")
            break
        failed = [r for r in current.results if not r.passed and r.split == "opt"]
        if not failed:
            stop_reason = "no failing case left in the optimisation split"
            break
        patches, causes = critic.propose(defn, failed, tried)
        if not patches:
            logs.append(IterationLog(
                iteration=it, previous_score=current.scorecard.mean_score,
                previous_opt_pass_rate=current.scorecard.opt_pass_rate, failed_cases=[r.case_id for r in failed],
                failure_categories=current.scorecard.failure_counts, root_causes=causes, changes=[],
                new_score=current.scorecard.mean_score, new_opt_pass_rate=current.scorecard.opt_pass_rate,
                new_holdout_pass_rate=current.scorecard.holdout_pass_rate,
                remaining_failures=[r.case_id for r in current.results if not r.passed], accepted=False,
                decision="stopped: no untried targeted fix available"))
            stop_reason = "no untried targeted fix available"
            break
        candidate = apply_patches(defn, patches)
        if progress:
            progress(f"iteration {it}: applying {len(patches)} patch(es) and re-evaluating")
        new = evaluate(candidate, evalset, llm, it, progress)
        (it_dir / f"eval_results_iter{it}.json").write_text(new.model_dump_json(indent=2), encoding="utf-8")
        (it_dir / f"agent_definition_candidate_v{candidate.version}.json").write_text(
            candidate.model_dump_json(indent=2), encoding="utf-8")
        old_sc, new_sc = current.scorecard, new.scorecard
        improved = (new_sc.opt_pass_rate > old_sc.opt_pass_rate or
                    (new_sc.opt_pass_rate == old_sc.opt_pass_rate and _opt_mean(new) > _opt_mean(current) + 1e-9))
        for p in patches:
            tried.add(patch_key(p))
        log = IterationLog(
            iteration=it, previous_score=old_sc.mean_score, previous_opt_pass_rate=old_sc.opt_pass_rate,
            failed_cases=[r.case_id for r in failed], failure_categories=old_sc.failure_counts,
            root_causes=causes, changes=patches, rejected_changes=list(critic.rejected_rules),
            new_score=new_sc.mean_score, new_opt_pass_rate=new_sc.opt_pass_rate,
            new_holdout_pass_rate=new_sc.holdout_pass_rate,
            remaining_failures=[r.case_id for r in (new if improved else current).results if not r.passed],
            accepted=improved,
            decision=("accepted: optimisation-set result improved" if improved else
                      "rolled back: no improvement on the optimisation set"))
        critic.rejected_rules.clear()
        logs.append(log)
        (it_dir / f"iteration_{it}.json").write_text(log.model_dump_json(indent=2), encoding="utf-8")
        runs.append(new)
        if improved:
            defn, current = candidate, new
    if len(logs) == s.max_iterations and acceptance_met(current):
        stop_reason = "acceptance criteria met after the final iteration"
    (it_dir / "iteration_log.json").write_text(json.dumps({"stop_reason": stop_reason, "iterations": [
        l.model_dump() for l in logs]}, indent=2, ensure_ascii=False), encoding="utf-8")
    return defn, runs, logs, current, stop_reason
