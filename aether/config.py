"""Central configuration. Every value can be overridden with an environment variable
(or a `.env` file). Nothing secret is hard-coded."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ---- LLM -------------------------------------------------------------
    llm_provider: Literal["ollama", "openai_compat", "replay", "fake"] = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    openai_base_url: str = "https://api.groq.com/openai/v1"
    openai_api_key: str = ""
    # Generator model (writes prompts, answers as the agent, generates tests)
    gen_model: str = "llama3.1:8b"
    # Judge model: deliberately a DIFFERENT model family to reduce self-preference bias
    judge_model: str = "qwen2.5:7b"
    temperature: float = 0.0
    llm_timeout_s: float = 600.0
    ollama_num_ctx: int = 6144  # smaller context = less RAM per loaded model
    ollama_keep_alive: str = "30m"  # keep models in memory between calls
    llm_max_retries: int = 2
    llm_cache_dir: Path = REPO_ROOT / ".cache" / "llm"

    # ---- Embeddings / retrieval -------------------------------------------
    embedding_backend: Literal["sentence_transformers", "hashing"] = "sentence_transformers"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    index_dir: Path = REPO_ROOT / ".cache" / "indexes"

    # ---- Factory ------------------------------------------------------------
    runs_dir: Path = REPO_ROOT / "runs"
    max_questions: int = Field(default=5, le=5)
    max_iterations: int = Field(default=3, le=3)
    min_eval_cases: int = 20
    acceptance_pass_rate: float = 0.85
    holdout_fraction: float = 0.3
    judge_swap_check: bool = True  # position-bias defence (run judge twice, swapped order)
    use_llm_judge: bool = True
    random_seed: int = 7


@lru_cache
def get_settings() -> Settings:
    return Settings()
