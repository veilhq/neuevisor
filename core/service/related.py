"""Related documents: nearest stored chunk vectors, or shared title and tag words as a fallback."""

import math
import re
import struct

from core.index.constants import logger

CANDIDATE_CHUNKS = 60
WORD = re.compile(r"[a-z0-9]{3,}")


def _unpack(blob: bytes) -> list[float]:
    return list(struct.unpack(f"{len(blob) // 4}f", blob))


def _centroid(vectors: list[list[float]]) -> list[float]:
    total = [sum(col) for col in zip(*vectors)]
    norm = math.sqrt(sum(v * v for v in total)) or 1.0
    return [v / norm for v in total]


def _titles(db, paths: list[str]) -> dict[str, dict]:
    marks = ",".join("?" * len(paths))
    rows = db.execute(f"SELECT path, MIN(title), MIN(status) FROM chunks WHERE path IN ({marks}) GROUP BY path",
                      paths).fetchall()
    return {p: {"title": t, "status": s} for p, t, s in rows}


def related_by_vectors(rag, rel: str, top_k: int) -> list[dict]:
    """Average the open document's chunk vectors and find the nearest other documents."""
    db = rag.db
    ids = [r[0] for r in db.execute("SELECT id FROM chunks WHERE path = ?", (rel,)).fetchall()]
    vectors = list(rag._fetch_embeddings(ids).values())
    if not vectors:
        return []
    blob = struct.pack(f"{len(vectors[0])}f", *_centroid(vectors))
    near = db.execute("SELECT rowid, distance FROM vec_chunks WHERE embedding MATCH ? AND k = ? ORDER BY distance",
                      (blob, CANDIDATE_CHUNKS)).fetchall()
    if not near:
        return []
    marks = ",".join("?" * len(near))
    owner = dict(db.execute(f"SELECT id, path FROM chunks WHERE id IN ({marks})", [r[0] for r in near]).fetchall())
    best: dict[str, float] = {}
    for rowid, distance in near:
        path = owner.get(rowid)
        if path and path != rel:
            best[path] = max(best.get(path, 0.0), 1.0 - distance)
    ranked = sorted(best.items(), key=lambda kv: -kv[1])[:top_k]
    info = _titles(db, [p for p, _ in ranked]) if ranked else {}
    return [{"path": p, "title": info.get(p, {}).get("title") or p, "status": info.get(p, {}).get("status"),
             "score": round(max(0.0, score), 4)} for p, score in ranked]


def related_by_words(reader, rel: str, top_k: int) -> list[dict]:
    """Keyword overlap on the open document's title and tags while the model loads."""
    if not reader.available or reader.is_empty():
        return []
    try:
        row = reader.db.execute("SELECT title, tags FROM chunks WHERE path = ? LIMIT 1", (rel,)).fetchone()
    except Exception as exc:  # noqa: BLE001 - an unreadable index means no suggestions
        logger.warning("related keyword path failed: %s", exc)
        return []
    if not row:
        return []
    words = sorted(set(WORD.findall(f"{row[0] or ''} {row[1] or ''}".lower())))
    if not words:
        return []
    hits = reader.search(" ".join(words[:12]), top_k=top_k + 1)
    out = []
    top = max((h.get("score") or 0.0 for h in hits), default=0.0) or 1.0
    for hit in hits:
        if hit["path"] != rel:
            out.append({"path": hit["path"], "title": hit.get("title") or hit["path"], "status": hit.get("status"),
                        "score": round(min(1.0, (hit.get("score") or 0.0) / top), 4)})
    return out[:top_k]
