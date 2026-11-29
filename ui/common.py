"""Shared helpers for the Streamlit UI (reads run artifacts from runs/; no pipeline logic here)."""
from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path
from typing import Any

import streamlit as st

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from aether.config import get_settings  # noqa: E402

CSS = """
<style>
.block-container {padding-top: 1.6rem; max-width: 1250px;}
[data-testid="stMetricValue"] {font-size: 1.7rem;}
.pill {display:inline-block;padding:2px 10px;border-radius:999px;font-size:0.78rem;font-weight:600;margin-right:6px}
.ok {background:#e6f4ea;color:#1e7e34} .warn {background:#fff4e5;color:#a35f00} .bad {background:#fdecea;color:#b3261e}
.muted {color:#6b7280;font-size:0.85rem}
.card {border:1px solid #e5e7eb;border-radius:10px;padding:14px 16px;margin-bottom:10px;background:#fafafa}
</style>
"""


def page(title: str, subtitle: str = "") -> None:
    st.set_page_config(page_title=f"AetherAI · {title}", page_icon="⚒️", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    s = get_settings()
    with st.sidebar:
        st.markdown("### ⚒️ AetherAI\n**ForgeAI agent factory**")
        st.caption(f"LLM: `{s.llm_provider}` · gen `{s.gen_model}` · judge `{s.judge_model}`")
        st.caption(f"Embeddings: `{s.embedding_backend}`")
    st.title(title)
    if subtitle:
        st.caption(subtitle)


def pill(text: str, kind: str = "ok") -> str:
    return f'<span class="pill {kind}">{text}</span>'


def runs_dir() -> Path:
    return Path(get_settings().runs_dir)


def list_runs() -> list[Path]:
    d = runs_dir()
    if not d.exists():
        return []
    return sorted([p for p in d.iterdir() if p.is_dir() and (p / "status.json").exists()],
                  key=lambda p: p.stat().st_mtime, reverse=True)


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def status(run: Path) -> dict:
    return load(run / "status.json") or {}


def run_picker(label: str = "Factory run", only_complete: bool = True) -> Path | None:
    runs = [r for r in list_runs() if not only_complete or status(r).get("stage") == "complete"]
    if not runs:
        st.info("No completed factory runs yet. Create one on the **Create Agent** page or run "
                "`python scripts/run_demos.py`.")
        return None
    default = st.session_state.get("selected_run")
    names = [r.name for r in runs]
    idx = names.index(default) if default in names else 0
    name = st.selectbox(label, names, index=idx)
    st.session_state["selected_run"] = name
    return runs_dir() / name


def eval_runs(run: Path) -> list[dict]:
    it = run / "iterations"
    files = sorted(it.glob("eval_results_iter*.json"), key=lambda p: int(p.stem.split("iter")[-1]))
    return [load(f) for f in files]


def zip_dir(run: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in run.rglob("*"):
            if p.is_file():
                z.write(p, p.relative_to(run.parent))
    return buf.getvalue()


def pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"
