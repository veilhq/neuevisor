"""Rank fusion, MMR diversification and FTS query building."""

import json
import math
import re
from core.index.constants import (
    MMR_LAMBDA, RERANK_CONFIDENCE_FLOOR, RRF_K, SIMILARITY_CONFIDENCE_FLOOR,
)


class RankingMixin:
    """RankingMixin."""

    def _best_chunk_per_doc(self, rowids: list[int], skip: set[int]) -> list[int]:
        """First (best-ranked) chunk of each document, skipping documents already led."""
        all_ids = list(rowids) + list(skip)
        if not all_ids:
            return []
        placeholders = ",".join("?" * len(all_ids))
        path_by_id = dict(self.db.execute(
            f"SELECT id, path FROM chunks WHERE id IN ({placeholders})", tuple(all_ids),
        ).fetchall())
        seen = {path_by_id.get(rid) for rid in skip}
        out = []
        for rid in rowids:
            path = path_by_id.get(rid)
            if path in seen:
                continue
            seen.add(path)
            out.append(rid)
        return out

    def _hydrate(
        self,
        rowids: list[int],
        fused_scores: dict[int, float],
        similarity: dict[int, float],
        rerank: dict[int, float] | None = None,
        pinned: set[int] | None = None,
    ) -> list[dict]:
        if not rowids:
            return []
        rerank = rerank or {}
        pinned = pinned or set()
        placeholders = ",".join("?" * len(rowids))
        rows = self.db.execute(
            f"""
            SELECT id, path, title, section, content, doc_type, source_type,
                   project, status, tags, updated, token_count
            FROM chunks WHERE id IN ({placeholders})
            """,
            tuple(rowids),
        ).fetchall()

        by_id = {}
        for r in rows:
            matched = "vector" if r[0] in similarity else "keyword"
            if r[0] in pinned:
                confident, matched = True, "id"
            elif rerank:
                confident = rerank.get(r[0], 0.0) >= RERANK_CONFIDENCE_FLOOR
            else:
                confident = similarity.get(r[0], 0.0) >= SIMILARITY_CONFIDENCE_FLOOR
            by_id[r[0]] = {
                "chunk_id": r[0],
                "path": r[1],
                "title": r[2],
                "section": r[3],
                "content": r[4],
                "doc_type": r[5],
                "source_type": r[6],
                "project": r[7],
                "status": r[8],
                "tags": json.loads(r[9]) if r[9] else [],
                "updated": r[10],
                "token_count": r[11],
                "similarity": round(similarity.get(r[0], 0.0), 4),
                "score": round(fused_scores.get(r[0], 0.0), 6),
                "matched_by": matched,
                "rerank_score": round(rerank[r[0]], 4) if r[0] in rerank else None,
                "confidence": "high" if confident else "low",
                "below_floor": not confident,
            }

        return [by_id[rid] for rid in rowids if rid in by_id]

    def _mmr_rerank(
        self, rowids: list[int], similarity: dict[int, float], top_k: int,
    ) -> list[int]:
        """Greedy MMR selection to keep the result set diverse.

        Without this, a concept documented in three places consumes three of
        five result slots with near-identical text.
        """
        if len(rowids) <= 1:
            return rowids[:top_k]

        embeddings = self._fetch_embeddings(rowids)
        if not embeddings:
            return rowids[:top_k]

        # Rank position stands in for query relevance when a row has neither a
        # rerank score nor a cosine similarity (reranker unavailable).
        fallback = {rid: 1.0 / (i + 1) for i, rid in enumerate(rowids)}

        selected: list[int] = []
        remaining = [r for r in rowids if r in embeddings]

        while remaining and len(selected) < top_k:
            best_id = None
            best_score = -math.inf
            for rid in remaining:
                relevance = similarity.get(rid, fallback[rid])
                if selected:
                    redundancy = max(
                        _cosine(embeddings[rid], embeddings[s]) for s in selected
                    )
                else:
                    redundancy = 0.0
                score = MMR_LAMBDA * relevance - (1.0 - MMR_LAMBDA) * redundancy
                if score > best_score:
                    best_score = score
                    best_id = rid

            selected.append(best_id)
            remaining.remove(best_id)

        # Any rows without embeddings fall in behind, preserving fused order.
        for rid in rowids:
            if len(selected) >= top_k:
                break
            if rid not in selected:
                selected.append(rid)

        return selected[:top_k]


# ---------------------------------------------------------------------------
# Ranking primitives
# ---------------------------------------------------------------------------

def _cosine(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def _reciprocal_rank_fusion(
    rankings: list[list[tuple[int, float]]], k: int = RRF_K
) -> list[tuple[int, float]]:
    """Fuse ranked lists by reciprocal rank.

    Scale-free by construction, which is why it beats trying to normalize
    cosine similarity and BM25 onto a shared scale.
    """
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, (rowid, _score) in enumerate(ranking):
            scores[rowid] = scores.get(rowid, 0.0) + 1.0 / (k + rank + 1)
    fused = sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
    return fused


_FTS_SAFE_RE = re.compile(r"[^0-9A-Za-z_\-]+")


# In an OR-joined FTS query, stopwords match nearly every row and flatten the
# bm25 ranking. Dropping them lets the content words carry the score.
_FTS_STOPWORDS = frozenset(
    """
    a an and are as at be been but by can did do does for from had has have how
    i if in into is it its of on or our so than that the their them then there
    these they this to was were what when where which who why will with would you
    your
    """.split()
)


def _to_fts_query(query: str) -> str:
    """Convert free text into a safe FTS5 OR-expression.

    FTS5 treats characters like `"`, `*`, `:`, `(`, `-` as syntax, so each token
    is quoted individually rather than passing user text through as an
    expression. Stopwords are dropped; if a query is nothing but stopwords the
    keyword arm returns nothing and the vector arm carries the search.
    """
    tokens = [t for t in _FTS_SAFE_RE.split(query) if len(t) > 1]
    meaningful = [t for t in tokens if t.lower() not in _FTS_STOPWORDS]
    chosen = meaningful or tokens
    if not chosen:
        return ""
    return " OR ".join(f'"{t}"' for t in chosen)
