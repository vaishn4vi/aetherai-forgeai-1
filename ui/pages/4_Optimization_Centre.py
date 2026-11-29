from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from common import eval_runs, load, page, pct, pill, run_picker

page("Optimization Centre", "Critic–optimizer loop: iteration timeline, targeted changes and failure resolution")
run = run_picker()
if run:
    log = load(run / "iterations" / "iteration_log.json") or {"iterations": [], "stop_reason": "—"}
    runs = eval_runs(run)
    st.markdown(f"**Loop stopped:** {log['stop_reason']}")
    df = pd.DataFrame([{"iteration": r["iteration"], "pass rate": r["scorecard"]["pass_rate"],
                        "opt split": r["scorecard"]["opt_pass_rate"],
                        "held-out": r["scorecard"]["holdout_pass_rate"]} for r in runs]).set_index("iteration")
    st.line_chart(df)
    base = runs[0]["scorecard"]
    st.subheader("Timeline")
    st.markdown(f'<div class="card"><b>Iteration 0 — baseline</b> · pass {pct(base["pass_rate"])} · '
                f'held-out {pct(base["holdout_pass_rate"])} · failures {base["failure_counts"]}</div>',
                unsafe_allow_html=True)
    for it in log["iterations"]:
        kind = "ok" if it["accepted"] else ("warn" if it["changes"] else "bad")
        with st.container(border=True):
            st.markdown(f"**Iteration {it['iteration']}** " + pill(it["decision"], kind), unsafe_allow_html=True)
            c = st.columns(3)
            c[0].metric("Opt pass rate", pct(it["new_opt_pass_rate"]),
                        delta=f"{(it['new_opt_pass_rate'] - it['previous_opt_pass_rate']) * 100:+.1f} pp")
            c[1].metric("Mean score", f"{it['new_score']:.3f}", delta=f"{it['new_score'] - it['previous_score']:+.3f}")
            c[2].metric("Held-out (not used for decisions)", pct(it["new_holdout_pass_rate"]))
            st.markdown("**Failed opt cases:** " + (", ".join(it["failed_cases"]) or "—"))
            for rc in it["root_causes"]:
                st.markdown(f"- root cause: {rc}")
            if it["changes"]:
                st.dataframe(pd.DataFrame([{"op": p["op"], "path": p["path"], "old": json.dumps(p["old_value"]),
                                            "new": json.dumps(p["value"]), "category": p["failure_category"],
                                            "reason": p["reason"], "addresses": ", ".join(p["addresses"])}
                                           for p in it["changes"]]), hide_index=True, width="stretch")
            for rj in it.get("rejected_changes", []):
                st.caption(f"Rejected critic rule ({rj['reason']}): {rj['rule']}")
    st.subheader("Failure resolution (per case across iterations)")
    table = {}
    for r in runs:
        for res in r["results"]:
            table.setdefault(res["case_id"], {})[f"iter {r['iteration']}"] = "✅" if res["passed"] else f"❌ {res.get('failure_category') or ''}"
    st.dataframe(pd.DataFrame(table).T, width="stretch")
