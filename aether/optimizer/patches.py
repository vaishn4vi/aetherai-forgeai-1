"""Typed, reversible patches applied to an AgentDefinition (targeted fixes, never regeneration)."""
from __future__ import annotations

from typing import Any

from aether.schemas.agent import AgentDefinition
from aether.schemas.optimization import Patch


def _get(obj: Any, path: str) -> Any:
    for part in path.split("."):
        obj = getattr(obj, part)
    return obj


def _set(obj: Any, path: str, value: Any) -> None:
    parts = path.split(".")
    for part in parts[:-1]:
        obj = getattr(obj, part)
    setattr(obj, parts[-1], value)


def apply_patches(defn: AgentDefinition, patches: list[Patch]) -> AgentDefinition:
    new = defn.model_copy(deep=True)
    for p in patches:
        if p.op == "set":
            p.old_value = _get(new, p.path)
            _set(new, p.path, p.value)
        elif p.op == "append_rule":
            p.old_value = None
            if p.value not in new.prompt_rules:
                new.prompt_rules.append(p.value)
        elif p.op == "add_refusal_topic":
            p.old_value = None
            if p.value not in new.refusal_policy.must_refuse_topics:
                new.refusal_policy.must_refuse_topics.append(p.value)
    if new.retrieval.chunk_overlap >= new.retrieval.chunk_size:
        new.retrieval.chunk_overlap = int(new.retrieval.chunk_size * 0.15)
    AgentDefinition.model_validate(new.model_dump())  # re-validate bounds
    new.version = defn.version + 1
    new.changelog = defn.changelog + [{"version": new.version,
                                       "patches": [p.model_dump() for p in patches]}]
    return new


def patch_key(p: Patch) -> str:
    return f"{p.op}:{p.path}:{p.value}"
