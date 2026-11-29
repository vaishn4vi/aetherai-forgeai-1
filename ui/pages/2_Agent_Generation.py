from __future__ import annotations

import pandas as pd
import streamlit as st

from common import load, page, run_picker

page("Agent Generation", "The declarative agent definition produced by the factory")
run = run_picker()
if run:
    v0 = load(run / "06_agent_definition.v0.json")
    fin = load(run / "agent_definition.final.json")
    which = st.radio("Version", [f"final (v{fin['version']})", "v0 (as generated)"], horizontal=True)
    d = fin if which.startswith("final") else v0
    c1, c2 = st.columns([3, 2])
    with c1:
        st.subheader("System prompt")
        st.code(d["system_prompt"], language="markdown")
        if d["prompt_rules"]:
            st.markdown("**Rules added by the optimizer**")
            for r in d["prompt_rules"]:
                st.markdown(f"- {r}")
        st.subheader("Refusal policy")
        rp = d["refusal_policy"]
        st.markdown("**Must refuse:** " + (", ".join(rp["must_refuse_topics"]) or "—"))
        st.markdown("**Unsupported by documents (refused):** " + (", ".join(rp["unsupported_topics"]) or "—"))
        st.markdown(f"**Abstain when no evidence:** {rp['abstain_when_no_evidence']}  \n**Message:** _{rp['refusal_message']}_")
    with c2:
        st.subheader("RAG configuration")
        r = d["retrieval"]
        why = (d["changelog"][0] if d["changelog"] else {}).get("retrieval_rationale", {})
        st.dataframe(pd.DataFrame([{"parameter": k, "value": str(r[k]), "why": why.get(k, "")}
                                   for k in ["chunk_size", "chunk_overlap", "top_k", "similarity_threshold", "mode",
                                             "embedding_backend", "embedding_model"]]),
                     hide_index=True, width="stretch")
        st.subheader("Citation policy")
        st.json(d["citation_policy"])
        st.subheader("Output contract")
        st.json(d["output_contract"]["json_schema"])
    st.subheader("Tool selection (logged decisions)")
    st.dataframe(pd.DataFrame([{"tool": t["name"], "selected": "✅" if t["selected"] else "—", "reason": t["reason"],
                                "signals": ", ".join(t["signals"])} for t in d["tool_decisions"]]),
                 hide_index=True, width="stretch")
    st.subheader("Changelog")
    st.json(d["changelog"], expanded=False)
    st.download_button("Download agent_definition.json", data=(run / "agent_definition.final.json").read_bytes(),
                       file_name=f"{fin['agent_id']}_v{fin['version']}.json", mime="application/json")
