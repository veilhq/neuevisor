"""The vector index engine and its process-wide instance."""

import sqlite3
import threading
from pathlib import Path
from core.index.chunking import ChunkingMixin
from core.index.constants import DB_PATH, MODEL_MAX_TOKENS, MODEL_NAME, RERANK_TOP_N
from core.index.embedding import EmbeddingMixin
from core.index.indexer import IndexerMixin
from core.index.maintenance import MaintenanceMixin
from core.index.ranking import RankingMixin, _reciprocal_rank_fusion
from core.index.retrieval import RetrievalMixin
from core.index.schema import SchemaMixin


class HyperspaceRAG(SchemaMixin, MaintenanceMixin, EmbeddingMixin, ChunkingMixin, IndexerMixin, RetrievalMixin, RankingMixin):
    """HyperspaceRAG."""

    def __init__(self, db_path: Path | None = None, model_name: str = MODEL_NAME):
        self.db_path = Path(db_path) if db_path else DB_PATH
        self.model_name = model_name
        self._model = None
        self._reranker = None
        self._reranker_failed = False
        self._tokenizer = None
        self._db: sqlite3.Connection | None = None
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._indexing = False
        # Running count of chunk-row deletions since the last VACUUM. Seeded
        # from rag_meta on first DB access and flushed back during compaction;
        # drives the VACUUM cadence (see VACUUM_DELETE_THRESHOLD).
        self._deletes_since_vacuum = 0
        # Chunk rows written or deleted since the last compaction. In-memory
        # only: losing it on restart just delays one cheap compaction.
        self._rows_since_compact = 0

    def search(
        self,
        query: str,
        top_k: int = 5,
        tags: list[str] | None = None,
        doc_type: str | None = None,
        project: str | None = None,
        source_type: str | None = None,
        recency_boost: bool = True,
        one_per_doc: bool = True,
    ) -> list[dict]:
        """Hybrid search: vector + keyword, RRF-fused, MMR-reranked.

        With one_per_doc, only a document's best chunk competes for a slot.
        """
        if not query or not query.strip():
            return []
        if self.is_empty():
            return []

        # Over-fetch so fusion and reranking have room to work.
        fetch_k = max(top_k * 4, 20)
        candidates = self._candidate_rowids(tags, doc_type, project, source_type)
        if candidates is not None and not candidates:
            return []

        # --- Dense retrieval ---
        vector_hits = self._vector_search(query, fetch_k, candidates)

        # --- Keyword retrieval ---
        keyword_hits = self._keyword_search(query, fetch_k, candidates)

        if not vector_hits and not keyword_hits:
            return []

        # --- RRF Fusion ---
        fused = _reciprocal_rank_fusion([vector_hits, keyword_hits])
        similarity = dict(vector_hits)

        if recency_boost:
            updated_by_id = self._fetch_updated({rid for rid, _ in fused})
            fused = [
                (rid, score * self._recency_multiplier(updated_by_id.get(rid)))
                for rid, score in fused
            ]
            fused.sort(key=lambda pair: pair[1], reverse=True)

        # --- Exact work item ID: that document's chunks lead the results ---
        pinned = self._exact_id_search(query, candidates)
        pinned_set = set(pinned)
        fused = [(rid, 1.0) for rid in pinned] + [
            pair for pair in fused if pair[0] not in pinned_set
        ]

        # --- Cross-encoder rerank of the top fused candidates ---
        pool = [rid for rid, _ in fused[:RERANK_TOP_N] if rid not in pinned_set]
        rerank = self._rerank_scores(query, pool)

        # --- MMR reranking ---
        relevance = dict(similarity)
        relevance.update(rerank)
        if rerank:
            pool_ids = [rid for rid in pool if rid in rerank]
            pool_ids.sort(key=lambda rid: rerank[rid], reverse=True)
        else:
            pool_ids = [rid for rid, _ in fused if rid not in pinned_set]
        lead = pinned[:top_k]
        if one_per_doc:
            pool_ids = self._best_chunk_per_doc(pool_ids, {*lead})
        ordered_ids = lead + self._mmr_rerank(pool_ids, relevance, top_k - len(lead))

        # --- Hydrate ---
        return self._hydrate(
            ordered_ids,
            fused_scores=dict(fused),
            similarity=similarity,
            rerank=rerank,
            pinned=pinned_set,
        )

    def stats(self) -> dict:
        db = self.db
        chunks = self.chunk_count()
        docs = db.execute("SELECT COUNT(*) FROM doc_hashes").fetchone()[0]
        by_type = dict(
            db.execute(
                "SELECT doc_type, COUNT(*) FROM chunks GROUP BY doc_type ORDER BY 2 DESC"
            ).fetchall()
        )
        token_stats = db.execute(
            "SELECT MIN(token_count), MAX(token_count), AVG(token_count) FROM chunks"
        ).fetchone()
        db_size = self.db_path.stat().st_size if self.db_path.exists() else 0
        return {
            "documents": docs,
            "chunks": chunks,
            "chunks_by_type": by_type,
            "tokens_min": token_stats[0],
            "tokens_max": token_stats[1],
            "tokens_avg": round(token_stats[2], 1) if token_stats[2] else None,
            "db_bytes": db_size,
            "db_path": str(self.db_path),
            "model": self.model_name,
            "model_max_tokens": MODEL_MAX_TOKENS,
        }


# ---------------------------------------------------------------------------
# Module singleton + watcher hooks
# ---------------------------------------------------------------------------

_rag: HyperspaceRAG | None = None


_rag_lock = threading.Lock()


def get_rag() -> HyperspaceRAG:
    """Return the process-wide RAG instance, constructing it on first call."""
    global _rag
    with _rag_lock:
        if _rag is None:
            _rag = HyperspaceRAG()
    return _rag
