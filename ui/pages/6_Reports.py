from __future__ import annotations

import streamlit as st

from common import page, run_picker, zip_dir

page("Reports", "Honest final report and complete run artifacts")
run = run_picker()
if run:
    md = (run / "final_report.md").read_text(encoding="utf-8")
    c = st.columns(3)
    c[0].download_button("⬇ final_report.md", md, file_name=f"{run.name}_final_report.md", mime="text/markdown")
    c[1].download_button("⬇ final_report.json", (run / "final_report.json").read_bytes(),
                         file_name=f"{run.name}_final_report.json", mime="application/json")
    c[2].download_button("⬇ all run artifacts (.zip)", zip_dir(run), file_name=f"{run.name}.zip", mime="application/zip")
    with st.expander("Artifacts in this run"):
        for p in sorted(run.rglob("*")):
            if p.is_file():
                st.caption(f"{p.relative_to(run)} · {p.stat().st_size / 1024:.1f} KB")
    st.markdown(md)
