# Requirement checklist → implementation evidence

Tick each box after running `python scripts/run_demos.py` and checking the artifact. Paths are relative to `runs/<demo>_demo/`.

| # | Requirement | Implementation | How to verify | ☐ |
|---|---|---|---|---|
| 1 | **Intake interviewer:** brief + folder, find gaps, ≤5 questions, structured requirements (scope, audience, tone, must-answer, must-refuse, supported, unsupported, tools) | `aether/intake/interviewer.py`; cap enforced in schema (`IntakeQuestions.at_most_five`) and code | `02_clarification_questions.json` (≤5), `02b_clarification_answers.json` (user vs default labelled), `03_requirements.json` | ☐ |
| 2 | **Groundability guard:** supported / partial / unsupported + recommendations + proceed decision; never invent | `aether/grounding/validator.py`; verbatim quote verification; downgrade rule; block rule | `04_grounding_report.json`: HR flags payroll/reimbursement, procurement flags reliability/onboard inventory; both become refusal topics in `06_agent_definition.v0.json` | ☐ |
| 3 | **Agent generator:** system prompt, chunk size, overlap, top-k, threshold, tools, output contract, refusal policy, citation requirements, as JSON | `aether/generator/agent_generator.py`, `schemas/agent.py` | `06_agent_definition.v0.json` (includes `retrieval_rationale`) | ☐ |
| 4 | **Eval generator:** ≥20 cases from documents; answerable, OOS, ambiguous, multi-doc, edge; facts, source, evidence; OOS expects refusal; prompts committed | `aether/evaluation/generator.py`, `prompts/eval_*.md` (SHA stored per case) | `07_eval_set.json`: `generation_stats.meets_minimum = true`, categories present, rejections listed | ☐ |
| 5 | **Judge:** grounding, correctness, citation, refusal, retrieval; deterministic + LLM; position / self-preference / verbosity defences | `aether/evaluation/judge.py`; `docs/evaluation_methodology.md` | `iterations/eval_results_iter0.json` → `checks`; report §11 judge audit | ☐ |
| 6 | **Critic–optimizer:** ≤3 iterations; classify retrieval miss / prompt defect / hallucination / wrong refusal; targeted fixes; full per-iteration log; stop rule; no inflation | `aether/evaluation/classifier.py`, `aether/optimizer/*` | `iterations/iteration_N.json` (previous score, failed cases, categories, root causes, changes + reasons, new score, remaining failures), `iteration_log.json → stop_reason` | ☐ |
| 7 | **Honest reporting:** definition, initial score, iteration scorecards, final score, remaining failures, limitations, grounding report, tools + reasons, evidence of improvement; no fabricated 100% | `aether/reporting/report.py` (computed only) | `final_report.md` §2–§13, `scorecard.json` | ☐ |
| 8 | **Generic runner:** loads any definition, its index, retrieval settings, only selected tools, grounded + cited, refuses unsupported | `aether/runner/agent_runner.py`; CLI `chat`/`ask`, `POST /agents/chat`, Playground page | `python -m aether.cli chat --agent runs/procurement_demo/agent_definition.final.json`; `tests/test_integration.py` runs it on 3 different generated agents | ☐ |
| 9 | **Two demos:** different briefs + document sets, full pipeline, all artifacts committed | `demos/hr_policy`, `demos/procurement`, `scripts/run_demos.py` | `runs/hr_policy_demo/`, `runs/procurement_demo/` | ☐ |
| + | Tool registry 3–4 tools, selection by requirements, decision logged | `aether/tools/registry.py` (calculator, csv_lookup, datetime, currency_convert), `selector.py` | `05_tool_selection.json`; HR gets no CSV/currency tool, procurement gets csv_lookup + calculator | ☐ |
| + | Unseen briefs/documents | no demo-specific code in `aether/` | `examples/it_helpdesk` in tests; try your own brief in the UI | ☐ |
| + | Engineering: Pydantic, typing, logging, env config, no secrets, requirements.txt, .env.example, tests | throughout | `python -m pytest` passes offline | ☐ |

## Stretch goals implemented

- Human-in-the-loop checkpoint: clarification answers. Groundability **block** stops generation.
- Replayable runs: `LLM_PROVIDER=replay`.
- Held-out regression check on every iteration, with rollback.
- Anti-overfitting leak guard on optimizer rules.
