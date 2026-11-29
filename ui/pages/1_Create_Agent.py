from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
import streamlit as st

from common import REPO, load, page, pct, pill

from aether.llm.provider import LLMClient, LLMError
from aether.pipeline import complete_run, start_run

page("Create Agent", "Brief + documents → clarification → requirements → groundability → agent → evaluation → optimisation")

folders = sorted([p for p in (REPO / "demos").glob("*/docs")] + [p for p in (REPO / "examples").glob("*/docs")])
brief_files = {p.parent.name: p.parent / "brief.md" for p in folders}

with st.form("intake"):
    src = st.radio("Documents", ["Use a folder from the repository", "Upload files (PDF / CSV / TXT / MD)"], horizontal=True)
    folder = st.selectbox("Folder", [str(p.relative_to(REPO)) for p in folders]) if folders else None
    uploads = st.file_uploader("Upload documents", type=["pdf", "csv", "txt", "md"], accept_multiple_files=True)
    prefill = ""
    if folder:
        bf = brief_files.get(Path(folder).parent.name)
        prefill = bf.read_text(encoding="utf-8") if bf and bf.exists() else ""
    brief = st.text_area("Business brief (one paragraph)", value=prefill, height=150)
    run_label = st.text_input("Run name (optional)", "")
    go = st.form_submit_button("1 · Analyse brief and documents", type="primary")

if go:
    if not brief.strip():
        st.error("Please write a brief.")
        st.stop()
    if src.startswith("Upload"):
        if not uploads:
            st.error("Please upload at least one document.")
            st.stop()
        docs_dir = REPO / "uploads" / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        docs_dir.mkdir(parents=True, exist_ok=True)
        for f in uploads:
            (docs_dir / Path(f.name).name).write_bytes(f.getvalue())
    else:
        docs_dir = REPO / str(folder)
    try:
        with st.spinner("Ingesting documents and preparing clarification questions…"):
            run_dir, qs, inv = start_run(brief, docs_dir, run_label or None, LLMClient())
        st.session_state.update(create_run=str(run_dir), create_qs=qs.model_dump(), create_inv=inv.model_dump())
    except (LLMError, RuntimeError, OSError) as e:
        st.error(f"Could not start the run: {e}")

if "create_run" in st.session_state:
    run_dir = Path(st.session_state["create_run"])
    inv, qs = st.session_state["create_inv"], st.session_state["create_qs"]
    st.subheader("Document inventory")
    st.dataframe(pd.DataFrame([{"document": d["name"], "type": d["doc_type"], "pages": d["pages"], "rows": d["rows"],
                                "chunks": d["n_chunks"], "headings": "; ".join(d["headings"][:5])}
                               for d in inv["documents"]]), hide_index=True, width="stretch")
    for w in inv.get("warnings", []):
        st.warning(w)
    st.subheader(f"Clarification dialogue ({len(qs['questions'])} question(s), max 5)")
    if qs.get("understood_intent"):
        st.caption(f"Understood intent: {qs['understood_intent']}")
    with st.form("answers"):
        answers = {}
        for q in qs["questions"]:
            answers[q["id"]] = st.text_input(q["question"], placeholder=f"Default if blank: {q['default_assumption']}",
                                             help=q.get("why"))
        run_go = st.form_submit_button("2 · Run the factory", type="primary")
    if run_go:
        box = st.status("Running ForgeAI…", expanded=True)
        try:
            out = complete_run(run_dir, {k: v for k, v in answers.items() if v.strip()}, LLMClient(),
                               progress=lambda m: box.write(m))
            box.update(label="Factory run finished", state="complete")
            st.session_state["selected_run"] = run_dir.name
        except (LLMError, RuntimeError) as e:
            box.update(label="Factory run failed", state="error")
            st.error(str(e))
            st.stop()
        if out["status"] == "blocked":
            st.error("Agent generation was BLOCKED by the groundability guard.")
    req = load(run_dir / "03_requirements.json")
    g = load(run_dir / "04_grounding_report.json")
    if req:
        st.subheader("Requirements preview")
        c1, c2 = st.columns(2)
        c1.markdown(f"**{req['agent_name']}** — {req['scope']}\n\n**Audience:** {req['audience']}  \n**Tone:** {req['tone']}")
        c1.markdown("**Must answer:** " + ", ".join(req["must_answer_topics"]))
        c2.markdown("**Must refuse:** " + (", ".join(req["must_refuse_topics"]) or "—"))
        c2.markdown("**Unsupported knowledge:** " + (", ".join(req["unsupported_knowledge"]) or "—"))
        c2.markdown("**Required tools:** " + (", ".join(req["required_tools"]) or "—"))
        with st.expander("requirements.json"):
            st.json(req)
    if g:
        kind = {"proceed": "ok", "proceed_with_warnings": "warn", "block": "bad"}[g["decision"]]
        st.subheader("Groundability report")
        st.markdown(pill(g["decision"].replace("_", " "), kind) + f"must-answer coverage **{pct(g['coverage_ratio'])}**",
                    unsafe_allow_html=True)
        st.dataframe(pd.DataFrame([{"topic": t["topic"], "status": t["status"], "max similarity": t["max_similarity"],
                                    "evidence": (t["evidence"][0]["doc"] + ": " + t["evidence"][0]["quote"]) if t["evidence"] else "—",
                                    "decided by": t["decided_by"]} for t in g["topics"]]),
                     hide_index=True, width="stretch")
        for r in g["recommendations"]:
            st.markdown(f"- {r}")
    sc = load(run_dir / "scorecard.json")
    if sc:
        st.success(f"Agent generated. Baseline pass rate {pct(sc['initial']['pass_rate'])} → final "
                   f"{pct(sc['final']['pass_rate'])} (held-out {pct(sc['final']['holdout_pass_rate'])}). "
                   "Inspect it on the Agent Generation, Evaluation and Optimization pages.")
