"""AetherAI dashboard (Streamlit entry point):  streamlit run ui/app.py"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from common import list_runs, load, page, pct, status

page("Dashboard", "ForgeAI — the agent factory that proves its agents work.")

runs = list_runs()
complete = [r for r in runs if status(r).get("stage") == "complete"]
total_cases = 0
iters = 0
finals, holdouts = [], []
rows = []
for r in runs:
    st_ = status(r)
    sc = load(r / "scorecard.json") or {}
    ev = load(r / "07_eval_set.json") or {"cases": []}
    req = load(r / "03_requirements.json") or {}
    n_it = len(sc.get("iterations", []))
    if st_.get("stage") == "complete":
        total_cases += len(ev["cases"])
        iters += n_it
        finals.append(sc["final"]["pass_rate"])
        holdouts.append(sc["final"]["holdout_pass_rate"])
    rows.append({"run": r.name, "agent": req.get("agent_name", "—"), "stage": st_.get("stage"),
                 "cases": len(ev["cases"]) or None,
                 "baseline": pct(sc["initial"]["pass_rate"]) if sc else "—",
                 "final": pct(sc["final"]["pass_rate"]) if sc else "—",
                 "held-out": pct(sc["final"]["holdout_pass_rate"]) if sc else "—",
                 "iterations": n_it if sc else None, "updated": st_.get("updated")})

c = st.columns(5)
c[0].metric("Agents generated", len(complete))
c[1].metric("Mean final pass rate", pct(sum(finals) / len(finals)) if finals else "—")
c[2].metric("Mean held-out pass rate", pct(sum(holdouts) / len(holdouts)) if holdouts else "—")
c[3].metric("Optimisation iterations", iters)
c[4].metric("Generated test cases", total_cases)

st.subheader("Latest factory runs")
if rows:
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
else:
    st.info("No runs yet. Start with **Create Agent** in the sidebar, or run the two demos: "
            "`python scripts/run_demos.py`.")

st.subheader("How the factory works")
st.markdown("""
1. **Intake** – reads the brief and inventories the documents, asks ≤ 5 clarification questions.
2. **Groundability guard** – checks every requested topic against the documents with verified quotes; unsupported topics become refusals.
3. **Agent generation** – system prompt, RAG settings, tools (with logged reasons), output contract, refusal & citation policy.
4. **Evaluation** – ≥ 20 cases generated *from the documents*; evidence verified verbatim; deterministic checks + bias-controlled LLM judge.
5. **Critic–optimizer** – failures classified (retrieval miss / prompt defect / hallucination / wrong refusal), ≤ 3 rounds of targeted patches, rollback on regression, held-out split never used for decisions.
6. **Honest report** – every number computed from stored runs.
""")
