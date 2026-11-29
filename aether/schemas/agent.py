from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class RetrievalConfig(BaseModel):
    chunk_size: int = Field(ge=200, le=4000)
    chunk_overlap: int = Field(ge=0, le=1000)
    top_k: int = Field(ge=1, le=20)
    similarity_threshold: float = Field(ge=0.0, le=1.0)
    mode: Literal["vector", "hybrid"] = "vector"
    embedding_backend: str = "sentence_transformers"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"


class ToolDecision(BaseModel):
    name: str
    selected: bool
    reason: str
    signals: list[str] = Field(default_factory=list)


class RefusalPolicy(BaseModel):
    must_refuse_topics: list[str] = Field(default_factory=list)
    unsupported_topics: list[str] = Field(default_factory=list)
    abstain_when_no_evidence: bool = True
    refusal_message: str = ("I can't answer that from the documents I have access to. "
                            "Please contact the responsible team for this topic.")


class CitationPolicy(BaseModel):
    required: bool = True
    min_citations: int = 1
    # strict: answers whose quotes cannot be verified verbatim in a retrieved chunk are withheld
    enforce_verified_quotes: bool = False
    format: str = "[doc_name, p.<page> | row <row>]"


class OutputContract(BaseModel):
    description: str = "Agent returns a JSON object; the runner validates it before showing it."
    json_schema: dict[str, Any] = Field(default_factory=lambda: {
        "answer": "string – the response shown to the user",
        "citations": [{"ref": "context id like C1", "quote": "verbatim sentence from that context"}],
        "refused": "boolean",
        "refusal_reason": "string | null",
        "needs_clarification": "boolean",
        "clarification_question": "string | null",
    })


class AgentDefinition(BaseModel):
    agent_id: str
    name: str
    version: int = 0
    created_at: str
    description: str
    audience: str
    tone: str
    system_prompt: str
    prompt_rules: list[str] = Field(default_factory=list)  # targeted additions by the optimizer
    retrieval: RetrievalConfig
    tools: list[str] = Field(default_factory=list)
    tool_decisions: list[ToolDecision] = Field(default_factory=list)
    output_contract: OutputContract = Field(default_factory=OutputContract)
    refusal_policy: RefusalPolicy = Field(default_factory=RefusalPolicy)
    citation_policy: CitationPolicy = Field(default_factory=CitationPolicy)
    source_docs_dir: str  # relative to repo root when possible
    source_docs: list[str] = Field(default_factory=list)
    model: str = ""
    max_tool_steps: int = 3
    changelog: list[dict[str, Any]] = Field(default_factory=list)

    def full_system_prompt(self) -> str:
        p = self.system_prompt.strip()
        if self.refusal_policy.must_refuse_topics or self.refusal_policy.unsupported_topics:
            topics = self.refusal_policy.must_refuse_topics + self.refusal_policy.unsupported_topics
            p += "\n\nYou MUST refuse questions about: " + "; ".join(dict.fromkeys(topics)) + "."
        if self.prompt_rules:
            p += "\n\nAdditional rules:\n" + "\n".join(f"- {r}" for r in self.prompt_rules)
        return p
