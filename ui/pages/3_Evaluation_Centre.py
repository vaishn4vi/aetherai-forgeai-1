from __future__ import annotations

import pandas as pd
import streamlit as st

from common import eval_runs, load, page, pct, run_picker

page("Evaluation Centre", "Generated test cases, per-case results, scores and failure categories")
run = run_picker()
if run:
    ev = load(run / "07_eval_set.json")
    runs = eval_runs(run)
    tab_cases, tab_results = st.tabs(["Generated test cases", "Results"])
    with tab_cases:
        stats = ev["generation_stats"]
        c = st.columns(4)
        c[0].metric("Cases", stats["total"])
        c[1].metric("Meets ≥20", "yes" if stats["meets_minimum"] else "NO")
        c[2].metric("Rejected by validators", sum(stats["rejections"].values()))
        c[3].metric("Held-out cases", sum(x["split"] == "holdout" for x in ev["cases"]))
        st.dataframe(pd.DataFrame([{"id": x["case_id"], "category": x["category"], "split": x["split"],
                                    "expected": x["expected_behavior"], "question": x["question"],
                                    "expected facts": " | ".join(x["expected_facts"]),
                                    "sources": ", ".join(x["expected_sources"])} for x in ev["cases"]]),
                     hide_index=True, width="stretch")
        with st.expander("Validator rejections"):
            st.json(stats["rejections"])
    with tab_results:
        labels = [f"iteration {r['iteration']} (agent v{r['agent_version']})" for r in runs]
        i = st.selectbox("Evaluation run", range(len(runs)), format_func=lambda k: labels[k], index=len(runs) - 1)
        er = runs[i]
        sc = er["scorecard"]
        c = st.columns(6)
        c[0].metric("Pass rate", pct(sc["pass_rate"]))
        c[1].metric("Held-out", pct(sc["holdout_pass_rate"]))
        c[2].metric("Grounding", f"{sc['metrics']['grounding']:.2f}")
        c[3].metric("Fact recall", f"{sc['metrics']['factual_correctness']:.2f}")
        c[4].metric("Citation accuracy", f"{sc['metrics']['citation_accuracy']:.2f}")
        c[5].metric("Refusal correctness", f"{sc['metrics']['refusal_correctness']:.2f}")
        if sc["failure_counts"]:
            st.bar_chart(pd.Series(sc["failure_counts"], name="failures"))
        only_fail = st.toggle("Show failures only", value=False)
        rows = []
        for r in er["results"]:
            if only_fail and r["passed"]:
                continue
            ch = r["checks"]
            rows.append({"id": r["case_id"], "pass": "✅" if r["passed"] else "❌", "category": r["category"],
                         "split": r["split"], "score": r["score"], "fact recall": ch.get("fact_recall"),
                         "retrieval": ch.get("retrieval_recall"), "citation": ch.get("citation_source_match"),
                         "llm": ch.get("llm_score"), "failure": r.get("failure_category") or ""})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        pick = st.selectbox("Inspect case", [r["case_id"] for r in er["results"]])
        r = next(x for x in er["results"] if x["case_id"] == pick)
        case = next(x for x in ev["cases"] if x["case_id"] == pick)
        st.markdown(f"**Q:** {r['question']}  \n**Expected:** {r['expected_behavior']} · facts: "
                    f"{'; '.join(case['expected_facts']) or '—'}")
        resp = r["response"]
        st.markdown(("🛑 **Refused:** " if resp["refused"] else "💬 **Answer:** ") + resp["answer"])
        for c_ in resp["citations"]:
            st.caption(f"↳ {c_['doc']} {('p.' + str(c_['page'])) if c_.get('page') else ''}: “{c_['quote']}”")
        if r.get("failure_reason"):
            st.error(f"{r['failure_category']}: {r['failure_reason']}")
        with st.expander("All checks"):
            st.json(r["checks"])
