from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class ClarifyingQuestion(BaseModel):
    id: str = ""
    question: str
    why: str = ""
    default_assumption: str = ""


class IntakeQuestions(BaseModel):
    understood_intent: str = ""
    gaps: list[str] = Field(default_factory=list)
    questions: list[ClarifyingQuestion] = Field(default_factory=list)

    @field_validator("questions", mode="before")
    @classmethod
    def coerce_strings(cls, v: object) -> object:  # small models sometimes return plain strings
        if isinstance(v, list):
            return [{"question": q} if isinstance(q, str) else q for q in v]
        return v

    @field_validator("gaps", mode="before")
    @classmethod
    def coerce_gaps(cls, v: object) -> object:
        return [str(x) for x in v] if isinstance(v, list) else ([v] if isinstance(v, str) else v)

    @field_validator("questions")
    @classmethod
    def at_most_five(cls, v: list[ClarifyingQuestion]) -> list[ClarifyingQuestion]:
        return v[:5]  # hard cap required by the assignment


class ClarificationAnswer(BaseModel):
    question: str
    answer: str
    source: str = "user"  # "user" | "default_assumption"


class Requirements(BaseModel):
    agent_name: str
    scope: str
    audience: str
    tone: str
    must_answer_topics: list[str] = Field(min_length=1)
    must_refuse_topics: list[str] = Field(default_factory=list)
    supported_knowledge: list[str] = Field(default_factory=list)
    unsupported_knowledge: list[str] = Field(default_factory=list)
    required_tools: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    clarifications: list[ClarificationAnswer] = Field(default_factory=list)

    @field_validator("must_answer_topics", "must_refuse_topics", "supported_knowledge", "unsupported_knowledge",
                     "required_tools", "assumptions", mode="before")
    @classmethod
    def coerce_list(cls, v: object) -> object:
        if isinstance(v, str):
            return [x.strip() for x in v.split(",") if x.strip()]
        if isinstance(v, list):
            return [x if isinstance(x, str) else (x.get("topic") or x.get("name") or str(x)) if isinstance(x, dict)
                    else str(x) for x in v]
        return v

    @field_validator("agent_name", "scope", "audience", "tone", mode="before")
    @classmethod
    def coerce_text(cls, v: object) -> object:
        return ", ".join(map(str, v)) if isinstance(v, list) else v
