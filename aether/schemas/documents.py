from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Chunk(BaseModel):
    chunk_id: str
    doc: str  # file name, used as the citation source
    text: str
    doc_type: Literal["pdf", "csv", "text"]
    page: int | None = None
    row: int | None = None
    section: str | None = None


class DocumentSummary(BaseModel):
    name: str
    doc_type: Literal["pdf", "csv", "text"]
    pages: int | None = None
    rows: int | None = None
    columns: list[str] = Field(default_factory=list)
    n_chunks: int = 0
    headings: list[str] = Field(default_factory=list)
    key_terms: list[str] = Field(default_factory=list)
    chars: int = 0


class DocumentInventory(BaseModel):
    folder: str
    documents: list[DocumentSummary]
    total_chunks: int
    warnings: list[str] = Field(default_factory=list)

    def as_prompt_text(self) -> str:
        lines = []
        for d in self.documents:
            meta = f"{d.doc_type}, {d.pages} pages" if d.pages else f"{d.doc_type}, {d.rows} rows"
            lines.append(f"- {d.name} ({meta})")
            if d.columns:
                lines.append(f"  columns: {', '.join(d.columns)}")
            if d.headings:
                lines.append(f"  headings: {'; '.join(d.headings[:12])}")
            if d.key_terms:
                lines.append(f"  key terms: {', '.join(d.key_terms[:15])}")
        return "\n".join(lines)
