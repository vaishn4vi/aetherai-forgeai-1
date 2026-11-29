from __future__ import annotations

import os
from pathlib import Path

import pytest

# Tests run fully offline: hashing embedder, fake LLM, temp cache/index/run dirs.
os.environ["EMBEDDING_BACKEND"] = "hashing"
os.environ["LLM_PROVIDER"] = "fake"


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("INDEX_DIR", str(tmp_path / "idx"))
    monkeypatch.setenv("LLM_CACHE_DIR", str(tmp_path / "llmcache"))
    monkeypatch.setenv("RUNS_DIR", str(tmp_path / "runs"))
    # tests must not depend on the developer's .env
    for k, v in {"JUDGE_SWAP_CHECK": "true", "USE_LLM_JUDGE": "true", "MAX_ITERATIONS": "3",
                 "ACCEPTANCE_PASS_RATE": "0.85", "HOLDOUT_FRACTION": "0.3", "EMBEDDING_BACKEND": "hashing",
                 "GEN_MODEL": "llama3.1:8b", "JUDGE_MODEL": "qwen2.5:7b"}.items():
        monkeypatch.setenv(k, v)
    from aether.config import get_settings
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def fake_llm():
    from aether.llm.provider import FakeProvider, LLMClient
    from tests.fake_llm import router
    return LLMClient(provider=FakeProvider(router))


REPO = Path(__file__).resolve().parent.parent
HR_DOCS = REPO / "demos" / "hr_policy" / "docs"
PROC_DOCS = REPO / "demos" / "procurement" / "docs"
IT_DOCS = REPO / "examples" / "it_helpdesk" / "docs"
