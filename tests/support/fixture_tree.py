"""Generate a document tree shaped like a real workspace, in a temp folder.

The tree has work items (story, bug, spike), ideas, research, context, patterns,
analysis, goals, notes and reference documents, plus a registry and a template set.
Output is deterministic for a given (n_docs, seed).
"""

import json
import random
import shutil
import tempfile
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

TOPICS = [
    ("authentication", "Users sign in through single sign-on and session tokens expire after eight hours."),
    ("search indexing", "The index splits documents into chunks and embeds each chunk for hybrid retrieval."),
    ("range provisioning", "Virtual machines are provisioned from images and attached to a student network."),
    ("curriculum editor", "Authors compose lessons from blocks and publish them to a catalog."),
    ("deployment pipeline", "A pipeline builds the container image, runs tests and promotes to the next stage."),
    ("access control", "Roles grant permissions and every endpoint checks them before returning data."),
    ("logging", "Structured logs are written with a rotating handler and shipped to a central store."),
    ("database migrations", "Schema changes are applied in order and verified against a copy of production."),
    ("theme engine", "Palettes are derived from an accent color and applied through design tokens."),
    ("file uploads", "Uploads are scanned, stored in object storage and linked to their owner."),
    ("notifications", "Events fan out to email and in-app channels with per-user preferences."),
    ("reporting", "Reports aggregate activity by week and export to spreadsheets."),
]
TAG_POOL = [
    "portal", "portal-cms", "hypervisor", "range", "django", "react", "nextjs",
    "python", "architecture", "search", "testing", "security", "api",
]
PROJECTS = [
    "General System Development", "Curriculum Management", "CYBER Range", "CYBERPortal Platform",
]
FEATURES = ["Search", "Sign-in", "Range Console", "Lesson Editor", "Release Pipeline"]
BASE_DATE = (2026, 11, 1)
SAMPLE_REPO = "sample-repo"


def load_templates() -> dict[str, str]:
    """Template snapshot name -> markdown text."""
    return json.loads((DATA_DIR / "templates.json").read_text(encoding="ascii"))


def _stamp(rng: random.Random, spread_days: int = 40) -> str:
    import datetime
    day = datetime.date(*BASE_DATE) + datetime.timedelta(days=rng.randrange(spread_days))
    return f"{day.isoformat()}T{rng.randrange(8, 18):02d}:{rng.randrange(0, 60):02d}"


def _tags(rng: random.Random) -> str:
    return ", ".join(rng.sample(TAG_POOL, rng.randrange(2, 5)))


def _paragraph(rng: random.Random, topic: tuple[str, str], sentences: int = 3) -> str:
    name, base = topic
    extras = [
        f"The {name} work is tracked and reviewed every sprint.",
        f"Operators check the {name} behavior after each release.",
        f"Known limits of {name} are listed with their workarounds.",
        f"A failure in {name} surfaces as a toast and a log line.",
    ]
    return " ".join([base] + rng.sample(extras, min(sentences - 1, len(extras))))


def _work_item(rng: random.Random, n: int, done: bool) -> tuple[str, str]:
    topic = rng.choice(TOPICS)
    kind = rng.choice(["Story", "Story", "Story", "Bug", "Spike"])
    title = f"{topic[0].title()} {kind.lower()} {n}"
    feature = rng.choice(FEATURES)
    status = "Complete" if done else rng.choice(["Planned", "Planned", "In Progress"])
    head = [
        f"# {title}", "", f"Work on {topic[0]} for the {feature} feature.", "",
        f"- Created: {_stamp(rng)}", f"- Updated: {_stamp(rng)}", f"- Tags: {_tags(rng)}",
        f"- ID: WI-{n}", f"- Kind: {kind}", "- Type: Professional", f"- Status: {status}",
        f"- Project: {rng.choice(PROJECTS)}", f"- Feature: {feature}",
        "- Assignee: Josh Wooten", f"- Horizon: {rng.choice(['Sprint', 'Backlog', 'Sprint+1'])}",
        "", "---", "",
    ]
    overview = f"As an operator, I want {topic[0]} to work, so that the {feature} feature is reliable. " + _paragraph(rng, topic)
    secs = [("Overview", overview)]
    if kind == "Bug":
        secs += [("Problem", _paragraph(rng, topic)), ("Root Cause", "Not yet diagnosed."),
                 ("Location", "Blame unavailable: no file or line range was given."),
                 ("Fix", _paragraph(rng, topic, 2))]
    elif kind == "Spike":
        secs += [("Question", f"How should {topic[0]} behave at scale?"), ("Time-box", "2 days")]
    else:
        secs += [("Design", _paragraph(rng, topic, 4) + f"\n\nSee `{SAMPLE_REPO}/api/views.py` for the entry point.")]
    secs.append(("Acceptance Criteria", f"### Behavior\n- {topic[0].title()} works end to end\n- Failures are visible"))
    if kind == "Spike":
        secs += [("Findings", _paragraph(rng, topic)), ("Recommendation", "Proceed.")]
    if kind == "Bug":
        secs.append(("Testing", "Reproduce and confirm the fix."))
    ticks = "x" if done else " "
    secs.append(("Tasks", f"- [{ticks}] Implement {topic[0]}\n- [ ] Write tests for {topic[0]}"))
    secs.append(("Implementation Notes", "> [!NOTE]\n> Populate this section during implementation."))
    body = "\n\n---\n\n".join(f"## {h}\n\n{t}" for h, t in secs)
    return title, "\n".join(head) + body + "\n"


def _idea(rng: random.Random, n: int) -> tuple[str, str]:
    topic = rng.choice(TOPICS)
    title = f"Idea {n} {topic[0]}"
    text = "\n".join([
        f"# {title}", "", f"Improve {topic[0]}.", "",
        f"- Created: {_stamp(rng)}", f"- Updated: {_stamp(rng)}", f"- Tags: {_tags(rng)}",
        "- Type: Professional", "", "---", "",
        "## Problem", "", _paragraph(rng, topic), "", "---", "",
        "## Concept", "", _paragraph(rng, topic, 4), "", "---", "",
        "## Rough Solution Plan", "", "Prototype, measure, then decide.", "", "---", "",
        "## Key Questions", "", f"- How does {topic[0]} scale?", "",
    ])
    return title, text + "\n"


def _plain_doc(rng: random.Random, n: int, label: str, adr: bool) -> tuple[str, str]:
    topic = rng.choice(TOPICS)
    title = f"ADR {n}: {topic[0].title()}" if adr else f"{label.title()} {n} {topic[0]}"
    sections = ["## Context", _paragraph(rng, topic), "## Decision", "We will keep it simple.",
                "## Rationale", _paragraph(rng, topic, 2), "## Related", ""] if adr else \
               ["## Summary", _paragraph(rng, topic, 4), "## Details", _paragraph(rng, topic, 4),
                "## Sources", "1. [Docs](https://example.com)"]
    lines = [f"# {title}", "", f"About {topic[0]}.", "", f"- Created: {_stamp(rng)}",
             f"- Updated: {_stamp(rng)}", f"- Tags: {_tags(rng)}"]
    if adr:
        lines.append("- Status: Proposed")
    lines += ["", "---", ""]
    for s in sections:
        lines += [s, ""]
    return title, "\n".join(lines)


def _slug(title: str) -> str:
    out = "".join(c.lower() if c.isalnum() else "-" for c in title)
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")[:60]


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _bad_docs(root: Path) -> None:
    """A few deliberately flawed documents so validation has something to report."""
    _write(root, "ideas/bad-no-sections.md",
           "# Bad idea\n\nMissing the required sections.\n\n- Created: 2026-11-02\n- Tags: nonsense-tag\n\n---\n\n## Concept\n\nOnly a concept.\n")
    _write(root, "context/bad-bold-meta.md",
           "# Bold metadata\n\nUses the wrong metadata style.\n\n**Created:** 2026-11-03T10:00\n**Tags:** portal\n\n---\n\n## Summary\n\nText.\n")
    (root / "notes").mkdir(parents=True, exist_ok=True)
    (root / "notes" / "bom-note.md").write_bytes(
        b"\xef\xbb\xbf# BOM note\n\nStarts with a byte order mark.\n\n- Created: 2026-11-04T09:00\n- Updated: 2026-11-04T09:00\n- Tags: portal, python\n\n---\n\n## Summary\n\nText.\n")


def _sample_repo(workspace: Path) -> None:
    _write(workspace, f"{SAMPLE_REPO}/api/views.py",
           "def index(request):\n    return 'ok'\n\n\ndef detail(request, pk):\n    return pk\n")
    _write(workspace, f"{SAMPLE_REPO}/README.txt", "Sample repository for claim checks.\n")


def build_tree(dest: Path, n_docs: int = 36, seed: int = 7) -> Path:
    """Write a tree at dest and return the workspace root (dest/workspace)."""
    rng = random.Random(seed)
    root = dest / "workspace"
    root.mkdir(parents=True, exist_ok=True)
    _sample_repo(dest)
    for name, text in load_templates().items():
        _write(root, f"templates/{name}", text)
    kinds = ["work", "work", "work", "done", "idea", "research", "adr", "context", "pattern",
             "analysis", "note", "reference"]
    for n in range(1, n_docs + 1):
        kind = kinds[(n - 1) % len(kinds)]
        if kind in ("work", "done"):
            title, text = _work_item(rng, n, kind == "done")
            rel = f"work/{'done' if kind == 'done' else 'to-do'}/{_slug(title)}.md"
        elif kind == "idea":
            title, text = _idea(rng, n)
            rel = f"ideas/{_slug(title)}.md"
        elif kind == "adr":
            title, text = _plain_doc(rng, n, "adr", True)
            rel = f"research/adr-{n}-{_slug(title)}.md"
        else:
            folder = {"research": "research", "context": "context", "pattern": "patterns",
                      "analysis": "analysis", "note": "notes", "reference": "reference"}[kind]
            title, text = _plain_doc(rng, n, kind, False)
            rel = f"{folder}/{_slug(title)}.md"
        _write(root, rel, text)
    _bad_docs(root)
    return root


def seed_registry(registry_dir: Path) -> None:
    """Copy the registry snapshot into a (temp) registry folder."""
    registry_dir.mkdir(parents=True, exist_ok=True)
    for name in ("tags.json", "projects.json"):
        shutil.copyfile(DATA_DIR / "registry" / name, registry_dir / name)


def make_temp_dir(prefix: str = "nv-fixture-") -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix))
