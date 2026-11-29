from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["supported", "partial", "unsupported"]


class Evidence(BaseModel):
    doc: str
    chunk_id: str
    quote: str
    similarity: float | None = None


class TopicGrounding(BaseModel):
    topic: str
    status: Status
    max_similarity: float
    evidence: list[Evidence] = Field(default_factory=list)
    rationale: str = ""
    decided_by: Literal["llm+verified_quote", "similarity_gate", "deterministic_fallback"] = "llm+verified_quote"


class GroundingReport(BaseModel):
    topics: list[TopicGrounding]
    supported: list[str]
    partial: list[str]
    unsupported: list[str]
    coverage_ratio: float
    decision: Literal["proceed", "proceed_with_warnings", "block"]
    recommendations: list[str]
