"""The shared markdown engine instance."""

import markdown

MD = markdown.Markdown(
    extensions=[
        "fenced_code", "codehilite", "tables", "toc", "meta", "sane_lists",
        "pymdownx.tilde", "pymdownx.mark", "footnotes",
    ],
    extension_configs={
        "codehilite": {"css_class": "highlight", "guess_lang": False},
        "toc": {"permalink": False, "toc_depth": "2-3"},
        "pymdownx.tilde": {"subscript": False},
        "pymdownx.mark": {"smart_mark": False},
    },
)
