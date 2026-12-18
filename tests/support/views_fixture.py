"""Fixture source docs and a preferences writer for the view tests."""
import json

import config

ROADMAP = """# Platform Roadmap

## FY27 Roadmap

### Phases

| Capability | Plan | Development | Testing | Maintain | ADO Feature |
|---|---|---|---|---|---|
| Alpha Portal | Oct 2026 | Nov-Dec 2026 | Jan 2027 | Feb 2027 on | 101 |
| Beta Service | Dec 2026-Feb 2027 | Mar 2027 | - | - | 102 |

### Milestones

| Capability | Milestone | Target | Type | Billable | Plan milestone | Owner | Status | Stories |
|---|---|---|---|---|---|---|---|---|
| Alpha Portal | Alpha beta release | Dec 2026 | external | yes | Alpha ready | Team | | |
| Alpha Portal | Alpha vendor cut | Feb 2027 | internal | no | | Vendor | Done | 11, 12 |
| Beta Service | Beta later | To be scheduled | both | no | Missing one | Team | | |
| Gamma Unknown | Gamma thing | Jan 2027 | internal | no | | Team | | |

## Decisions and Gates

| Item | Blocks | Status |
|---|---|---|
| Alpha Q1: pick the vendor | Alpha beta release | Open |
| Beta Q2: sizing | Beta later | Decided |
| Plain open item | Beta later | Open - waiting |
"""

PLAN = """# Story Plan

## Feature targets

### Alpha Portal

| Milestone | Target | Status |
|---|---|---|
| Alpha ready | Dec 18, 2026 | At risk |

| ID | Story | Pts | Suggested sprint |
|---|---|---|---|
| 11 | Build the login | 3 | S30 |
| 12 | Wire the audit | 1 | S31 |
| P-1 | Plan only story | 3 | |

### Beta Service

| ID | Story | Pts | Suggested sprint |
|---|---|---|---|
| 21 | Beta intake | 3 | S31 |

## Stories by sprint

### Sprint 30 (2026-12-01 to 2026-12-14)

| ID | Story | Feature | Pts |
|---|---|---|---|
| 11 | Build the login | Alpha Portal | 3 |
| 31 | Extra story | Alpha Portal | 1 |
| 32 | Orphan story | Nothing Matches | 1 |

### Sprint 31 (2026-12-15 to 2026-12-28)
"""

PRD = """# Alpha PRD

## Open questions

| # | Question | Status | Owner | Needed by |
|---|---|---|---|---|
| 1 | Which vendor? | Open | Sam | Jan |
| 2 | ~~Dropped?~~ | Open | | |
| Q3 | Settled already | Decided | | |
"""

PRD_NO_STATUS = """# Beta PRD

| # | Question |
|---|---|
| 1 | Open one |
| 2 | Resolved: not open |
"""

DOCS = {"fixture/roadmap.md": ROADMAP, "fixture/plan.md": PLAN, "fixture/alpha-prd.md": PRD,
        "fixture/beta-prd.md": PRD_NO_STATUS}

ROADMAP_BLOCK = {
    "roadmap_doc": "fixture/roadmap.md", "story_plan_doc": "fixture/plan.md",
    "prd_sources": [{"path": "fixture/alpha-prd.md", "prefix": "Alpha"},
                    {"path": "fixture/beta-prd.md", "prefix": "Beta"}],
    "lane_keywords": {}, "ado": {"org": "example-org", "project": "Example", "team": "Example Team"},
}
RANGE_BLOCK = {"environments": {"dev": "https://dev.example.test", "qa": "https://qa.example.test/"}}


def write_docs():
    for rel, text in DOCS.items():
        path = config.WORKSPACE_ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def set_views(block):
    """Write the views block to the temp preferences file; None removes the file."""
    if block is None:
        config.PREFERENCES_FILE.unlink(missing_ok=True)
        return
    config.PREFERENCES_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.PREFERENCES_FILE.write_text(json.dumps({"views": block}), encoding="utf-8")
