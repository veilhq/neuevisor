"""Candidate retrieval: vector, keyword and exact ID."""

import math
import sqlite3
import struct
from datetime import datetime
from core.index.constants import FTS_BM25_WEIGHTS, RECENCY_BOOST, RECENCY_HALFLIFE_DAYS, _WORK_ID_QUERY_RE
from core.index.embedding import _serialize_f32
from core.index.ranking import _sigmoid, _to_fts_query
from core.index.constants import logger


class RetrievalMixin:
    """RetrievalMixin."""

    def _candidate_rowids(
        self,
        tags: list[str] | None,
        doc_type: str | None,
        project: str | None,
        source_type: str | None,
    ) -> list[int] | None:
        """Rowids matching the metadata filters, or None when unfiltered.

        Pre-filtering matters: sqlite-vec resolves KNN before any join, so
        filtering after the fact can silently return fewer than k results.
        """
        clauses = []
        params: list = []

        if doc_type:
            clauses.append("doc_type = ?")
            params.append(doc_type)
        if project:
            clauses.append("project = ?")
            params.append(project)
        if source_type:
            clauses.append("source_type = ?")
            params.append(source_type)
        if tags:
            for tag in tags:
                clauses.append(
                    "EXISTS (SELECT 1 FROM json_each(chunks.tags) WHERE json_each.value = ?)"
                )
                params.append(tag.lower())

        if not clauses:
            return None

        sql = f"SELECT id FROM chunks WHERE {' AND '.join(clauses)}"
        return [r[0] for r in self.db.execute(sql, params).fetchall()]

    def _vector_search(
        self, query: str, k: int, candidates: list[int] | None
    ) -> list[tuple[int, float]]:
        vector = list(self.model.query_embed([query]))[0]
        blob = _serialize_f32(vector)

        if candidates is None:
            sql = (
                "SELECT rowid, distance FROM vec_chunks "
                "WHERE embedding MATCH ? AND k = ? ORDER BY distance"
            )
            rows = self.db.execute(sql, (blob, k)).fetchall()
        else:
            if not candidates:
                return []
            placeholders = ",".join("?" * len(candidates))
            sql = (
                f"SELECT rowid, distance FROM vec_chunks "
                f"WHERE embedding MATCH ? AND k = ? AND rowid IN ({placeholders}) "
                f"ORDER BY distance"
            )
            rows = self.db.execute(
                sql, (blob, min(k, len(candidates)), *candidates)
            ).fetchall()

        # Cosine distance on L2-normalized vectors -> similarity = 1 - distance.
        return [(rowid, 1.0 - dist) for rowid, dist in rows]

    def _keyword_search(
        self, query: str, k: int, candidates: list[int] | None
    ) -> list[tuple[int, float]]:
        fts_query = _to_fts_query(query)
        if not fts_query:
            return []

        weights = ", ".join(str(w) for w in FTS_BM25_WEIGHTS)
        sql = (
            f"SELECT rowid, bm25(fts_chunks, {weights}) AS score FROM fts_chunks "
            "WHERE fts_chunks MATCH ?"
        )
        params: list = [fts_query]
        if candidates is not None:
            if not candidates:
                return []
            placeholders = ",".join("?" * len(candidates))
            sql += f" AND rowid IN ({placeholders})"
            params.extend(candidates)
        sql += " ORDER BY score LIMIT ?"
        params.append(k)

        try:
            rows = self.db.execute(sql, params).fetchall()
        except sqlite3.OperationalError as exc:
            # Malformed FTS5 expression (unbalanced quotes, bare operators).
            logger.debug("fts query rejected (%s): %r", exc, fts_query)
            return []

        # bm25() returns negative values, more negative = better.
        return [(rowid, -score) for rowid, score in rows]

    def _exact_id_search(
        self, query: str, candidates: list[int] | None
    ) -> list[int]:
        """Chunk rowids of the document whose work item ID is the query (label allowed)."""
        m = _WORK_ID_QUERY_RE.match(query)
        if not m:
            return []
        try:
            rows = self.db.execute(
                "SELECT rowid FROM fts_chunks WHERE title MATCH ? ORDER BY rowid",
                (f'"{m.group(1)}"',),
            ).fetchall()
        except sqlite3.OperationalError:
            return []
        allowed = None if candidates is None else set(candidates)
        return [r[0] for r in rows if allowed is None or r[0] in allowed]

    def _rerank_scores(self, query: str, rowids: list[int]) -> dict[int, float]:
        """Cross-encoder relevance (0..1) per rowid; empty when unavailable."""
        if not rowids or self.reranker is None:
            return {}
        placeholders = ",".join("?" * len(rowids))
        rows = self.db.execute(
            f"SELECT id, title, section, content FROM chunks "
            f"WHERE id IN ({placeholders})",
            tuple(rowids),
        ).fetchall()
        ids = [r[0] for r in rows]
        docs = ["\n".join(p for p in (r[1], r[2], r[3]) if p) for r in rows]
        try:
            logits = list(self.reranker.rerank(query, docs))
        except Exception as exc:  # noqa: BLE001
            logger.warning("rerank failed, using fused order: %s", exc)
            return {}
        return {rid: _sigmoid(x) for rid, x in zip(ids, logits)}

    def _recency_multiplier(self, updated: str | None) -> float:
        if not updated:
            return 1.0
        try:
            when = datetime.fromisoformat(updated)
        except ValueError:
            return 1.0
        age_days = max(0.0, (datetime.now() - when).total_seconds() / 86400.0)
        decay = math.exp(-age_days / RECENCY_HALFLIFE_DAYS)
        return 1.0 + RECENCY_BOOST * decay

    def _fetch_updated(self, rowids: set[int]) -> dict[int, str | None]:
        if not rowids:
            return {}
        placeholders = ",".join("?" * len(rowids))
        rows = self.db.execute(
            f"SELECT id, updated FROM chunks WHERE id IN ({placeholders})",
            tuple(rowids),
        ).fetchall()
        return {rid: updated for rid, updated in rows}

    def _fetch_embeddings(self, rowids: list[int]) -> dict[int, list[float]]:
        if not rowids:
            return {}
        placeholders = ",".join("?" * len(rowids))
        rows = self.db.execute(
            f"SELECT rowid, embedding FROM vec_chunks WHERE rowid IN ({placeholders})",
            tuple(rowids),
        ).fetchall()
        out = {}
        for rowid, blob in rows:
            count = len(blob) // 4
            out[rowid] = list(struct.unpack(f"{count}f", blob))
        return out
