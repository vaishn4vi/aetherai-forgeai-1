from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Category = Literal["answerable", "multi_doc", "edge", "out_of_scope", "ambiguous"]
Behavior = Literal["answer", "refuse", "clarify"]
FailureCategory = Literal["retrieval_miss", "prompt_defect", "hallucination", "wrong_refusal"]


class EvidenceSpan(BaseModel):
    doc: str
    quote: str  # verified verbatim against the source document by code


class EvalCase(BaseModel):
    case_id: str
    category: Category
    question: str
    expected_behavior: Behavior
    expected_facts: list[str] = Field(default_factory=list)
    expected_sources: list[str] = Field(default_factory=list)
    evidence: list[EvidenceSpan] = Field(default_factory=list)
    topic: str = ""
    split: Literal["opt", "holdout"] = "opt"
    generated_from: list[str] = Field(default_factory=list)  # chunk ids
    prompt: str = ""  # prompt template name@sha that produced the case


class EvalSet(BaseModel):
    cases: list[EvalCase]
    generation_stats: dict[str, Any] = Field(default_factory=dict)


class Citation(BaseModel):
    doc: str
    chunk_id: str
    quote: str
    page: int | None = None
    row: int | None = None
    verified: bool = False


class RetrievedRef(BaseModel):
    chunk_id: str
    doc: str
    score: float
    vector_similarity: float


class ToolCall(BaseModel):
    tool: str
    args: dict[str, Any]
    result: Any = None
    error: str | None = None


class AgentResponse(BaseModel):
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    refused: bool = False
    refusal_reason: str | None = None
    needs_clarification: bool = False
    clarification_question: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    retrieved: list[RetrievedRef] = Field(default_factory=list)
    dropped_citations: int = 0
    gate: str = ""  # why the runner short-circuited (e.g. "no_evidence"), if it did
    contract_repairs: list[str] = Field(default_factory=list)  # deterministic output normalisations applied
    latency_ms: float = 0.0
    error: str | None = None


class JudgeVerdict(BaseModel):
    correctness: int = Field(ge=0, le=2)
    groundedness: int = Field(ge=0, le=2)
    completeness: int = Field(ge=0, le=2)
    unsupported_claims: list[str] = Field(default_factory=list)
    reasoning: str = ""

    @field_validator("correctness", "groundedness", "completeness", mode="before")
    @classmethod
    def clamp(cls, v: object) -> int:
        return max(0, min(2, int(round(float(v)))))  # type: ignore[arg-type]

    @field_validator("unsupported_claims", mode="before")
    @classmethod
    def claims(cls, v: object) -> object:
        if v is None:
            return []
        return [str(x) for x in v] if isinstance(v, list) else [str(v)]


class CaseResult(BaseModel):
    case_id: str
    category: Category
    split: str
    question: str
    expected_behavior: Behavior
    response: AgentResponse
    checks: dict[str, Any]
    score: float
    passed: bool
    failure_category: FailureCategory | None = None
    failure_reason: str = ""


class Scorecard(BaseModel):
    iteration: int
    agent_version: int
    n_cases: int
    pass_rate: float
    mean_score: float
    opt_pass_rate: float
    holdout_pass_rate: float
    metrics: dict[str, float]
    by_category: dict[str, dict[str, float]]
    failure_counts: dict[str, int]
    judge_audit: dict[str, Any] = Field(default_factory=dict)


class EvalRun(BaseModel):
    iteration: int
    agent_version: int
    results: list[CaseResult]
    scorecard: Scorecard
