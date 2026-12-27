"""Hybrid Workspace-Scoped Knowledge Retriever (lightweight, no FAISS).

Combines persisted dense chunk embeddings (stored as BLOBs in SQLite) with
keyword entity search and relational graph traversal, keeping strict workspace
isolation.

Chunk embeddings are generated once per chunk (via the configured embedding
service, OpenAI-backed with an offline fallback) and persisted in the
``chunk_embeddings`` table. Only the query is embedded per request; previously
embedded chunks are never re-embedded.
"""
import logging
from typing import Any, Dict, List, Optional

import numpy as np

from app.knowledge.repository import KnowledgeRepository
from app.models.embeddings import _hash_embedding

LOCAL_RETRIEVAL_MODE = "LOCAL_HASH_V1"


class LocalHashModel:
    def get_model_name(self) -> str:
        return LOCAL_RETRIEVAL_MODE

    def encode(self, texts, **_kwargs):
        return _hash_embedding(texts)

logger = logging.getLogger("trustlens.knowledge.retriever")


class HybridKnowledgeRetriever:
    """
    Combines dense semantic vector retrieval, keyword entity search,
    and relational graph traversal with strict workspace isolation.
    """

    def __init__(self, repo: Optional[KnowledgeRepository] = None):
        self.repo = repo or KnowledgeRepository()
        self._model = None

    def _get_model(self):
        if self._model is None:
            self._model = LocalHashModel()
        return self._model

    def _ensure_chunk_embeddings(self, workspace_id: str, chunks: List[Dict[str, Any]], expected_dim: int) -> np.ndarray:
        """Return the embedding matrix (chunk order) for the given chunks.

        Missing, nonlocal, dimension-mismatched or nonfinite vectors are
        recomputed by the local algorithm and persisted with its exact tag.
        """
        stored = self.repo.get_chunk_embeddings(workspace_id, [c["id"] for c in chunks])
        vectors: Dict[str, np.ndarray] = {}
        pending: List[Dict[str, Any]] = []

        for chunk in chunks:
            chunk_id = chunk["id"]
            if chunk_id in stored:
                vec, model_name = stored[chunk_id]
                vec = np.asarray(vec, dtype=np.float32).ravel()
                if model_name == LOCAL_RETRIEVAL_MODE and vec.shape[0] == expected_dim and np.isfinite(vec).all():
                    vectors[chunk_id] = vec
                    continue
                logger.info(
                    "Chunk '%s' has stale embedding (dim=%d, expected=%d); re-embedding.",
                    chunk_id, vec.shape[0], expected_dim,
                )
            pending.append(chunk)

        if pending:
            model = self._get_model()
            texts = [p.get("text", "") for p in pending]
            new_vectors = model.encode(texts, normalize_embeddings=True).astype(np.float32)
            model_name = model.get_model_name()
            for chunk, vec in zip(pending, new_vectors):
                vec32 = np.asarray(vec, dtype=np.float32).ravel()
                if vec32.shape[0] != expected_dim:
                    # Unexpected model drift must not masquerade as compatible.
                    raise ValueError("Unexpected local embedding dimension")
                self.repo.set_chunk_embedding(
                    workspace_id,
                    chunk["id"],
                    vec32.tobytes(),
                    int(vec32.shape[0]),
                    model_name,
                )
                vectors[chunk["id"]] = vec32
            logger.info(
                "Embedded and persisted %d new chunk vector(s) using '%s'.",
                len(pending),
                model_name,
            )

        matrix = np.vstack([vectors[c["id"]] for c in chunks])
        return matrix.astype(np.float32)

    def prepare_snapshot(self, workspace_id: str):
        """Read one bounded workspace candidate snapshot per request.

        The repository bounds ready chunks to 500 and joins just the metadata
        used for citations in the same read. We freeze text and local vectors
        for multiple search variants. This is not proof of current state.
        """
        chunks = self.repo.get_retrieval_candidates(workspace_id)
        docs = {c["document_id"]: {"title": c["document_title"],
                                  "filename": c["filename"],
                                  "authority_level": c["authority_level"],
                                  "content_hash": c["content_hash"]}
                for c in chunks}
        if not chunks:
            return ([], np.empty((0, 0), dtype=np.float32), {})
        expected_dim = self._get_model().encode([""], normalize_embeddings=True).shape[1]
        matrix = self._ensure_chunk_embeddings(workspace_id, chunks, expected_dim)
        return (chunks, matrix, docs)

    def retrieve_snapshot(
        self, snapshot, query: str, k: int = 5,
        apply_authority_weighting: bool = True,
    ) -> List[Dict[str, Any]]:
        """Rank a previously prepared, request-local workspace snapshot."""
        chunks, chunk_embs, docs_map = snapshot
        if not chunks:
            return []
        # Query embedding is local feature hashing; cached/permitted document
        # vectors were computed once when preparing the request snapshot.
        model = self._get_model()
        query_emb = model.encode([query], normalize_embeddings=True)[0].astype(np.float32)
        sim_scores = np.dot(chunk_embs, query_emb)
        query_terms = set(query.lower().split())
        scored_chunks = []
        for idx, chunk in enumerate(chunks):
            base_score = float(sim_scores[idx])
            doc = docs_map.get(chunk["document_id"], {})
            authority = doc.get("authority_level", "MEDIUM")
            chunk_lower = chunk["text"].lower()
            overlap = sum(1 for term in query_terms if len(term) > 3 and term in chunk_lower)
            final_score = base_score + min(0.15, overlap * 0.03)
            if apply_authority_weighting:
                if authority in {"HIGH", "OFFICIAL"}:
                    final_score *= 1.15
                elif authority == "LOW":
                    final_score *= 0.85
            scored_chunks.append({
                "chunk_id": chunk["id"],
                "document_id": chunk["document_id"],
                "document_title": doc.get("title", "Untitled"),
                "filename": doc.get("filename", ""),
                "authority_level": authority,
                "document_sha256": doc.get("content_hash"),
                "text": chunk["text"],
                "location_info": chunk.get("location_info", ""),
                "score": round(final_score, 4)
            })
        scored_chunks.sort(key=lambda x: x["score"], reverse=True)
        return scored_chunks[:k]

    def retrieve(
        self, workspace_id: str, query: str, k: int = 5,
        apply_authority_weighting: bool = True,
    ) -> List[Dict[str, Any]]:
        """Compatibility entrypoint: one owner-scoped local search."""
        return self.retrieve_snapshot(self.prepare_snapshot(workspace_id), query, k,
                                      apply_authority_weighting)

    def retrieve_entity_context(self, workspace_id: str, query: str) -> List[Dict[str, Any]]:
        """Finds entities mentioned in the query and returns their graph connections."""
        entities = self.repo.get_entities(workspace_id)
        matched_entities = []
        query_lower = query.lower()

        for ent in entities:
            if ent["normalized_name"] in query_lower or any(alias.lower() in query_lower for alias in ent.get("aliases", [])):
                matched_entities.append(ent)

        return matched_entities
