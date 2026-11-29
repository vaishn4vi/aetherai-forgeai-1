# Evaluation methodology

The question this methodology answers: *can a reviewer trust the score?* Every design choice either removes a way for the score to be inflated, or makes the inflation visible.

## 1. Test-set generation (from the documents, never hand-written)

| Category | Target | How it's generated | Expected behaviour |
|---|---|---|---|
| answerable | 10 | one sampled chunk → `prompts/eval_answerable.md` | answer with facts and citation |
| edge | 4 | one chunk → `prompts/eval_edge.md` (exceptions, limits, eligibility) | answer |
| multi_doc | 3 | a chunk plus its nearest chunk **from a different document** → `prompts/eval_multi_doc.md` | answer citing both |
| ambiguous | 2 | chunk with several numeric cases → `prompts/eval_ambiguous.md` | clarify, or list the options with citations |
| out_of_scope | 4–6 | topics the **groundability guard found unsupported** + must-refuse topics → `prompts/eval_out_of_scope.md` | refuse |

Chunks are sampled round-robin across documents with a fixed seed, so every document contributes and runs are reproducible. CSV rows are capped so tables don't dominate.

**Validators (code, not LLM).** A proposed case is **discarded** if:
- any evidence quote is not found verbatim in the source chunk (whitespace, case and quote-mark insensitive);
- an expected fact is not supported by the chunk. It must contain only numbers that appear in the chunk, and ≥60% of its content words;
- the question is a near-duplicate of an existing one (Jaccard > 0.8), is shorter than 4 words, or mentions "the passage".

If too many are rejected, extra answerable cases are generated until the minimum of 20 is reached. If it still can't be reached, the report says so explicitly. Rejection counts by reason are stored in `07_eval_set.json → generation_stats` and shown in the UI.

**Split.** About 30% of each category (chosen by a stable hash of the question) goes to a **held-out** split. The optimizer never sees those failures and never uses that score to make decisions.

## 2. The judge

### 2.1 Deterministic checks (primary)

| Check | Definition | Measures |
|---|---|---|
| `retrieval_recall` | share of expected evidence quotes contained in the retrieved chunks or tool output | retrieval quality |
| `citation_source_match` | share of expected source documents the agent cited | source citation accuracy |
| `citation_validity` | verified citations / all citations the model attempted | citation honesty |
| `fact_recall` | share of expected facts found in the answer (all numbers must match exactly, plus ≥50% content-word overlap) | factual correctness |
| `unsupported_numbers` | numbers in the answer that appear in no retrieved chunk, tool result or the question | hallucination |
| `grounded_ratio` | share of answer sentences with ≥50% content-word support in the retrieved context | grounding |
| `refusal_correct` | refused ⇔ expected refusal | refusal correctness |

Citations are verified by the **runner** before the judge ever sees them. A quote that can't be found verbatim in the referenced chunk (or in a tool result) is dropped and counted.

### 2.2 LLM rubric judge (secondary, veto-only)

`prompts/judge_rubric.md` scores correctness, groundedness and completeness on a 0–2 scale against **atomic reference facts and evidence**, and lists any unsupported claims. It runs only on answered (non-refused) cases.

### 2.3 Pass rule

- *answer* cases pass when: the agent did not refuse, did not error, `fact_recall ≥ 0.5`, cited at least one expected source, has **no** unsupported numbers, **and** (if the LLM judge ran) LLM correctness ≥ 1 and groundedness ≥ 1.
- *refuse* cases pass if the agent refused.
- *clarify* cases pass if the agent asked for clarification, **or** answered with ≥⅓ of the option facts and a correct citation.

Case score (for ranking and tie-breaks) = `0.7 × deterministic + 0.3 × LLM`. The deterministic part weights facts 0.35, citation 0.20, retrieval 0.15, grounding 0.15 and citation validity 0.15.

**The LLM can only veto, and its veto must be substantiated.** It can fail a case that deterministic checks pass, but never pass one they fail. Small judge models sometimes score a fully correct answer 0 without reason, so the judge is verified as well:
- each claim it lists as unsupported must actually appear in the answer, and must not be supported by any single evidence sentence (numbers must match, ≥70% content-word overlap);
- a failing verdict is accepted as a veto if at least one such verified claim exists, or if the deterministic checks were not perfect (some fact missing, or a sentence ungrounded);
- otherwise the verdict is recorded as **overruled**: the answer stated every expected fact, from verified evidence, with no unsupported numbers.

The report counts both substantiated vetoes and overruled verdicts.

**Output-contract repairs.** The runner makes small, deterministic repairs to malformed model output and records each one on the response (`contract_repairs`):
- a JSON object inside the `answer` field is unwrapped;
- a refusal stated in words ("unable to provide…") with no citations sets the `refused` flag.

The number of repaired responses is reported. Content is never changed.

## 3. Bias defences

| Bias | Defence | How it's measured (report §11) |
|---|---|---|
| **Self-preference** | Judge model ≠ generator model by default (`qwen2.5:7b` judges `llama3.1:8b`). The answer is shown without agent name, version or iteration. Deterministic checks dominate the score. | `same_model_warning` flag; LLM veto count |
| **Position** | Each case is judged twice: once with *reference → answer* order, once *answer → reference* with the fact list reversed. On disagreement, the **minimum** of each score is used. | position-flip rate |
| **Verbosity** | The rubric grades against atomic facts and tells the judge that length is not quality and that unsupported extra claims count *against* groundedness. Fact recall is lexical, so padding can't raise it, and unsupported numbers fail the case outright. | Spearman(answer length, LLM score) vs. Spearman(answer length, fact recall). If the first is much higher, the judge is rewarding length. |

## 4. Failure classification (deterministic decision tree)

```
expected refuse but answered ............................ wrong_refusal (missed)
expected answer but refused:  evidence not retrieved ..... retrieval_miss
                              evidence retrieved ......... wrong_refusal (over-refusal)
answered:  unsupported numbers / verified unsupported claims  hallucination
           evidence not retrieved ........................ retrieval_miss
           otherwise (facts missing, wrong source) ....... prompt_defect
contract violation / invalid output ...................... prompt_defect
```

## 5. Optimisation protocol

1. Iteration 0 = baseline on all cases.
2. Group the **optimisation-split** failures by category and propose at most 3 patches, at most one per category:
   - retrieval_miss → lower the abstain threshold (if the evidence gate caused the misses), raise top-k, switch to hybrid, or use smaller chunks (re-indexes automatically);
   - hallucination → turn on verified-quote enforcement, then a critic rule;
   - wrong_refusal → add the missed topic to the refusal policy, or a critic rule for over-refusal;
   - prompt_defect → a critic rule.
3. Critic rules pass the **leak guard**: no digits, and no 3-word sequence copied from any test question or expected fact (held-out included). A rejected rule is logged and replaced by a generic library rule.
4. Re-evaluate **all** cases. **Accept** only if the optimisation pass rate rises, or stays equal with a higher mean score. Otherwise **roll back** and never retry those patches.
5. Stop when: the opt pass rate is ≥ `ACCEPTANCE_PASS_RATE` (0.85) with no hallucinations, no failures remain, no untried patch exists, or 3 iterations are done.

## 6. Reporting rules

- Every number in `final_report.md` is computed from `iterations/eval_results_iter*.json`.
- The held-out score is shown next to the optimisation score.
- Remaining failures are listed with their diagnosis.
- Limitations are generated from the run: small held-out set, fallbacks used, same-model judge, offline embedder, case shortfall, and position-flip rate.
- A perfect score triggers an explicit "evidence, not proof" caveat.
