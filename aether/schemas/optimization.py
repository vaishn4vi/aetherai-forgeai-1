from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class Patch(BaseModel):
    """A single, typed, reversible change to an AgentDefinition."""

    op: Literal["set", "append_rule", "add_refusal_topic"]
    path: str  # dotted path, e.g. "retrieval.top_k" or "prompt_rules"
    value: Any
    old_value: Any = None
    reason: str
    addresses: list[str] = Field(default_factory=list)  # case ids
    failure_category: str = ""


class IterationLog(BaseModel):
    iteration: int
    previous_score: float
    previous_opt_pass_rate: float
    failed_cases: list[str]
    failure_categories: dict[str, int]
    root_causes: list[str]
    changes: list[Patch]
    rejected_changes: list[dict[str, Any]] = Field(default_factory=list)
    new_score: float
    new_opt_pass_rate: float
    new_holdout_pass_rate: float
    remaining_failures: list[str]
    accepted: bool
    decision: str
