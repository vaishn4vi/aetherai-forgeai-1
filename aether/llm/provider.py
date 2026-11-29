"""Model-agnostic LLM access.

* `OllamaProvider`       – local models through the Ollama HTTP API.
* `OpenAICompatProvider` – any OpenAI-compatible endpoint (Groq, Together, vLLM, LM Studio…).
* `ReplayProvider`       – answers ONLY from the on-disk cache. Lets a reviewer re-run a
                           committed pipeline without any model installed; a cache miss is an error.
* `FakeProvider`         – scripted responses for the test-suite. Never used for demo artifacts.

`LLMClient` wraps a provider with caching, retries, JSON parsing + Pydantic validation and a
per-run call log (`llm_calls.jsonl`), so every LLM decision in a run is auditable.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Callable, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from aether.config import Settings, get_settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)
Message = dict[str, str]


class LLMError(RuntimeError):
    """Raised when the model cannot produce a valid response after retries."""


class Provider(Protocol):
    name: str

    def complete(self, messages: list[Message], model: str, json_mode: bool, temperature: float) -> str: ...


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, timeout: float, num_ctx: int = 6144, keep_alive: str = "30m") -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.num_ctx = num_ctx
        self.keep_alive = keep_alive

    def complete(self, messages: list[Message], model: str, json_mode: bool, temperature: float) -> str:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": {"temperature": temperature, "num_ctx": self.num_ctx},
        }
        if json_mode:
            payload["format"] = "json"
        try:
            r = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise LLMError(f"Ollama request failed ({model}): {e}") from e
        return r.json()["message"]["content"]


class OpenAICompatProvider:
    name = "openai_compat"

    def __init__(self, base_url: str, api_key: str, timeout: float) -> None:
        if not api_key:
            raise LLMError("OPENAI_API_KEY is empty – set it in .env to use the openai_compat provider")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def complete(self, messages: list[Message], model: str, json_mode: bool, temperature: float) -> str:
        payload: dict[str, Any] = {"model": model, "messages": messages, "temperature": temperature}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            r = httpx.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=self.timeout,
            )
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise LLMError(f"OpenAI-compatible request failed ({model}): {e}") from e
        return r.json()["choices"][0]["message"]["content"]


class ReplayProvider:
    name = "replay"

    def complete(self, messages: list[Message], model: str, json_mode: bool, temperature: float) -> str:
        raise LLMError("Replay mode: response not found in cache (the run cannot be replayed exactly)")


class FakeProvider:
    """Test double. `router(stage, messages) -> str` decides the response."""

    name = "fake"

    def __init__(self, router: Callable[[str, list[Message]], str]) -> None:
        self.router = router
        self.stage = ""

    def complete(self, messages: list[Message], model: str, json_mode: bool, temperature: float) -> str:
        return self.router(self.stage, messages)


def build_provider(settings: Settings) -> Provider:
    if settings.llm_provider == "ollama":
        return OllamaProvider(settings.ollama_base_url, settings.llm_timeout_s, settings.ollama_num_ctx,
                              settings.ollama_keep_alive)
    if settings.llm_provider == "openai_compat":
        return OpenAICompatProvider(settings.openai_base_url, settings.openai_api_key, settings.llm_timeout_s)
    if settings.llm_provider == "replay":
        return ReplayProvider()
    raise LLMError("The 'fake' provider must be constructed explicitly by tests")


_JSON_BLOCK = re.compile(r"\{.*\}", re.S)


def extract_json(text: str) -> Any:
    """Parse JSON even if the model wrapped it in prose or ``` fences."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = _JSON_BLOCK.search(text)
    if not m:
        raise ValueError("no JSON object found in model output")
    return json.loads(m.group(0))


class LLMClient:
    def __init__(self, settings: Settings | None = None, provider: Provider | None = None) -> None:
        self.settings = settings or get_settings()
        self.provider = provider or build_provider(self.settings)
        self.cache_dir = Path(self.settings.llm_cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.call_log: Path | None = None
        self.stats = {"calls": 0, "cache_hits": 0, "failures": 0, "fallbacks": 0, "latency_ms": 0.0}
        self.fallback_events: list[dict[str, str]] = []

    # ---- bookkeeping ---------------------------------------------------------
    def attach_run(self, run_dir: Path) -> None:
        self.call_log = run_dir / "llm_calls.jsonl"

    def record_fallback(self, stage: str, reason: str) -> None:
        """Every time a stage falls back to deterministic logic it is recorded and reported."""
        self.stats["fallbacks"] += 1
        self.fallback_events.append({"stage": stage, "reason": reason[:300]})
        log.warning("Deterministic fallback used in %s: %s", stage, reason)

    def _key(self, messages: list[Message], model: str, json_mode: bool, temperature: float) -> str:
        blob = json.dumps([self.provider.name if self.provider.name == "fake" else "real", model, messages,
                           json_mode, temperature], sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def _log(self, entry: dict[str, Any]) -> None:
        if self.call_log is None:
            return
        with self.call_log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    # ---- public API ------------------------------------------------------------
    def complete(self, stage: str, messages: list[Message], *, model: str | None = None,
                 json_mode: bool = False, temperature: float | None = None) -> str:
        model = model or self.settings.gen_model
        temperature = self.settings.temperature if temperature is None else temperature
        if isinstance(self.provider, FakeProvider):
            self.provider.stage = stage
        key = self._key(messages, model, json_mode, temperature)
        cache_file = self.cache_dir / f"{key}.json"
        t0 = time.perf_counter()
        cached = False
        if cache_file.exists() and not isinstance(self.provider, FakeProvider):
            out = json.loads(cache_file.read_text(encoding="utf-8"))["response"]
            cached = True
            self.stats["cache_hits"] += 1
        else:
            out = self.provider.complete(messages, model, json_mode, temperature)
            if not isinstance(self.provider, FakeProvider):
                cache_file.write_text(json.dumps({"model": model, "response": out}), encoding="utf-8")
        ms = (time.perf_counter() - t0) * 1000
        self.stats["calls"] += 1
        self.stats["latency_ms"] += ms
        self._log({"ts": time.time(), "stage": stage, "model": model, "cache_key": key, "cached": cached,
                   "latency_ms": round(ms, 1), "prompt_chars": sum(len(m["content"]) for m in messages),
                   "messages": messages, "response": out})
        return out

    def complete_json(self, stage: str, messages: list[Message], schema: type[T], *,
                      model: str | None = None, temperature: float | None = None) -> T:
        """Ask for JSON, validate with Pydantic, and on failure re-ask with the error message."""
        msgs = list(messages)
        last_err = ""
        for attempt in range(self.settings.llm_max_retries + 1):
            raw = self.complete(stage, msgs, model=model, json_mode=True,
                                temperature=temperature if attempt == 0 else 0.2)
            try:
                return schema.model_validate(extract_json(raw))
            except (ValueError, ValidationError) as e:
                last_err = str(e)[:800]
                log.info("%s: invalid JSON on attempt %d: %s", stage, attempt + 1, last_err[:200])
                msgs = messages + [
                    {"role": "assistant", "content": raw[:2000]},
                    {"role": "user", "content": f"Your output was invalid: {last_err}\n"
                                                f"Return ONLY a JSON object matching the requested schema."},
                ]
        self.stats["failures"] += 1
        raise LLMError(f"{stage}: model did not return valid JSON after retries: {last_err}")
