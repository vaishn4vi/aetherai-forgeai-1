from __future__ import annotations

import json
import tempfile
from pathlib import Path

import streamlit as st

from common import list_runs, page

from aether.llm.provider import LLMClient, LLMError
from aether.runner.agent_runner import AgentRunner, load_definition

page("Agent Playground", "Chat with ANY generated agent definition through the generic runner")

options: dict[str, Path] = {}
for r in list_runs():
    for f in [r / "agent_definition.final.json", r / "06_agent_definition.v0.json"]:
        if f.exists():
            options[f"{r.name} · {f.name}"] = f
up = st.file_uploader("…or load any agent_definition.json", type=["json"])
if up:
    tmp = Path(tempfile.gettempdir()) / f"uploaded_{up.name}"
    tmp.write_bytes(up.getvalue())
    options = {f"uploaded · {up.name}": tmp, **options}
if not options:
    st.info("No agent definitions found yet.")
    st.stop()
key = st.selectbox("Agent", list(options))
path = options[key]
if st.session_state.get("pg_agent") != str(path):
    st.session_state.update(pg_agent=str(path), pg_history=[])
try:
    defn = load_definition(path)
except Exception as e:
    st.error(f"Invalid agent definition: {e}")
    st.stop()


@st.cache_resource(show_spinner="Loading agent and document index…")
def get_runner(p: str, mtime: float) -> AgentRunner:
    return AgentRunner(load_definition(p), LLMClient())


runner = get_runner(str(path), path.stat().st_mtime)
st.caption(f"**{defn.name}** v{defn.version} · tools: {', '.join(defn.tools) or 'none'} · top-k {defn.retrieval.top_k} · "
           f"threshold {defn.retrieval.similarity_threshold} · {defn.retrieval.mode} retrieval · docs: `{defn.source_docs_dir}`")

for q, resp in st.session_state["pg_history"]:
    st.chat_message("user").write(q)
    with st.chat_message("assistant"):
        if resp["refused"]:
            st.warning("Refused: " + resp["answer"])
            if resp.get("refusal_reason"):
                st.caption(resp["refusal_reason"])
        else:
            st.write(resp["answer"])
        if resp.get("clarification_question"):
            st.info("Clarification: " + resp["clarification_question"])
        for c in resp["citations"]:
            loc = f"p.{c['page']}" if c.get("page") else (f"row {c['row']}" if c.get("row") else "")
            st.caption(f"📎 {c['doc']} {loc} — “{c['quote']}”")
        for t in resp["tool_calls"]:
            st.caption(f"⚙️ {t['tool']}({json.dumps(t['args'])}) → {t.get('error') or json.dumps(t['result'])[:200]}")

q = st.chat_input("Ask the agent…")
if q:
    hist = [(h[0], h[1]["answer"]) for h in st.session_state["pg_history"]]
    with st.spinner("Retrieving and answering…"):
        try:
            resp = runner.answer(q, hist)
        except LLMError as e:
            st.error(f"LLM error: {e}")
            st.stop()
    st.session_state["pg_history"].append((q, resp.model_dump()))
    st.rerun()
