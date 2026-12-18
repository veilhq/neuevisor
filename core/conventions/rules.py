"""Convention tables derived from the template files.

The values are plain containers that reload() updates in place, so modules that
imported them keep seeing current data.
"""

import config
from core.conventions.loader import TemplateError, TemplateSpec, load_template

# Work item kind -> template file. Order is the order shown in error messages.
KIND_TEMPLATES = {
    "story": "work-item-template.md",
    "spike": "work-item-spike-template.md",
    "bug": "work-item-bug-template.md",
}
DOC_TEMPLATES = {
    "idea": "idea-template.md",
    "adr": "adr-template.md",
    "document": "hyperspace-document-template.md",
}
# Templates that are loaded and available but not enforced by validation.
UNENFORCED_TEMPLATES = ("goal-template.md", "design-template.md", "tracking-template.md")

WORK_ITEM_KINDS: list[str] = []
VALID_TRANSITIONS: dict[str, set[str]] = {}
VALID_HORIZONS: list[str] = []
KIND_REQUIRED_SECTIONS: dict[str, list[str]] = {}
REQUIRED_SECTIONS: dict[str, list[str]] = {}
TEMPLATE_PROJECTS: list[str] = []

# Legacy section names that satisfy a required section.
SECTION_ALIASES = {
    "concept": {"purpose", "overview", "idea", "vision", "proposal", "proposed approach", "background"},
}

# Documents that validation never checks.
VALIDATION_SKIP_DIRS = {"templates", ".external", ".hypervisor", ".neuevisor"}
VALIDATION_SKIP_FILES = {"_conventions.md", "_index.md", "_readme.md", "_meta.md"}
VALIDATION_SKIP_PATHS = {
    "context/ui-ux-consistency-content.md",
    "context/ui-ux-core-standards.md",
    "context/ui-ux-interaction-patterns.md",
}

_specs: dict[str, TemplateSpec] = {}


def _replace(target, new):
    if isinstance(target, dict):
        target.clear()
        target.update(new)
    else:
        target[:] = list(new)


def _transitions(statuses: list[str]) -> dict[str, set[str]]:
    """Each status may advance to any later one; the last is immutable."""
    return {s: set(statuses[i + 1:]) for i, s in enumerate(statuses)}


def reload(directory=None) -> dict[str, TemplateSpec]:
    """Read the templates and refresh every table; a missing file falls back to the built-in template."""
    base = directory or config.TEMPLATES_DIR
    names = list(KIND_TEMPLATES.values()) + list(DOC_TEMPLATES.values()) + list(UNENFORCED_TEMPLATES)
    specs = {n: load_template(base, n) for n in names}
    story = specs[KIND_TEMPLATES["story"]]
    _specs.clear()
    _specs.update(specs)
    _replace(WORK_ITEM_KINDS, KIND_TEMPLATES.keys())
    _replace(VALID_TRANSITIONS, _transitions(story.options("Status")))
    _replace(VALID_HORIZONS, story.options("Horizon"))
    _replace(TEMPLATE_PROJECTS, story.options("Project"))
    _replace(KIND_REQUIRED_SECTIONS, {k: specs[v].required_sections() for k, v in KIND_TEMPLATES.items()})
    _replace(REQUIRED_SECTIONS, {
        "idea": specs[DOC_TEMPLATES["idea"]].required_sections(),
        "work-item": KIND_REQUIRED_SECTIONS["story"],
        "adr": specs[DOC_TEMPLATES["adr"]].required_sections(),
    })
    return specs


def spec_for(name: str) -> TemplateSpec:
    """The parsed template for a file name such as 'idea-template.md'."""
    if not _specs:
        reload()
    if name not in _specs:
        raise TemplateError(f"unknown template: {name}")
    return _specs[name]


def required_for(kind_or_type: str) -> list[str]:
    """Required section titles (original casing) for a work item kind, 'idea' or 'adr'."""
    fname = KIND_TEMPLATES.get(kind_or_type) or DOC_TEMPLATES.get(kind_or_type)
    if fname is None:
        return []
    return [s.title for s in spec_for(fname).sections if s.required]


reload()
