# AetherAI — ForgeAI, the agent that builds agents
**Demo Link** : **https://aetherai-frontend-cyhl.onrender.com/**

**AetherAI** is a factory for document-grounded AI agents. You give it a one-paragraph business brief and a folder of documents. **ForgeAI**, the factory pipeline, then:

1. interviews you (at most 5 questions),
2. writes structured requirements,
3. checks whether the documents actually support what was asked (**groundability guard**),
4. generates a declarative agent definition (system prompt, RAG settings, tools, output contract, refusal and citation policy),
5. generates **at least 20 evaluation cases from the documents**,
6. runs the agent, judges it (deterministic checks plus a bias-controlled LLM judge) and classifies every failure,
7. improves the agent with **targeted patches** in a critic–optimizer loop (at most 3 iterations, with rollback on regression), and
8. writes an **honest report** in which every number is computed from stored results.

Any generated agent can then be loaded by the **generic runner** (CLI, REST API or Streamlit playground).

> Design principle: **use the LLM where reasoning is needed and code where checking is possible.**
> An LLM's claim is never accepted on its own. Every quote it gives is verified verbatim against the documents.

---

## Contents
- [Architecture](#architecture)
- [Quick start](#quick-start)
- [Running the two demonstrations](#running-the-two-demonstrations)
- [Using the UI, CLI and API](#using-the-ui-cli-and-api)
- [How each mandatory requirement is met](#how-each-mandatory-requirement-is-met)
- [Key engineering decisions](#key-engineering-decisions)
- [Project structure](#project-structure)
- [Known limitations](#known-limitations)

More detail: [`docs/architecture.md`](docs/architecture.md) · [`docs/evaluation_methodology.md`](docs/evaluation_methodology.md) ·
[`docs/requirements_checklist.md`](docs/requirements_checklist.md) · [`docs/demo_video_script.md`](docs/demo_video_script.md) ·
[`docs/critical_review.md`](docs/critical_review.md)

---

## Architecture

```mermaid
flowchart TD
    A[Brief + document folder] --> B[1 Ingestion<br/>PDF/CSV/MD loaders, metadata-aware chunking,<br/>Chroma vector index + BM25]
    B --> C[2 Intake interviewer · LLM<br/>≤5 questions, defaults recorded]
    C --> D[3 Requirements analyzer · LLM → Pydantic]
    D --> E[4 Groundability guard<br/>retrieval + LLM verdict + verbatim quote check]
    E -- block --> X[Blocked report]
    E --> F[6 Tool selector · deterministic<br/>reasons logged]
    E --> G[5 Agent generator<br/>LLM system prompt + 7 RAG config heuristics]
    F --> G
    G --> H[(agent_definition.v0.json)]
    H --> I[8 Eval generator · LLM per chunk<br/>+ span/fact validators, opt/held-out split]
    I --> J[9 Execution = 15 Generic runner]
    J --> K[10 Judge<br/>deterministic checks + LLM rubric<br/>swap test, blinded, different model]
    K --> L[11 Failure classifier · decision tree]
    L --> M[12 Critic/optimizer<br/>typed patches, leak guard, rollback]
    M -- ≤3 iterations --> J
    M --> N[13 Iteration logger]
    N --> O[14 Report engine · computed only]
    O --> P[(final_report.md / .json, scorecard.json)]
    H -.-> Q[Generic chat runner<br/>CLI · FastAPI · Streamlit]
```

Components pass **typed Pydantic objects** to each other, and every stage writes its artifact to `runs/<run_id>/`. The UI and API are thin layers over the same `aether` package. The evaluation engine runs the agent through **exactly the same runner** users chat with, so what gets evaluated is what gets shipped.

| LLM used for | Deterministic code used for |
|---|---|
| clarification questions, requirements wording, topic-support verdicts, system prompt, test-question writing, agent answers, rubric judging, critic rules | ingestion, chunking, retrieval, quote/fact verification, tool selection, RAG parameters, scoring, failure classification, patch application, accept/rollback, reporting |

---

## Quick start

Requirements: **Python 3.11+** and **[Ollama](https://ollama.com/download)**, or any OpenAI-compatible endpoint. Tested on Linux, macOS and Windows.

```bash
# 1. clone + virtual environment
git clone <your-repo-url> aetherai && cd aetherai
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt      # first run downloads PyTorch for sentence-transformers

# 2. configuration
cp .env.example .env                 # Windows: copy .env.example .env

# 3. local models (generator and judge are deliberately different families)
ollama pull llama3.2:3b            # laptop/CPU profile (default in .env.example)
ollama pull qwen2.5:3b
# with a GPU / 16+ GB RAM: ollama pull llama3.1:8b && ollama pull qwen2.5:7b, then set GEN_MODEL/JUDGE_MODEL

# 4. verify everything is reachable
python -m aether.cli check           # prints READY when Ollama, both models and the embedder work

# 5. offline test suite (no LLM needed: uses a scripted fake model + offline embedder)
python -m pytest
```

The synthetic demo documents are already in `demos/*/docs`. To regenerate them, run `python scripts/make_synthetic_docs.py`.

**No GPU / slow laptop?** Use a hosted OpenAI-compatible endpoint instead. In `.env`, set `LLM_PROVIDER=openai_compat`, `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `GEN_MODEL` and `JUDGE_MODEL`. You can halve judge cost with `JUDGE_SWAP_CHECK=false`. The report will say this was done.

---

## Running the two demonstrations

```bash
python scripts/run_demos.py          # both demos → runs/hr_policy_demo/, runs/procurement_demo/
git add runs/hr_policy_demo runs/procurement_demo && git commit -m "Demo run artifacts"
```

| | Demo 1 — HR policy assistant | Demo 2 — Ship-spare procurement assistant |
|---|---|---|
| Documents | 4 policy PDFs (leave, attendance and remote work, benefits, code of conduct) | supplier catalogue CSV (26 rows, USD and EUR) + 3 quotation PDFs |
| Deliberate gaps | payroll, salary revisions, travel reimbursement | supplier reliability history, onboard vessel inventory |
| Expected tools | none (no CSV, no arithmetic need) | `csv_lookup`, `calculator`, `currency_convert` |
| Retrieval | vector | hybrid (BM25 + vector), because part numbers embed poorly |

Both demos go through the **same** factory code. Nothing in `aether/` knows about either demo. A third, unseen brief (`examples/it_helpdesk`, Markdown files) is run in the test suite to show this.

**Run time.** About 350–450 LLM calls per demo. That takes roughly 20–40 minutes on a GPU and 1–2 hours on a CPU-only laptop with 8B models. All calls are cached in `.cache/llm/`, so re-running after an interruption is fast. Every call is also logged in `runs/<id>/llm_calls.jsonl`.

---

## Using the UI, CLI and API

```bash
streamlit run ui/app.py              # dashboard → http://localhost:8501
uvicorn api.main:app --reload        # REST API  → http://localhost:8000/docs
```

**Streamlit pages:** Dashboard · Create Agent (brief, upload or folder, clarification dialogue, requirements, groundability) · Agent Generation (prompt, RAG config with reasons, tools, contract) · Evaluation Centre (cases, per-case results, scores, failure categories) · Optimization Centre (timeline, before/after, patches, per-case resolution) · Agent Playground (chat with any definition, citations, refusals, tool calls) · Reports (Markdown/JSON/zip download).

```bash
# full factory on your own brief/documents (asks the clarification questions interactively)
python -m aether.cli run --brief my_brief.md --docs path/to/docs
# chat with ANY generated agent definition
python -m aether.cli chat --agent runs/procurement_demo/agent_definition.final.json
python -m aether.cli ask  --agent runs/hr_policy_demo/agent_definition.final.json "How many sick days do I get?"
```

---

## How each mandatory requirement is met

| # | Requirement | Where | Evidence in a run |
|---|---|---|---|
| 1 | Intake interviewer | `aether/intake/interviewer.py`, `prompts/intake_questions.md` | `02_*`, `03_requirements.json` |
| 2 | Groundability guard | `aether/grounding/validator.py` | `04_grounding_report.json` |
| 3 | Agent generator | `aether/generator/agent_generator.py` | `06_agent_definition.v0.json` |
| 4 | ≥20 eval cases from the documents | `aether/evaluation/generator.py`, `prompts/eval_*.md` | `07_eval_set.json` |
| 5 | Judge with bias defences | `aether/evaluation/judge.py` | `iterations/eval_results_iter*.json`, report §11 |
| 6 | Critic–optimizer (≤3) | `aether/optimizer/` | `iterations/iteration_*.json` |
| 7 | Honest reporting | `aether/reporting/report.py` | `final_report.md`, `scorecard.json` |
| 8 | Generic runner | `aether/runner/agent_runner.py`, CLI / API / Playground | any `agent_definition*.json` |
| 9 | Two demos | `demos/`, `scripts/run_demos.py` | `runs/hr_policy_demo/`, `runs/procurement_demo/` |
| + | Tool registry (4) and selection | `aether/tools/` | `05_tool_selection.json` |

The full checklist with acceptance criteria is in [`docs/requirements_checklist.md`](docs/requirements_checklist.md).

---

## Key engineering decisions

- **Verified evidence everywhere.** Grounding verdicts, test-case evidence and agent citations are all checked verbatim against the source chunk in code. An unverifiable "supported" verdict is downgraded, an unverifiable test case is discarded, and an unverifiable citation is dropped. With `enforce_verified_quotes`, an uncited answer is withheld.
- **Held-out split.** About 30% of the cases are never shown to the optimizer. It accepts a patch only if the *optimisation* split improves. The report gives both numbers, so overfitting is visible.
- **Anti-leak guard on critic rules.** A rule the LLM critic proposes is rejected if it contains a digit or copies 3+ consecutive content words from any test question or expected fact. This stops the optimizer from "teaching the test".
- **Typed, reversible patches** (`set` / `append_rule` / `add_refusal_topic`), with old values recorded. The agent is changed in place, never regenerated, and a candidate that doesn't improve is rolled back.
- **The judge can only veto.** Deterministic checks decide pass or fail. The LLM judge can fail a case those checks passed, but it can never pass a case they failed.
- **Bias defences are measured, not just claimed.** The report gives the position-swap disagreement rate and the length-versus-score correlations.
- **No fake integrations.** `currency_convert` calls the public Frankfurter (ECB) API. If the network is down, it returns an error and the agent must say so. It never falls back to a made-up rate.
- **LangChain is not used.** The pipeline is small and explicit, and owning the agent loop keeps every decision explainable and testable. A framework would add abstraction without adding capability here.
- **Deterministic fallbacks** exist for intake, requirements, grounding, system prompt and critic. Every use is recorded and shown in the report's limitations.

---

## Hosting (Streamlit Community Cloud)

1. Commit the demo runs, push to GitHub, then create a new app with main file `ui/app.py`.
2. Ollama can't run there, so add these **Secrets** (top-level keys become environment variables):
   `LLM_PROVIDER="openai_compat"`, `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `GEN_MODEL`, `JUDGE_MODEL`.
3. The dashboard, evaluation, optimisation and report pages work from the committed artifacts alone. The Playground and Create Agent pages need the hosted LLM.

---

## Project structure

```
aether/                 core package (no UI code)
  config.py             env-driven settings (pydantic-settings)
  llm/                  providers (Ollama, OpenAI-compatible, replay, fake), cache + call log, prompt loader
  schemas/              Pydantic models for every artifact
  ingestion/            loaders, chunker, Chroma + BM25 index
  intake/  grounding/  generator/  tools/  runner/  evaluation/  optimizer/  reporting/
  pipeline.py  cli.py
prompts/                every LLM prompt, versioned (prompt SHA stored with each generated test case)
api/main.py             FastAPI
ui/app.py, ui/pages/    Streamlit (7 pages)
demos/                  briefs, scripted clarification answers, synthetic documents, data notes
examples/it_helpdesk/   unseen brief + docs used to prove generality
scripts/                make_synthetic_docs.py, run_demos.py
runs/                   committed demo artifacts
tests/                  unit + end-to-end tests (offline)
docs/                   architecture, evaluation methodology, checklist, video script, critical review
```

---

## Known limitations

- Fact matching is lexical (numbers must match exactly, plus ≥50% content-word overlap). It can mark a correct paraphrase as wrong (a false negative), but it never rewards a wrong number.
- Test questions are written by the generator model, so they may be easier than real user questions. Expected answers are verified, but question difficulty is not calibrated.
- The held-out split is small (about 7 cases), so its pass rate has wide uncertainty. The report says so.
- Tool selection uses keyword signals plus the LLM's explicit tool list. Keyword signals don't understand negation.
- Scanned PDFs (images without a text layer) aren't supported. They're reported as ingestion warnings.
- With 8B local models, absolute scores are modest. The value of the system is that the scores are **trustworthy** and the improvements are **attributable**.
