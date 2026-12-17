"""Open-question resolution against the codebase."""

import re
from pathlib import Path
from core.workitems.claims_extract import _extract_section
from config import REPOS_ROOT


# ---------------------------------------------------------------------------
# Open Questions Resolution
# ---------------------------------------------------------------------------

# Patterns for extracting searchable terms from question text.
# Backticked identifiers (class names, function names, file paths, field names).
_BACKTICK_RE = re.compile(r'`([^`]+)`')


# CamelCase or PascalCase identifiers (model/class names in prose).
_CAMELCASE_RE = re.compile(r'\b([A-Z][a-z]+(?:[A-Z][a-z]+)+)\b')


# snake_case identifiers that look like code (min 2 segments).
_SNAKE_RE = re.compile(r'\b([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\b')


# Max lines to read when scanning a file for evidence.
_EVIDENCE_MAX_LINES = 500


# Max files to scan per question to keep runtime bounded.
_EVIDENCE_MAX_FILES = 15


def _extract_open_questions(md_text: str) -> list[str]:
    """Parse bullet points from the ## Open Questions section."""
    section = _extract_section(md_text, "open questions")
    if not section.strip():
        return []
    questions = []
    current_lines = []
    for line in section.splitlines():
        stripped = line.strip()
        if stripped.startswith("- "):
            if current_lines:
                questions.append(" ".join(current_lines))
            current_lines = [stripped[2:].strip()]
        elif stripped and current_lines:
            # Continuation line of a multi-line bullet
            current_lines.append(stripped)
        elif not stripped and current_lines:
            questions.append(" ".join(current_lines))
            current_lines = []
    if current_lines:
        questions.append(" ".join(current_lines))
    return questions


def _extract_search_terms(question: str) -> list[str]:
    """Extract searchable code identifiers from a question string.

    Returns a deduplicated list of terms ordered by specificity:
    backticked terms first (most specific), then CamelCase, then snake_case.
    """
    terms = []
    seen = set()

    # Backticked terms are highest signal
    for m in _BACKTICK_RE.finditer(question):
        term = m.group(1).strip()
        # Skip full paths (handled by claims layer) and very short terms
        if len(term) >= 3 and term not in seen:
            terms.append(term)
            seen.add(term)

    # CamelCase identifiers
    for m in _CAMELCASE_RE.finditer(question):
        term = m.group(1)
        if term not in seen:
            terms.append(term)
            seen.add(term)

    # snake_case identifiers
    for m in _SNAKE_RE.finditer(question):
        term = m.group(1)
        if term not in seen:
            terms.append(term)
            seen.add(term)

    return terms


def _search_codebase_for_term(term: str) -> list[dict]:
    """Search the workspace for a term in Python and JS source files.

    Returns a list of evidence dicts: {path, line_num, snippet}.
    Uses subprocess grep for speed across large codebases, with a fallback
    to pure-Python scanning if grep is unavailable.
    """
    import subprocess

    evidence = []

    # If term looks like a file path, check if it exists directly
    term_as_path = REPOS_ROOT / term.replace("/", "\\")
    if term_as_path.exists() and term_as_path.is_file():
        evidence.append({
            "path": term,
            "line_num": None,
            "snippet": "File exists at workspace root",
        })
        return evidence

    search_dirs = [
        REPOS_ROOT / "cyber-portal" / "api",
        REPOS_ROOT / "cyber-portal" / "app",
        REPOS_ROOT / "portal-cms" / "api",
    ]

    skip_patterns = ["node_modules", "migrations", "__pycache__", ".git", "dist", "build", ".venv", "venv"]
    include_globs = ["*.py", "*.js", "*.jsx", "*.ts", "*.tsx"]

    for search_dir in search_dirs:
        if not search_dir.exists():
            continue
        if len(evidence) >= 3:
            break

        # Try grep (available on Windows via Git for Windows / Git Bash)
        try:
            cmd = [
                "grep", "-rn", "--include=*.py", "--include=*.js",
                "--include=*.jsx", "--include=*.ts", "--include=*.tsx",
                "-l",  # files-with-matches only (fast)
                term,
                str(search_dir),
            ]
            # Add excludes
            for skip in skip_patterns:
                cmd.insert(-2, f"--exclude-dir={skip}")

            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=5,
                cwd=str(REPOS_ROOT),
            )
            matching_files = [
                f.strip() for f in result.stdout.splitlines() if f.strip()
            ]
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            # grep not available - fall back to Python scan
            matching_files = _python_find_files(search_dir, term, skip_patterns)

        # Read the first few matching files for line-level evidence
        for fpath_str in matching_files[:5]:
            if len(evidence) >= 3:
                break
            fpath = Path(fpath_str)
            if not fpath.is_file():
                continue
            try:
                lines = fpath.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            for i, line in enumerate(lines[:_EVIDENCE_MAX_LINES], 1):
                if term in line:
                    evidence.append({
                        "path": str(fpath.relative_to(REPOS_ROOT)).replace("\\", "/"),
                        "line_num": i,
                        "snippet": line.strip()[:120],
                    })
                    break  # One hit per file

    return evidence


def _python_find_files(search_dir: Path, term: str, skip_dirs: list) -> list[str]:
    """Fallback: find files containing term via pure Python (slower)."""
    suffixes = (".py", ".js", ".jsx", ".ts", ".tsx")
    matching = []
    files_checked = 0
    for fpath in search_dir.rglob("*"):
        if files_checked >= 80:  # Higher budget for fallback
            break
        if not fpath.is_file():
            continue
        if fpath.suffix not in suffixes:
            continue
        if any(skip in fpath.parts for skip in skip_dirs):
            continue
        files_checked += 1
        try:
            content = fpath.read_text(encoding="utf-8", errors="ignore")
            if term in content:
                matching.append(str(fpath))
                if len(matching) >= 5:
                    break
        except OSError:
            continue
    return matching


def _resolve_open_questions(md_text: str) -> list[dict]:
    """Attempt to answer open questions by searching the codebase.

    For each question, extracts code identifiers and searches for them.
    Returns a list of dicts: {question, terms_searched, evidence, resolution_hint}.

    `resolution_hint` is one of:
    - "evidence_found" - codebase contains relevant code that may answer the question
    - "no_evidence" - nothing found (question may require human judgment or external info)
    """
    questions = _extract_open_questions(md_text)
    if not questions:
        return []

    results = []
    for question in questions:
        terms = _extract_search_terms(question)
        if not terms:
            results.append({
                "question": question,
                "terms_searched": [],
                "evidence": [],
                "resolution_hint": "no_searchable_terms",
            })
            continue

        all_evidence = []
        terms_that_hit = []

        for term in terms[:5]:  # Cap at 5 terms per question to bound runtime
            hits = _search_codebase_for_term(term)
            if hits:
                all_evidence.extend(hits)
                terms_that_hit.append(term)

        # Deduplicate evidence by (path, line_num)
        seen_evidence = set()
        deduped = []
        for ev in all_evidence:
            key = (ev["path"], ev["line_num"])
            if key not in seen_evidence:
                seen_evidence.add(key)
                deduped.append(ev)

        results.append({
            "question": question,
            "terms_searched": terms[:5],
            "terms_with_hits": terms_that_hit,
            "evidence": deduped[:6],  # Cap at 6 evidence items per question
            "resolution_hint": "evidence_found" if deduped else "no_evidence",
        })

    return results
