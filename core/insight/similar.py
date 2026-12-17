"""Similar document detection."""

from rapidfuzz import fuzz
from core.insight.tag_suggest import _jaccard, _tokenize, suggest_tags
from core.insight.tag_suggest import _get_index_snapshot


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Similarity thresholds (tuned via testing)
TITLE_LIKELY_DUPLICATE = 85   # token_sort_ratio above this = likely duplicate


TITLE_REVIEW_THRESHOLD = 65   # title ratio above this triggers review


COMBINED_REVIEW_THRESHOLD = 0.55  # weighted score above this = review_existing


# Semantic (embedding) path: max chunk cosine similarity per document
SEMANTIC_TOP_K = 40


SEMANTIC_LOW = 0.55


SEMANTIC_MEDIUM = 0.68


SEMANTIC_HIGH = 0.78


SEMANTIC_HIGH_WITH_TITLE = 0.72


# Weights for combined similarity scoring
WEIGHT_TITLE = 0.55


WEIGHT_TAGS = 0.25


WEIGHT_CONTENT = 0.20


# ---------------------------------------------------------------------------
# similar_documents
# ---------------------------------------------------------------------------

def _similar_documents_jaccard(title: str, content: str | None = None) -> dict:
    """Find existing documents that overlap with a proposed new document.

    Uses three signals:
    - Title fuzzy match (rapidfuzz token_sort_ratio)
    - Tag overlap (Jaccard on suggested tags)
    - Content token overlap (Jaccard on first ~500 words)

    Args:
        title: Proposed document title.
        content: Optional body content for deeper comparison.

    Returns:
        List of similar documents with similarity level and recommendation.
    """
    if not title or not title.strip():
        return {"similar": [], "recommendation": "proceed", "error": "No title provided."}

    entries = _get_index_snapshot()
    title_lower = title.lower()
    content_tokens = _tokenize(content[:2000]) if content else set()

    # Get suggested tags for the proposed content to compare tag overlap
    combined_text = f"{title} {content[:500] if content else ''}"
    proposed_tag_result = suggest_tags(combined_text)
    proposed_tags = set(s["tag"] for s in proposed_tag_result.get("suggestions", [])[:5])

    results: list[dict] = []

    for entry in entries:
        entry_title = entry.get("title", "")
        entry_tags = set(entry.get("tags", []))

        # Signal 1: Title similarity (rapidfuzz)
        title_score = fuzz.token_sort_ratio(title_lower, entry_title.lower()) / 100.0

        # Signal 2: Tag overlap (Jaccard)
        tag_score = _jaccard(proposed_tags, entry_tags) if proposed_tags else 0.0

        # Signal 3: Content overlap (Jaccard on tokens)
        content_score = 0.0
        if content_tokens:
            entry_snippet_tokens = _tokenize(entry.get("snippet", "") + " " + entry.get("description", ""))
            content_score = _jaccard(content_tokens, entry_snippet_tokens)

        # Weighted combined score
        combined = (
            WEIGHT_TITLE * title_score
            + WEIGHT_TAGS * tag_score
            + WEIGHT_CONTENT * content_score
        )

        if combined < 0.25:
            continue  # Not similar enough to report

        # Determine similarity level
        if title_score >= TITLE_LIKELY_DUPLICATE / 100.0 and tag_score >= 0.5:
            level = "high"
        elif combined >= COMBINED_REVIEW_THRESHOLD:
            level = "medium"
        else:
            level = "low"

        # Build reason
        reasons = []
        if title_score >= 0.6:
            reasons.append(f"title {int(title_score*100)}% match")
        if tag_score >= 0.3:
            shared = proposed_tags & entry_tags
            reasons.append(f"shared tags: {', '.join(sorted(shared))}")
        if content_score >= 0.2:
            reasons.append(f"content overlap {int(content_score*100)}%")

        results.append({
            "path": entry.get("path", ""),
            "title": entry_title,
            "type": entry.get("type", "document"),
            "similarity": level,
            "score": round(combined, 3),
            "title_match": int(title_score * 100),
            "reason": "; ".join(reasons) if reasons else "weak overlap",
        })

    # Sort by score descending
    results.sort(key=lambda x: x["score"], reverse=True)
    results = results[:10]  # Cap at 10

    # Determine recommendation
    recommendation = "proceed"
    if results:
        top = results[0]
        if top["similarity"] == "high":
            recommendation = "likely_duplicate"
        elif top["similarity"] == "medium":
            recommendation = "review_existing"

    return {
        "similar": results,
        "recommendation": recommendation,
        "proposed_tags": sorted(proposed_tags),
    }


def _semantic_similar(title: str, content: str | None, proposed_tags: set[str]) -> dict | None:
    """Embedding-based overlap check; returns None when the RAG path is unavailable."""
    try:
        from core.index import access
        query = f"{title}" + (" " + content[:2000] if content else "")
        hits = access.search(query, top_k=SEMANTIC_TOP_K, recency_boost=False, one_per_doc=False)
    except Exception:  # noqa: BLE001 - any engine failure falls back to Jaccard
        return None

    # Keyword-only hits carry similarity 0.0 and are not comparable; skip them.
    docs: dict[str, dict] = {}
    for h in hits:
        sim = h.get("similarity") or 0.0
        if sim <= 0.0:
            continue
        cur = docs.get(h["path"])
        if cur is None or sim > cur["sim"]:
            docs[h["path"]] = {"sim": sim, "hit": h}
    if not docs:
        return None

    title_lower = title.lower()
    results: list[dict] = []
    for path, d in docs.items():
        sim, h = d["sim"], d["hit"]
        if sim < SEMANTIC_LOW:
            continue
        entry_title = h.get("title") or ""
        title_score = fuzz.token_sort_ratio(title_lower, entry_title.lower()) / 100.0
        shared = proposed_tags & set(h.get("tags", []))

        if sim >= SEMANTIC_HIGH or (sim >= SEMANTIC_HIGH_WITH_TITLE and title_score >= 0.7):
            level = "high"
        elif sim >= SEMANTIC_MEDIUM:
            level = "medium"
        else:
            level = "low"

        reasons = [f"semantic similarity {int(sim * 100)}%"]
        if h.get("section"):
            reasons.append(f"closest section: {h['section']}")
        if title_score >= 0.6:
            reasons.append(f"title {int(title_score * 100)}% match")
        if shared:
            reasons.append(f"shared tags: {', '.join(sorted(shared))}")

        results.append({
            "path": path,
            "title": entry_title,
            "type": h.get("doc_type") or "document",
            "similarity": level,
            "score": round(sim, 3),
            "title_match": int(title_score * 100),
            "reason": "; ".join(reasons),
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    results = results[:10]

    recommendation = "proceed"
    if results:
        top = results[0]["similarity"]
        if top == "high":
            recommendation = "likely_duplicate"
        elif top == "medium":
            recommendation = "review_existing"

    return {
        "similar": results,
        "recommendation": recommendation,
        "proposed_tags": sorted(proposed_tags),
    }


def similar_documents(title: str, content: str | None = None) -> dict:
    """Find existing documents that overlap with a proposed new document.

    Embeds title+content and aggregates RAG chunk hits per document (max chunk
    similarity). Falls back to fuzzy title / tag / content Jaccard scoring when
    the RAG index is empty or the embedding model is unavailable.

    Args:
        title: Proposed document title.
        content: Optional body content for deeper comparison.

    Returns:
        List of similar documents with similarity level and recommendation.
    """
    if not title or not title.strip():
        return {"similar": [], "recommendation": "proceed", "error": "No title provided."}

    combined_text = f"{title} {content[:500] if content else ''}"
    proposed_tags = set(s["tag"] for s in suggest_tags(combined_text).get("suggestions", [])[:5])

    semantic = _semantic_similar(title, content, proposed_tags)
    if semantic is not None:
        return semantic
    return _similar_documents_jaccard(title, content)
