# Architecture

## Data flow and contracts

| # | Component | Module | Type | Input → Output (artifact) |
|---|---|---|---|---|
| 1 | Document ingestion | `ingestion/loaders.py`, `chunker.py`, `index.py` | deterministic | folder → `Chunk[]`, `DocumentInventory` (`01_*`), Chroma + BM25 index |
| 2 | Intake interviewer | `intake/interviewer.py` | LLM + caps | brief, inventory → `IntakeQuestions` ≤5 (`02_*`) |
| 3 | Requirements analyzer | `intake/interviewer.py` | LLM → Pydantic | brief, inventory, answers → `Requirements` (`03_*`) |
| 4 | Groundability validator | `grounding/validator.py` | retrieval + LLM + verification | requirements, index → `GroundingReport` (`04_*`) |
| 5 | Agent definition generator | `generator/agent_generator.py` | LLM (prompt) + code | → `AgentDefinition` v0 (`06_*`) |
| 6 | Tool registry / selector | `tools/registry.py`, `tools/selector.py` | deterministic | requirements, inventory → `ToolDecision[]` (`05_*`) |
| 7 | RAG configuration generator | `generator/agent_generator.py::rag_config` | deterministic heuristics | inventory → `RetrievalConfig` + rationale |
| 8 | Evaluation dataset generator | `evaluation/generator.py` | LLM + validators | chunks, grounding → `EvalSet` (`07_*`) |
| 9 | Agent execution engine | `evaluation/engine.py` | deterministic orchestration | definition, eval set → `EvalRun` |
| 10 | Evaluation judge | `evaluation/judge.py` | deterministic + LLM | case, response → `CaseResult`, `Scorecard` |
| 11 | Failure classifier | `evaluation/classifier.py` | decision tree | `CaseResult` → category + reason |
| 12 | Critic and optimizer | `optimizer/critic.py`, `patches.py`, `loop.py` | rules + LLM critic | failures → `Patch[]` → new definition / rollback |
| 13 | Iteration logger | `optimizer/loop.py` | deterministic | → `iterations/*.json` |
| 14 | Final reporting engine | `reporting/report.py` | deterministic | all artifacts → `final_report.md/.json` |
| 15 | Generic agent chat runner | `runner/agent_runner.py` | LLM + verification | any definition + question → `AgentResponse` |

## Runner execution path (identical for evaluation and chat)

```
load definition ─► index for (docs, chunk_size, overlap, embedder)  [built or cached]
question ─► search(top_k, mode) ─► best similarity < threshold and no tools? ─► refuse (gate=no_evidence)
        ─► prompt = system prompt + optimizer rules + refusal list + operating protocol + context [C1..Ck]
        ─► LLM JSON step ─► {"action":"tool"} → run_tool (only attached tools) → loop (≤3)
                          ─► {"action":"final"} → validate contract → verify each citation quote verbatim
        ─► enforce_verified_quotes and no verified citation? ─► withhold answer (gate=unverified_answer_withheld)
```

The tool protocol is plain JSON, so it works with any instruction-following model (no native function-calling needed).

## Technology choices

| Choice | Why | Trade-off |
|---|---|---|
| Ollama (default) + OpenAI-compatible provider | free and local; same code runs on Groq/vLLM for hosting | 8B models are slow on CPU and weaker at strict JSON (mitigated by validate-and-retry) |
| Different judge model family | self-preference mitigation | two models to pull |
| ChromaDB + own BM25 | persistent vector store; BM25 for identifiers (part numbers) | two indexes to keep in sync (built together from one chunk list) |
| sentence-transformers MiniLM | small, CPU-friendly, standard | weaker than large embedders; offline hashing embedder for tests |
| Pydantic everywhere | every artifact has a schema; LLM output validated | stricter schemas mean more retries |
| No LangChain | explicit, testable loop; nothing hidden | some boilerplate written by hand |
| Streamlit + FastAPI on one core | fast UI; API for integration | Streamlit runs the factory synchronously (fine for single-user demo) |

## Reproducibility

- `TEMPERATURE=0`, fixed sampling seed, content-hashed LLM cache (`.cache/llm/`).
- `llm_calls.jsonl` stores every prompt and response. `LLM_PROVIDER=replay` re-runs a pipeline from the cache with no model; a cache miss is an error, never a guess.
- `run_manifest.json` snapshots all settings (secrets excluded).
