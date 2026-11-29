"""Vector index (ChromaDB) + BM25 keyword index with optional hybrid fusion.

An index is identified by (document contents, chunk_size, chunk_overlap, embedder). It is rebuilt
automatically when any of these change – e.g. when the optimizer changes chunk size – and cached
under INDEX_DIR otherwise. Indexes are derived data and are not committed.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import numpy as np

from aether.config import get_settings
from aether.ingestion.chunker import chunk_document
from aether.ingestion.loaders import LoadedDocument, build_inventory, load_folder
from aether.schemas.documents import Chunk, DocumentInventory
from aether.textutil import content_tokens, tokens

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------- embedders
class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> np.ndarray: ...


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer  # heavy import, done lazily

        self.model = SentenceTransformer(model_name)
        self.name = f"st:{model_name}"

    def embed(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.model.encode(texts, normalize_embeddings=True, batch_size=32,
                                            show_progress_bar=False), dtype=np.float32)


class HashingEmbedder:
    """Deterministic, offline embedder (word + character n-gram feature hashing, TF weighting).
    Used for tests/CI and as an explicit fallback; quality is lower than a neural embedder and the
    final report says so whenever it is used."""

    name = "hashing:v1"

    def __init__(self, dim: int = 1024) -> None:
        self.dim = dim

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        toks = content_tokens(text)
        feats = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]
        for t in toks:
            w = f"#{t}#"
            feats += [w[i:i + 4] for i in range(max(1, len(w) - 3))]
        for f in feats:
            h = int(hashlib.md5(f.encode()).hexdigest(), 16)
            v[h % self.dim] += 1.0 if (h >> 64) & 1 else -1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def embed(self, texts: list[str]) -> np.ndarray:
        return np.stack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.dim), np.float32)


@lru_cache(maxsize=4)
def get_embedder(backend: str, model_name: str) -> Embedder:
    if backend == "hashing":
        return HashingEmbedder()
    return SentenceTransformerEmbedder(model_name)


# ---------------------------------------------------------------------------- BM25
class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.docs, self.k1, self.b = docs, k1, b
        self.avgdl = sum(map(len, docs)) / max(1, len(docs))
        df: Counter[str] = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in docs]

    def scores(self, query: list[str]) -> np.ndarray:
        out = np.zeros(len(self.docs), dtype=np.float32)
        for i, (tf, d) in enumerate(zip(self.tf, self.docs)):
            dl = len(d)
            for q in query:
                if q in tf:
                    f = tf[q]
                    out[i] += self.idf[q] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
        return out


# ---------------------------------------------------------------------------- index
class SearchHit:
    __slots__ = ("chunk", "score", "vector_similarity", "bm25")

    def __init__(self, chunk: Chunk, score: float, vector_similarity: float, bm25: float) -> None:
        self.chunk, self.score, self.vector_similarity, self.bm25 = chunk, score, vector_similarity, bm25


def _docs_fingerprint(folder: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            h.update(p.name.encode())
            h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()[:16]


class DocumentIndex:
    def __init__(self, docs: list[LoadedDocument], chunks: list[Chunk], embedder: Embedder,
                 inventory: DocumentInventory, store_dir: Path) -> None:
        self.docs, self.chunks, self.embedder, self.inventory = docs, chunks, embedder, inventory
        self.by_id = {c.chunk_id: c for c in chunks}
        self.bm25 = BM25([tokens(c.text) for c in chunks])
        self.store_dir = store_dir
        self._collection = self._open_chroma(store_dir)

    # Chroma is the persistent vector store; embeddings are computed by our embedder so the
    # retrieval model is explicit and configurable instead of Chroma's implicit default.
    def _open_chroma(self, store_dir: Path):  # type: ignore[no-untyped-def]
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        client = chromadb.PersistentClient(path=str(store_dir / "chroma"),
                                           settings=ChromaSettings(anonymized_telemetry=False))
        col = client.get_or_create_collection("chunks", metadata={"hnsw:space": "cosine"})
        if col.count() != len(self.chunks):
            if col.count():
                client.delete_collection("chunks")
                col = client.get_or_create_collection("chunks", metadata={"hnsw:space": "cosine"})
            for i in range(0, len(self.chunks), 128):
                batch = self.chunks[i:i + 128]
                col.add(ids=[c.chunk_id for c in batch],
                        embeddings=self.embedder.embed([c.text for c in batch]).tolist(),
                        documents=[c.text for c in batch],
                        metadatas=[{"doc": c.doc, "page": c.page or -1, "row": c.row or -1,
                                    "section": c.section or ""} for c in batch])
        return col

    @classmethod
    def build(cls, folder: Path, chunk_size: int, overlap: int, backend: str | None = None,
              model_name: str | None = None) -> "DocumentIndex":
        s = get_settings()
        backend = backend or s.embedding_backend
        model_name = model_name or s.embedding_model
        try:
            embedder = get_embedder(backend, model_name)
        except Exception as e:  # model not downloadable / package missing
            raise RuntimeError(
                f"Could not load embedding backend '{backend}' ({e}). Install sentence-transformers "
                f"and make sure the model can be downloaded, or set EMBEDDING_BACKEND=hashing.") from e
        docs, warnings = load_folder(folder)
        chunks: list[Chunk] = []
        counts: dict[str, int] = {}
        for d in docs:
            cs = chunk_document(d, chunk_size, overlap)
            counts[d.name] = len(cs)
            chunks.extend(cs)
        seen: set[str] = set()  # guarantee unique ids
        for c in chunks:
            while c.chunk_id in seen:
                c.chunk_id += "x"
            seen.add(c.chunk_id)
        key = hashlib.sha1(f"{_docs_fingerprint(folder)}|{chunk_size}|{overlap}|{embedder.name}".encode()).hexdigest()[:16]
        store = Path(s.index_dir) / key
        store.mkdir(parents=True, exist_ok=True)
        (store / "chunks.json").write_text(json.dumps([c.model_dump() for c in chunks]), encoding="utf-8")
        inv = build_inventory(folder, docs, counts, warnings)
        log.info("Index %s: %d docs, %d chunks (%s)", key, len(docs), len(chunks), embedder.name)
        return cls(docs, chunks, embedder, inv, store)

    def search(self, query: str, top_k: int, mode: str = "vector") -> list[SearchHit]:
        n = len(self.chunks)
        if n == 0:
            return []
        k = min(n, max(top_k * 3, 10))
        q = self.embedder.embed([query])[0].tolist()
        res = self._collection.query(query_embeddings=[q], n_results=k)
        vec = {cid: 1.0 - float(d) for cid, d in zip(res["ids"][0], res["distances"][0])}
        bm = self.bm25.scores(tokens(query))
        bm_max = float(bm.max()) if bm.size and bm.max() > 0 else 1.0
        bm_norm = {c.chunk_id: float(bm[i]) / bm_max for i, c in enumerate(self.chunks)}
        if mode == "hybrid":  # reciprocal-rank fusion of the two rankings
            vec_rank = {cid: r for r, cid in enumerate(sorted(vec, key=vec.get, reverse=True))}  # type: ignore[arg-type]
            bm_order = np.argsort(-bm)[:k]
            bm_rank = {self.chunks[i].chunk_id: r for r, i in enumerate(bm_order) if bm[i] > 0}
            cand = set(vec_rank) | set(bm_rank)
            fused = {c: 1 / (60 + vec_rank.get(c, 1000)) + 1 / (60 + bm_rank.get(c, 1000)) for c in cand}
            order = sorted(fused, key=fused.get, reverse=True)[:top_k]  # type: ignore[arg-type]
            missing = [c for c in order if c not in vec]
            if missing:  # exact similarity for keyword-only hits
                emb = self.embedder.embed([self.by_id[c].text for c in missing])
                for c, e in zip(missing, emb):
                    vec[c] = float(np.dot(e, np.asarray(q)))
            return [SearchHit(self.by_id[c], fused[c], vec[c], bm_norm[c]) for c in order]
        order = sorted(vec, key=vec.get, reverse=True)[:top_k]  # type: ignore[arg-type]
        return [SearchHit(self.by_id[c], vec[c], vec[c], bm_norm[c]) for c in order]


_INDEX_CACHE: dict[tuple, DocumentIndex] = {}


def get_index(folder: Path, chunk_size: int, overlap: int, backend: str | None = None,
              model_name: str | None = None) -> DocumentIndex:
    s = get_settings()
    key = (str(folder.resolve()), _docs_fingerprint(folder), chunk_size, overlap,
           backend or s.embedding_backend, model_name or s.embedding_model)
    if key not in _INDEX_CACHE:
        _INDEX_CACHE[key] = DocumentIndex.build(folder, chunk_size, overlap, backend, model_name)
    return _INDEX_CACHE[key]
