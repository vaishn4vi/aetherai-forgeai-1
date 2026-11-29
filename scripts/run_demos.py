"""Run both demonstrations end-to-end and write all artifacts to runs/<demo>/ (commit them afterwards).

    python scripts/run_demos.py              # both demos
    python scripts/run_demos.py hr_policy    # one demo
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aether.config import get_settings  # noqa: E402
from aether.pipeline import run_factory  # noqa: E402

DEMOS = ["hr_policy", "procurement"]


def main(names: list[str]) -> int:
    s = get_settings()
    if s.llm_provider == "fake":
        print("Refusing to create demo artifacts with the fake test LLM.")
        return 1
    for name in names:
        d = ROOT / "demos" / name
        run_dir = Path(s.runs_dir) / f"{name}_demo"
        if run_dir.exists():
            shutil.rmtree(run_dir)  # a demo run is always regenerated from scratch, never patched by hand
        print(f"\n=== {name} ===")
        _, out = run_factory((d / "brief.md").read_text(encoding="utf-8"), d / "docs",
                             json.loads((d / "answers.json").read_text(encoding="utf-8")),
                             run_id=f"{name}_demo", progress=lambda m: print("  ·", m))
        if out["status"] != "complete":
            print("  blocked by groundability guard")
            continue
        sc = out["report"]["final_scorecard"]
        print(f"  final pass rate {sc['pass_rate']:.1%}, held-out {sc['holdout_pass_rate']:.1%} -> {run_dir}/final_report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or DEMOS))
