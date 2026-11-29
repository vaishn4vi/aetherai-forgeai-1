"""Metadata-aware chunking.

* PDF / text: paragraph-aware recursive splitting with overlap; each chunk keeps its page number
  and the nearest preceding section heading (which is also prefixed to the chunk text so the
  embedding knows what section it belongs to).
* CSV: one chunk per row, rendered as `column: value` pairs with the file name, so semantic
  search can find rows. Exact lookups go through the csv_lookup tool instead.
"""
from __future__ import annotations

import hashlib

from aether.ingestion.loaders import LoadedDocument, looks_like_heading
from aether.schemas.documents import Chunk


def _cid(doc: str, *parts: object) -> str:
    h = hashlib.sha1(("|".join([doc, *map(str, parts)])).encode()).hexdigest()[:10]
    return f"{doc.rsplit('.', 1)[0][:24]}-{h}"


def split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    paras = [p.strip() for p in text.replace("\r", "").split("\n\n") if p.strip()]
    if len(paras) <= 1:
        paras = [l.strip() for l in text.split("\n") if l.strip()]
    pieces: list[str] = []
    for p in paras:  # break over-long paragraphs on sentence boundaries, then hard-wrap
        if len(p) <= chunk_size:
            pieces.append(p)
            continue
        buf = ""
        for sent in p.replace("\n", " ").split(". "):
            s = sent if sent.endswith(".") else sent + "."
            if len(buf) + len(s) + 1 > chunk_size and buf:
                pieces.append(buf.strip())
                buf = ""
            while len(s) > chunk_size:
                pieces.append(s[:chunk_size])
                s = s[chunk_size - overlap:]
            buf += " " + s
        if buf.strip():
            pieces.append(buf.strip())
    chunks: list[str] = []
    cur = ""
    for piece in pieces:
        if cur and len(cur) + len(piece) + 1 > chunk_size:
            chunks.append(cur)
            tail = cur[-overlap:] if overlap else ""
            if tail and " " in tail:
                tail = tail[tail.index(" ") + 1:]
            cur = (tail + "\n" + piece).strip() if tail else piece
        else:
            cur = (cur + "\n" + piece).strip()
    if cur:
        chunks.append(cur)
    return chunks


def chunk_document(doc: LoadedDocument, chunk_size: int, overlap: int) -> list[Chunk]:
    out: list[Chunk] = []
    if doc.doc_type == "csv":
        for i, row in enumerate(doc.rows, start=1):
            body = "; ".join(f"{k}: {v}" for k, v in row.items() if v)
            out.append(Chunk(chunk_id=_cid(doc.name, "row", i), doc=doc.name, doc_type="csv", row=i,
                             text=f"[{doc.name} row {i}] {body}"))
        return out
    section: str | None = None
    for page_no, page in enumerate(doc.pages, start=1):
        # attach headings: walk lines, split into section blocks so chunks rarely straddle sections
        blocks: list[tuple[str | None, str]] = []
        buf: list[str] = []
        for line in page.splitlines():
            if looks_like_heading(line):
                if buf:
                    blocks.append((section, "\n".join(buf)))
                    buf = []
                section = line.strip()
            buf.append(line)
        if buf:
            blocks.append((section, "\n".join(buf)))
        for sec, block in blocks:
            for j, piece in enumerate(split_text(block, chunk_size, overlap)):
                if len(piece) < 25:
                    continue
                prefix = f"[{sec}] " if sec and not piece.startswith(sec) else ""
                out.append(Chunk(chunk_id=_cid(doc.name, page_no, sec, j, piece[:40]), doc=doc.name,
                                 doc_type=doc.doc_type,  # type: ignore[arg-type]
                                 page=page_no if doc.doc_type == "pdf" else None, section=sec,
                                 text=prefix + piece))
    return out
