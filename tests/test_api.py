from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from aether.pipeline import run_factory
from tests.conftest import IT_DOCS


def test_api_lists_and_serves_artifacts(fake_llm, tmp_path, monkeypatch):
    from aether.config import get_settings
    runs = Path(get_settings().runs_dir)
    run_factory("IT helpdesk assistant for VPN and passwords.", IT_DOCS, {}, run_id="api_t", llm=fake_llm, runs_dir=runs)
    from api.main import app
    c = TestClient(app)
    assert c.get("/health").json()["status"] == "ok"
    assert any(r["run_id"] == "api_t" for r in c.get("/runs").json())
    detail = c.get("/runs/api_t").json()
    assert "final_report.md" in detail["artifacts"]
    assert c.get("/runs/api_t/artifacts/final_report.md").status_code == 200
    assert c.get("/runs/api_t/artifacts/../../etc/passwd").status_code == 404
    assert c.get("/runs/nope").status_code == 404
    assert c.post("/agents/chat", json={"definition_path": "/etc/passwd", "question": "x"}).status_code == 400
