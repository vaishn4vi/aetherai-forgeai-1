"""Deterministic document loaders: PDF (per page), CSV (per row) and plain text / markdown."""
from __future__ import annotations

import csv
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader

from aether.schemas.documents import DocumentInventory, DocumentSummary
from aether.textutil import content_tokens

log = logging.getLogger(__name__)
SUPPORTED = {".pdf": "pdf", ".csv": "csv", ".txt": "text", ".md": "text"}
_HEADING = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?[A-Z][A-Za-z0-9 &/,()'-]{2,70}$")


@dataclass
class LoadedDocument:
    name: str
    path: Path
    doc_type: str
    pages: list[str] = field(default_factory=list)  # pdf/text: one entry per page
    rows: list[dict[str, str]] = field(default_factory=list)  # csv
    columns: list[str] = field(default_factory=list)


class IngestionError(RuntimeError):
    pass


def looks_like_heading(line: str) -> bool:
    line = line.strip()
    if re.match(r"^#{1,4}\s+\S", line):  # markdown heading
        return True
    if not line or len(line) > 80 or line.endswith((".", ",", ";", ":")):
        return False
    words = line.split()
    if not _HEADING.match(line) or len(words) > 10:
        return False
    if re.match(r"^\d+(?:\.\d+)*\.?\s+[A-Z]", line):  # "2. Earned Leave"
        return True
    alpha = [w for w in words if w[0].isalpha() and w.lower() not in {"and", "of", "the", "for", "to", "a", "in"}]
    # title-case or upper-case lines of 2+ words; single tokens (table cells, part numbers) are not headings
    return len(words) >= 2 and bool(alpha) and all(w[0].isupper() for w in alpha) and not any(c.isdigit() for c in line)


def load_document(path: Path) -> LoadedDocument:
    kind = SUPPORTED.get(path.suffix.lower())
    if kind is None:
        raise IngestionError(f"Unsupported file type: {path.name}")
    doc = LoadedDocument(name=path.name, path=path, doc_type=kind)
    try:
        if kind == "pdf":
            reader = PdfReader(str(path))
            doc.pages = [(p.extract_text() or "") for p in reader.pages]
            if not any(t.strip() for t in doc.pages):
                raise IngestionError(f"{path.name}: no extractable text (scanned PDF? OCR is not supported)")
        elif kind == "csv":
            with path.open(newline="", encoding="utf-8-sig") as f:
                reader_ = csv.DictReader(f)
                doc.columns = [c.strip() for c in (reader_.fieldnames or [])]
                doc.rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in reader_]
            if not doc.rows:
                raise IngestionError(f"{path.name}: CSV has no rows")
        else:
            doc.pages = [path.read_text(encoding="utf-8", errors="replace")]
    except IngestionError:
        raise
    except Exception as e:  # corrupt files must not crash the factory silently
        raise IngestionError(f"{path.name}: failed to load ({e})") from e
    return doc


def load_folder(folder: Path) -> tuple[list[LoadedDocument], list[str]]:
    if not folder.is_dir():
        raise IngestionError(f"Document folder not found: {folder}")
    docs, warnings = [], []
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or p.name.startswith("."):
            continue
        if p.suffix.lower() not in SUPPORTED:
            warnings.append(f"Skipped unsupported file {p.name}")
            continue
        try:
            docs.append(load_document(p))
        except IngestionError as e:
            warnings.append(str(e))
            log.warning("%s", e)
    if not docs:
        raise IngestionError(f"No loadable documents in {folder}")
    return docs, warnings


def summarize(doc: LoadedDocument, n_chunks: int) -> DocumentSummary:
    if doc.doc_type == "csv":
        text = " ".join(" ".join(r.values()) for r in doc.rows)
        headings: list[str] = []
    else:
        text = "\n".join(doc.pages)
        headings = [l.strip().lstrip("#").strip() for l in text.splitlines() if looks_like_heading(l)][:20]
    terms = [t for t, _ in Counter(t for t in content_tokens(text) if not t.isdigit()).most_common(20)]
    return DocumentSummary(
        name=doc.name, doc_type=doc.doc_type,  # type: ignore[arg-type]
        pages=len(doc.pages) if doc.doc_type == "pdf" else None,
        rows=len(doc.rows) if doc.doc_type == "csv" else None,
        columns=doc.columns, n_chunks=n_chunks, headings=headings, key_terms=terms, chars=len(text),
    )


def build_inventory(folder: Path, docs: list[LoadedDocument], chunk_counts: dict[str, int],
                    warnings: list[str]) -> DocumentInventory:
    summaries = [summarize(d, chunk_counts.get(d.name, 0)) for d in docs]
    return DocumentInventory(folder=str(folder), documents=summaries,
                             total_chunks=sum(chunk_counts.values()), warnings=warnings)
