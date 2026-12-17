"""Document validation, single file and batch."""

import os
import re
from difflib import get_close_matches
from config import WORKSPACE_ROOT
from core.docs.parsing import collect_files, read_md
from core.conventions.rules import VALIDATION_SKIP_DIRS, VALIDATION_SKIP_FILES, VALIDATION_SKIP_PATHS
from core.conventions.registry import load_tags, load_projects
from core.conventions.rules import KIND_REQUIRED_SECTIONS, REQUIRED_SECTIONS, SECTION_ALIASES, WORK_ITEM_KINDS
from core.validate.structure import _detect_doc_type, _extract_h2_sections, _find_empty_sections


def validate_single(rel_path: str) -> dict:
    """Validate a single document against conventions."""
    full_path = WORKSPACE_ROOT / rel_path.replace("/", os.sep)
    if not full_path.exists():
        return {"error": f"File not found: {rel_path}"}

    md_text = read_md(full_path)
    violations = []

    # Check: no UTF-8 BOM (it breaks the H1 at render time)
    with open(full_path, "rb") as fh:
        if fh.read(3) == b"\xef\xbb\xbf":
            violations.append({
                "rule": "encoding-bom",
                "message": "File starts with a UTF-8 byte-order mark, which breaks the H1 when rendered. Re-save as UTF-8 without BOM.",
                "line": 1,
            })

    registry = load_tags()
    projects = load_projects()

    lines_list = md_text.splitlines()

    # Check: has title (H1)
    has_title = any(line.strip().startswith("# ") for line in lines_list[:5])
    if not has_title:
        violations.append({
            "rule": "structure-missing-title",
            "message": "Document is missing an H1 title.",
            "line": 1,
        })

    # Check metadata
    has_created = False
    has_updated = False
    tags_found = []
    kind_found = None
    kind_line = None
    feature_found = None
    past_title = False

    for i, line in enumerate(lines_list[:30], 1):
        stripped = line.strip()

        if stripped.startswith("# ") and not past_title:
            past_title = True
            continue

        if stripped == "---" and past_title:
            break

        stripped = stripped.lstrip("- ")

        # Created
        m = re.match(r'Created\s*:\s*(\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2})?)', stripped, re.IGNORECASE)
        if m:
            has_created = True
            date_val = m.group(1)
            if "T" not in date_val:
                violations.append({
                    "rule": "metadata-date-format",
                    "message": f"Created date should include time (YYYY-MM-DDTHH:MM). Got: '{date_val}'",
                    "line": i,
                })

        # Check for "Date:" instead of "Created:"
        if re.match(r'Date\s*:', stripped, re.IGNORECASE) and not re.match(r'Updated', stripped, re.IGNORECASE):
            violations.append({
                "rule": "metadata-key-format",
                "message": "Uses 'Date:' instead of 'Created:'. Convention requires 'Created:'.",
                "line": i,
            })

        # Updated
        m = re.match(r'(?:Last\s+)?Updated\s*:\s*(\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2})?)', stripped, re.IGNORECASE)
        if m:
            has_updated = True
            date_val = m.group(1)
            if "T" not in date_val:
                violations.append({
                    "rule": "metadata-date-format",
                    "message": f"Updated date should include time (YYYY-MM-DDTHH:MM). Got: '{date_val}'",
                    "line": i,
                })

        # Tags
        m = re.match(r'Tags\s*:\s*(.+)', stripped, re.IGNORECASE)
        if m:
            raw_tags = [t.strip().lower() for t in m.group(1).split(",")]
            tags_found = [t for t in raw_tags if t]

        # Project validation
        m = re.match(r'Project\s*:\s*(.+)', stripped, re.IGNORECASE)
        if m and projects:
            proj = m.group(1).strip()
            if proj not in projects:
                violations.append({
                    "rule": "project-unknown",
                    "message": f"Project '{proj}' is not in the registry. Valid: {projects}",
                    "line": i,
                })

        # Horizon validation (work items only - missing is OK, invalid value is not)
        m = re.match(r'Horizon\s*:\s*(.+)', stripped, re.IGNORECASE)
        if m:
            from core.conventions.rules import VALID_HORIZONS
            horizon_val = m.group(1).strip()
            # Case-insensitive match against valid values
            if not any(horizon_val.lower() == h.lower() for h in VALID_HORIZONS):
                violations.append({
                    "rule": "horizon-invalid",
                    "message": f"Horizon '{horizon_val}' is not valid. Must be one of: {', '.join(VALID_HORIZONS)}",
                    "line": i,
                })

        # Kind / Feature (work items)
        m = re.match(r'Kind\s*:\s*(.*)', stripped, re.IGNORECASE)
        if m:
            kind_found = m.group(1).strip().lower()
            kind_line = i
        m = re.match(r'Feature\s*:\s*(.*)', stripped, re.IGNORECASE)
        if m:
            feature_found = m.group(1).strip()

        # Bold metadata check
        if re.match(r'\*\*[A-Za-z]+\*\*\s*:', stripped):
            violations.append({
                "rule": "metadata-format-bold",
                "message": "Uses bold metadata format (**Key:**). Convention requires dash-prefixed: '- Key: value'.",
                "line": i,
            })

    if not has_created:
        violations.append({
            "rule": "metadata-missing-created",
            "message": "Missing 'Created:' metadata field.",
            "line": None,
        })

    if not has_updated:
        violations.append({
            "rule": "metadata-missing-updated",
            "message": "Missing 'Updated:' metadata field.",
            "line": None,
        })

    # Validate tags against registry
    if tags_found and registry:
        tag_names = set(registry.keys())
        for tag in tags_found:
            if tag not in tag_names:
                suggestions = get_close_matches(tag, list(tag_names), n=3, cutoff=0.6)
                sug_str = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
                violations.append({
                    "rule": "tag-unknown",
                    "message": f"Tag '{tag}' is not in the canonical registry.{sug_str}",
                    "line": None,
                })

    # Tag count warning
    if tags_found:
        if len(tags_found) < 2:
            violations.append({
                "rule": "tag-count-low",
                "message": f"Only {len(tags_found)} tag(s). Convention recommends 2-4 tags.",
                "line": None,
            })
        elif len(tags_found) > 4:
            violations.append({
                "rule": "tag-count-high",
                "message": f"{len(tags_found)} tags. Convention recommends 2-4 tags.",
                "line": None,
            })

    # Structure check - verify required H2 sections for document type
    doc_type = _detect_doc_type(rel_path)
    required_sections = REQUIRED_SECTIONS.get(doc_type) if doc_type else None
    if doc_type == "work-item" and kind_found is not None:
        if kind_found not in KIND_REQUIRED_SECTIONS:
            violations.append({
                "rule": "kind-invalid",
                "message": f"Kind '{kind_found}' is not valid. Must be one of: {', '.join(WORK_ITEM_KINDS)}",
                "line": kind_line,
            })
        else:
            required_sections = KIND_REQUIRED_SECTIONS[kind_found]
        # Items that opted into the Kind format must name their parent feature.
        if not feature_found:
            violations.append({
                "rule": "metadata-missing-feature",
                "message": "Missing 'Feature:' metadata field. Name the feature this work item belongs to.",
                "line": None,
            })
    if required_sections:
        h2_sections = _extract_h2_sections(md_text)
        for required in required_sections:
            # Check canonical name or any alias
            aliases = SECTION_ALIASES.get(required, set())
            if required not in h2_sections and not aliases.intersection(h2_sections):
                violations.append({
                    "rule": "structure-missing-section",
                    "message": f"Missing required section '## {required.title()}' for {doc_type} documents.",
                    "line": None,
                })

    # Check for empty H2 sections (heading present but no content beneath it)
    empty_sections = _find_empty_sections(lines_list)
    for section_name, line_num in empty_sections:
        violations.append({
            "rule": "structure-empty-section",
            "message": f"Section '## {section_name}' is empty (no content beneath heading).",
            "line": line_num,
        })

    return {
        "path": rel_path,
        "valid": len(violations) == 0,
        "violations": violations,
    }


def validate_all() -> dict:
    """Validate all hyperspace documents and return a summary."""
    files = collect_files(WORKSPACE_ROOT)
    total = 0
    all_violations = []
    valid_count = 0
    skipped = 0
    by_directory: dict[str, dict] = {}

    for rel in files:
        rel_str = str(rel).replace("\\", "/")
        parts = rel_str.split("/")

        if parts[0] in VALIDATION_SKIP_DIRS:
            skipped += 1
            continue
        if rel.name in VALIDATION_SKIP_FILES:
            skipped += 1
            continue
        if rel_str in VALIDATION_SKIP_PATHS:
            skipped += 1
            continue

        total += 1
        result = validate_single(rel_str)
        if "error" in result:
            continue

        dir_key = parts[0] if len(parts) > 1 else "root"
        if dir_key not in by_directory:
            by_directory[dir_key] = {"total": 0, "violations": 0}
        by_directory[dir_key]["total"] += 1

        if result["valid"]:
            valid_count += 1
        else:
            by_directory[dir_key]["violations"] += 1
            for v in result["violations"]:
                v["file"] = rel_str
                all_violations.append(v)

    # Top issues by frequency
    rule_counts: dict[str, int] = {}
    rule_messages: dict[str, str] = {}
    for v in all_violations:
        rule = v["rule"]
        rule_counts[rule] = rule_counts.get(rule, 0) + 1
        rule_messages[rule] = v["message"]

    top_issues = sorted(
        [{"rule": r, "count": c, "message": rule_messages[r]} for r, c in rule_counts.items()],
        key=lambda x: x["count"],
        reverse=True,
    )[:10]

    # Group violations by file for detailed reporting
    violations_by_file = {}
    for v in all_violations:
        fpath = v["file"]
        if fpath not in violations_by_file:
            violations_by_file[fpath] = []
        violations_by_file[fpath].append({
            "rule": v["rule"],
            "message": v["message"],
            "line": v.get("line"),
        })

    return {
        "total_documents": total,
        "valid": valid_count,
        "violations": total - valid_count,
        "skipped": skipped,
        "top_issues": top_issues,
        "by_directory": by_directory,
        "violations_by_file": violations_by_file,
    }
