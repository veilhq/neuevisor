"""Read-only view of the index for processes that must not load the model or write."""

import sqlite3
from pathlib import Path

from core.index.constants import DB_PATH
from core.index.ranking import RankingMixin
from core.index.retrieval import RetrievalMixin


class ReadOnlyIndex(RetrievalMixin, RankingMixin):
    """Keyword and exact-ID search over an existing index; never writes, never embeds."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = Path(db_path) if db_path else DB_PATH
        self._db: sqlite3.Connection | None = None

    @property
    def available(self) -> bool:
        return self.db_path.exists()

    @property
    def db(self) -> sqlite3.Connection:
        if self._db is None:
            uri = self.db_path.resolve().as_uri() + "?mode=ro"
            db = sqlite3.connect(uri, uri=True, check_same_thread=False)
            db.execute("PRAGMA busy_timeout=5000")
            self._db = db
        return self._db

    def close(self):
        if self._db is not None:
            self._db.close()
            self._db = None

    def is_empty(self) -> bool:
        try:
            return self.db.execute("SELECT 1 FROM chunks LIMIT 1").fetchone() is None
        except sqlite3.DatabaseError:
            return True

    def document_state(self, rel_path: str) -> dict | None:
        """Stored content hash and index time for one document, or None when it is not indexed."""
        if not self.available:
            return None
        try:
            row = self.db.execute("SELECT content_hash, indexed_at FROM doc_hashes WHERE path = ?",
                                  (rel_path,)).fetchone()
        except sqlite3.DatabaseError:
            return None
        return {"content_hash": row[0], "indexed_at": row[1]} if row else None

    def search(
        self,
        query: str,
        top_k: int = 5,
        tags: list[str] | None = None,
        doc_type: str | None = None,
        project: str | None = None,
        source_type: str | None = None,
    ) -> list[dict]:
        """Keyword search with exact work item IDs pinned first; one chunk per document."""
        if not query or not query.strip() or not self.available or self.is_empty():
            return []
        candidates = self._candidate_rowids(tags, doc_type, project, source_type)
        if candidates is not None and not candidates:
            return []
        pinned = self._exact_id_search(query, candidates)
        hits = self._keyword_search(query, max(top_k * 4, 20), candidates)
        pinned_set = set(pinned)
        ranked = [rid for rid, _ in hits if rid not in pinned_set]
        scores = dict(hits)
        lead = pinned[:top_k]
        ordered = lead + self._best_chunk_per_doc(ranked, set(lead))[: max(top_k - len(lead), 0)]
        for rid in lead:
            scores[rid] = 1.0
        return self._hydrate(ordered, fused_scores=scores, similarity={}, pinned=pinned_set)
