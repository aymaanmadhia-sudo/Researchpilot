"""Per-owner FAISS Vector Store + BM25 Hybrid Retrieval + Cross-Encoder Reranking."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

import numpy as np
from rank_bm25 import BM25Okapi

from backend.config import settings
from backend.database import db
from backend.services.ml_models import ml_registry

try:
    import faiss  # type: ignore
    HAS_FAISS = True
except Exception:
    faiss = None
    HAS_FAISS = False


def _safe_owner(owner_id: str) -> str:
    return "".join(c for c in owner_id if c.isalnum() or c in "-_") or "default"


class OwnerVectorStore:
    """Manages per-owner FAISS index and paper vector caches on disk."""

    def __init__(self, root_dir: Path):
        self.root_dir = root_dir

    def _index_path(self, owner_id: str) -> Path:
        return self.root_dir / f"{_safe_owner(owner_id)}.faiss"

    def _meta_path(self, owner_id: str) -> Path:
        return self.root_dir / f"{_safe_owner(owner_id)}_meta.json"

    def _paper_vecs_path(self, owner_id: str, paper_id: str) -> Path:
        return self.root_dir / f"{_safe_owner(owner_id)}_{paper_id}.npy"

    def add_paper_vectors(
        self, owner_id: str, paper_id: str, chunk_records: list[dict[str, Any]], vectors: np.ndarray
    ) -> list[int]:
        if len(chunk_records) == 0:
            return []
        np.save(self._paper_vecs_path(owner_id, paper_id), vectors.astype(np.float32))
        return self.rebuild_owner_index(owner_id, target_paper_id=paper_id)

    def remove_paper_vectors(self, owner_id: str, paper_id: str) -> None:
        p = self._paper_vecs_path(owner_id, paper_id)
        if p.exists():
            p.unlink()
        self.rebuild_owner_index(owner_id)

    def rebuild_owner_index(self, owner_id: str, target_paper_id: Optional[str] = None) -> list[int]:
        papers = db.list_papers(owner_id)
        all_vecs: list[np.ndarray] = []
        meta_entries: list[dict[str, Any]] = []
        target_ids: list[int] = []

        for p in papers:
            pid = p["id"]
            chunks = db.get_paper_chunks(pid, owner_id)
            if not chunks:
                continue
            vec_file = self._paper_vecs_path(owner_id, pid)
            if vec_file.exists():
                vecs = np.load(vec_file)
                if len(vecs) != len(chunks):
                    vecs = ml_registry.embed_texts([c["text"] for c in chunks])
                    np.save(vec_file, vecs)
            else:
                vecs = ml_registry.embed_texts([c["text"] for c in chunks])
                np.save(vec_file, vecs)

            start_idx = sum(len(v) for v in all_vecs)
            all_vecs.append(vecs.astype(np.float32))
            for offset, ch in enumerate(chunks):
                fid = start_idx + offset
                meta_entries.append(
                    {
                        "faiss_id": fid,
                        "chunk_id": ch["id"],
                        "paper_id": pid,
                        "page_number": ch["page_number"],
                        "section_name": ch["section_name"],
                    }
                )
                if target_paper_id and pid == target_paper_id:
                    target_ids.append(fid)

        meta_path = self._meta_path(owner_id)
        idx_path = self._index_path(owner_id)

        if not all_vecs:
            if idx_path.exists():
                idx_path.unlink()
            meta_path.write_text("[]", encoding="utf-8")
            return []

        stacked = np.vstack(all_vecs).astype(np.float32)
        if HAS_FAISS:
            index = faiss.IndexFlatIP(stacked.shape[1])
            index.add(stacked)
            faiss.write_index(index, str(idx_path))
        else:
            np.save(self.root_dir / f"{_safe_owner(owner_id)}_fallback.npy", stacked)

        meta_path.write_text(json.dumps(meta_entries), encoding="utf-8")
        return target_ids

    def search_dense(
        self, owner_id: str, query: str, paper_ids: Optional[list[str]] = None, top_k: int = 12
    ) -> list[dict[str, Any]]:
        meta_path = self._meta_path(owner_id)
        if not meta_path.exists():
            return []
        meta_entries: list[dict[str, Any]] = json.loads(meta_path.read_text(encoding="utf-8"))
        if not meta_entries:
            return []

        q_vec = ml_registry.embed_texts([query]).astype(np.float32)
        idx_path = self._index_path(owner_id)

        allowed = set(paper_ids) if paper_ids else None
        search_k = min(len(meta_entries), max(top_k * 4, 40))

        hits: list[tuple[int, float]] = []
        if HAS_FAISS and idx_path.exists():
            index = faiss.read_index(str(idx_path))
            scores, indices = index.search(q_vec, search_k)
            for idx, score in zip(indices[0], scores[0]):
                if idx >= 0 and idx < len(meta_entries):
                    hits.append((int(idx), float(score)))
        else:
            fb_path = self.root_dir / f"{_safe_owner(owner_id)}_fallback.npy"
            if not fb_path.exists():
                return []
            mat = np.load(fb_path)
            sims = mat @ q_vec[0]
            order = np.argsort(-sims)[:search_k]
            hits = [(int(i), float(sims[i])) for i in order]

        results: list[dict[str, Any]] = []
        for idx, score in hits:
            m = meta_entries[idx]
            if allowed is not None and m["paper_id"] not in allowed:
                continue
            results.append({**m, "dense_score": score})
            if len(results) >= top_k:
                break
        return results


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9@._-]+", text.lower())


def hybrid_retrieve_and_rerank(
    owner_id: str,
    paper_ids: list[str],
    query: str,
    dense_k: int = 12,
    bm25_k: int = 12,
    final_k: int = 5,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Hybrid FAISS + BM25 + RRF + Cross-Encoder Reranking."""
    chunks = db.get_chunks_for_papers(paper_ids, owner_id)
    if not chunks:
        return [], {"dense_hits": 0, "bm25_hits": 0, "fused_candidates": 0, "faiss_active": HAS_FAISS}

    chunk_by_id = {c["id"]: c for c in chunks}

    # 1. Dense retrieval (FAISS)
    dense_hits = vector_store.search_dense(owner_id, query, paper_ids=paper_ids, top_k=dense_k)

    # 2. Sparse lexical retrieval (BM25)
    tokenized_corpus = [_tokenize(c["text"]) for c in chunks]
    bm25 = BM25Okapi(tokenized_corpus)
    q_tokens = _tokenize(query)
    bm25_scores = bm25.get_scores(q_tokens) if q_tokens else np.zeros(len(chunks))
    bm25_order = np.argsort(-bm25_scores)[:bm25_k]
    bm25_hits = [
        {"chunk_id": chunks[int(i)]["id"], "bm25_score": float(bm25_scores[int(i)])}
        for i in bm25_order
        if bm25_scores[int(i)] > 0 or len(dense_hits) == 0
    ]

    # 3. Reciprocal Rank Fusion (RRF, k=60)
    rrf_scores: dict[str, float] = {}
    for rank, item in enumerate(dense_hits, start=1):
        cid = item["chunk_id"]
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (60.0 + rank)
    for rank, item in enumerate(bm25_hits, start=1):
        cid = item["chunk_id"]
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (60.0 + rank)

    fused_ids = sorted(rrf_scores.keys(), key=lambda cid: rrf_scores[cid], reverse=True)[:10]
    if not fused_ids:
        fused_ids = [c["id"] for c in chunks[:5]]

    candidates = [chunk_by_id[cid] for cid in fused_ids if cid in chunk_by_id]

    # 4. Cross-Encoder reranking
    rerank_scores = ml_registry.rerank(query, [c["text"] for c in candidates])
    enriched = []
    for c, r_score in zip(candidates, rerank_scores):
        enriched.append(
            {
                **c,
                "retrieval_score": round(rrf_scores.get(c["id"], 0.0), 5),
                "rerank_score": round(float(r_score), 4),
            }
        )
    enriched.sort(key=lambda x: x["rerank_score"], reverse=True)

    stats = {
        "dense_hits": len(dense_hits),
        "bm25_hits": len(bm25_hits),
        "fused_candidates": len(candidates),
        "final_selected": min(final_k, len(enriched)),
        "faiss_active": HAS_FAISS,
        "models": dict(ml_registry.status),
    }
    return enriched[:final_k], stats


vector_store = OwnerVectorStore(settings.faiss_dir)
