# Run artifacts

Each factory run writes everything it decided into `runs/<run_id>/`:

| File | Content |
|---|---|
| `brief.md` | original brief |
| `01_document_inventory.json` | documents, pages/rows, headings, chunk counts, load warnings |
| `02_clarification_questions.json` / `02b_clarification_answers.json` | ≤5 questions; answers (user or default assumption, labelled) |
| `03_requirements.json` | structured requirements |
| `04_grounding_report.json` | supported / partial / unsupported topics with verified evidence, decision |
| `05_tool_selection.json` | every tool decision with its reason |
| `06_agent_definition.v0.json` | agent as first generated |
| `07_eval_set.json` | auto-generated evaluation set + validator statistics |
| `iterations/` | `eval_results_iterN.json`, `iteration_N.json`, candidate definitions, `iteration_log.json` |
| `agent_definition.final.json` | agent after optimisation |
| `08_eval_results.final.json`, `scorecard.json` | final results and all scorecards |
| `final_report.md` / `final_report.json` | honest report |
| `llm_calls.jsonl` | every LLM call (prompt, response, model, latency) – full audit trail |
| `run_manifest.json`, `status.json` | settings snapshot, timings |

`hr_policy_demo/` and `procurement_demo/` are produced by `python scripts/run_demos.py` with a real
local model and are committed unchanged. They are never edited by hand.
