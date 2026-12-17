"""Tag suggestion from the tag registry."""

import re
from core.conventions.registry import load_tags
from core.docs.catalog import get_index_lock


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_index_snapshot() -> list[dict]:
    """Thread-safe snapshot of the in-memory index."""
    from core.docs.catalog import _index
    with get_index_lock():
        return list(_index)


def _tokenize(text: str) -> set[str]:
    """Tokenize text into lowercase word set (for Jaccard comparison)."""
    return set(re.findall(r'[a-z0-9]+', text.lower()))


def _jaccard(set_a: set, set_b: set) -> float:
    """Compute Jaccard similarity coefficient between two sets."""
    if not set_a or not set_b:
        return 0.0
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    return intersection / union if union > 0 else 0.0


def _build_tag_keywords() -> dict[str, set[str]]:
    """Build keyword associations for tags from registry descriptions and names.

    Combines:
    - Words from the tag name itself (split on hyphens)
    - Words from the tag description
    - Manually-added technology/domain synonyms
    """
    registry = load_tags()
    keywords: dict[str, set[str]] = {}

    # Synonym expansions for common tags
    synonyms = {
        "portal": {"cyber-portal", "cyberportal", "portal", "cyber.org", "educator", "classroom"},
        "portal-cms": {"cms", "content", "curriculum", "course", "lesson"},
        "hypervisor": {"hyperspace", "hypervisor", "static site", "build.py", "mcp-server"},
        "range": {"range", "vm", "instance", "ec2", "guacamole", "rdp"},
        "django": {"django", "drf", "rest framework", "serializer", "model", "view", "migration", "middleware", "endpoint"},
        "react": {"react", "component", "hook", "usestate", "useeffect", "jsx", "tsx"},
        "nextjs": {"nextjs", "next.js", "pages", "getserversideprops", "app router"},
        "mantine": {"mantine", "modal", "button", "card", "ui library", "theme"},
        "terraform": {"terraform", "hcl", "tfvars", "module", "provider", "resource"},
        "python": {"python", "pip", "venv", "def", "class", "import"},
        "javascript": {"javascript", "typescript", "ts", "js", "npm", "node"},
        "mysql": {"mysql", "sql", "query", "database", "table", "column", "rds"},
        "aws": {"aws", "amazon", "s3", "ec2", "lambda", "ses", "iam", "cloudfront", "route53"},
        "mcp": {"mcp", "model context protocol", "fastmcp", "tool", "server"},
        "ux": {"ux", "ui", "user experience", "interface", "design", "layout", "responsive", "mobile"},
        "architecture": {"architecture", "design", "pattern", "modular", "microservice", "monolith"},
        "database": {"database", "schema", "migration", "model", "query", "index", "relation"},
        "infrastructure": {"infrastructure", "deploy", "cloud", "server", "hosting", "elastic beanstalk"},
        "devops": {"devops", "ci", "cd", "pipeline", "build", "deploy", "github actions"},
        "security": {"security", "auth", "encryption", "xss", "csrf", "injection", "vulnerability"},
        "permissions": {"permission", "rbac", "role", "access", "authorize", "deny", "grant"},
        "performance": {"performance", "load test", "latency", "cache", "optimize", "slow"},
        "accessibility": {"accessibility", "a11y", "wcag", "screen reader", "aria", "508"},
        "education": {"education", "curriculum", "course", "lesson", "student", "teacher", "educator"},
        "devtools": {"devtools", "tooling", "developer experience", "dx", "automation"},
        "code-review": {"code review", "pull request", "pr", "review"},
        "api": {"api", "endpoint", "rest", "request", "response", "http", "url"},
        "frontend": {"frontend", "component", "page", "css", "style", "render"},
        "analytics": {"analytics", "dashboard", "chart", "metric", "kpi", "tracking"},
        "search": {"search", "filter", "query", "fulltext", "autocomplete"},
        "migration": {"migration", "migrate", "schema change", "data transform"},
        "licensing": {"license", "organization", "subscription", "tier", "quota"},
        "ai": {"ai", "machine learning", "llm", "model", "embedding", "prompt"},
        "git": {"git", "branch", "commit", "merge", "rebase", "repository"},
        "artillery": {"artillery", "load test", "performance test", "stress test"},
        "guacamole": {"guacamole", "remote desktop", "rdp", "vnc", "ssh", "tunnel"},
        "kiro": {"kiro", "ide", "steering", "hook", "agent"},
    }

    for tag_name, tag_info in registry.items():
        kws = set()
        # Words from tag name
        kws.update(tag_name.replace("-", " ").split())
        # Words from description
        if tag_info.get("description"):
            kws.update(_tokenize(tag_info["description"]))
        # Add synonyms
        if tag_name in synonyms:
            for syn in synonyms[tag_name]:
                kws.update(_tokenize(syn))
        keywords[tag_name] = kws

    return keywords


# Cache of tag name to the keywords that indicate it.
_TAG_KEYWORDS: dict[str, set[str]] = {}


def _get_tag_keywords() -> dict[str, set[str]]:
    """Get or build the tag keyword cache."""
    global _TAG_KEYWORDS
    if not _TAG_KEYWORDS:
        _TAG_KEYWORDS = _build_tag_keywords()
    return _TAG_KEYWORDS


# ---------------------------------------------------------------------------
# suggest_tags
# ---------------------------------------------------------------------------

def suggest_tags(content: str) -> dict:
    """Suggest tags from the registry based on content analysis.

    Analyzes the input text against tag keywords, descriptions, and historical
    usage patterns to produce confidence-ranked suggestions.

    Args:
        content: Text to analyze (title, description, or body content).

    Returns:
        Ranked tag suggestions with confidence scores and reasoning.
    """
    if not content or not content.strip():
        return {"suggestions": [], "error": "No content provided."}

    tag_keywords = _get_tag_keywords()
    content_tokens = _tokenize(content)
    content_lower = content.lower()

    # Score each tag
    scored: list[dict] = []
    for tag_name, keywords in tag_keywords.items():
        # Keyword overlap score
        # Filter out very short tokens (1-3 chars) that cause false positives
        meaningful_overlap = {w for w in (content_tokens & keywords) if len(w) > 3}
        multi_word_hits = []

        if not meaningful_overlap:
            # Also check for multi-word matches in the raw text
            for kw in keywords:
                if " " in kw and kw in content_lower:
                    multi_word_hits.append(kw)
            if not multi_word_hits:
                continue
            overlap = set(multi_word_hits)
        else:
            overlap = meaningful_overlap

        # Confidence: proportion of tag keywords matched, capped at 1.0
        raw_score = len(overlap) / max(len(keywords) * 0.3, 1)
        confidence = round(min(raw_score, 1.0), 2)

        # Boost: if the tag name itself appears in the content
        if tag_name in content_lower or tag_name.replace("-", " ") in content_lower:
            confidence = round(min(confidence + 0.3, 1.0), 2)

        # Build reason from top matching keywords
        top_matches = sorted(overlap, key=len, reverse=True)[:3]
        reason = f"Matches: {', '.join(top_matches)}"

        if confidence >= 0.2:
            scored.append({
                "tag": tag_name,
                "confidence": confidence,
                "reason": reason,
            })

    # Sort by confidence descending
    scored.sort(key=lambda x: x["confidence"], reverse=True)

    # Cap at top 8 suggestions
    return {
        "suggestions": scored[:8],
        "total_candidates": len(scored),
    }
