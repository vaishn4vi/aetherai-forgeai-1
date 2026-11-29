# Critical review (as an interviewer would see it)

Weak points to expect questions about, with honest answers.

| Likely question | Honest answer | Possible next step |
|---|---|---|
| "The same LLM family writes the test questions. Isn't that circular?" | Partly. Expected answers are verified against the documents in code, so a *wrong* answer key is impossible. But question *style* may suit LLMs. The held-out split and the report limitation make this visible. | Add a small set of human-written questions as a third split. |
| "Lexical fact matching is crude." | It's conservative: numbers must match exactly, so it never rewards a wrong figure. Its failure mode is false negatives on paraphrases. The LLM judge can't override it upward, on purpose. | NLI-based entailment check as an additional signal. |
| "Why did the optimizer only change a few things?" | Changes are bounded and attributable (≤3 per iteration, typed). A rolled-back candidate is logged, not hidden. | Prompt tournament: 2–3 candidate prompts per iteration. |
| "Held-out is only ~7 cases." | Correct. The report states the per-case weight (≈14 pp). | Generate 40+ cases when the documents allow; bootstrap confidence intervals. |
| "Is tool selection keyword-based?" | It's the LLM's explicit `required_tools` plus ≥2 keyword signals, with prerequisites (no CSV → no csv_lookup). Keywords miss negation. | Ask the LLM for a per-tool justification, verified against the requirements. |
| "What if the documents change?" | The index is keyed by document content hash, so it rebuilds automatically. Re-running the factory re-validates. | Regression mode: re-run the stored eval set on new documents and diff. |
| "Streamlit runs the factory synchronously." | Fine for a single-user demo. The API already runs stage B as a background task. | Job queue (RQ/Celery) for multi-user use. |
| "8B models score low." | The system is model-agnostic (`openai_compat`). The point is that the score is trustworthy and the improvement is attributable. | Run the same demos with a larger model and compare scorecards. |

## Pre-submission checklist

- [ ] `python -m pytest` passes on a fresh clone.
- [ ] `python -m aether.cli check` prints READY.
- [ ] `python scripts/run_demos.py` completes; both `runs/*_demo/` are committed **unedited**.
- [ ] Read both `final_report.md` files and make sure you can explain every remaining failure.
- [ ] Screenshots of all 7 pages are in `docs/screenshots/`.
- [ ] `.env` is NOT committed (`git status` shows it ignored).
- [ ] Video recorded following `docs/demo_video_script.md`.
