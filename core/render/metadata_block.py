"""Remove the document head (title, description, metadata list) from rendered markup; the reader draws its own header."""

import re

HEAD = re.compile(
    r'^\s*<h1\b[^>]*>.*?</h1>\s*'
    r'(?:(?:<p>(?:(?!</p>).)*</p>\s*)?'
    r'(?:<ul>\s*(?:<li>[^<]*?:.*?</li>\s*)+</ul>|(?:<p>[A-Z][a-z]+:\s*.+?</p>\s*)+))?',
    re.DOTALL)


def extract_metadata_block(html: str) -> str:
    """Drop the leading H1 and, when a metadata list follows, the description paragraph and the list."""
    return HEAD.sub("", html, count=1)
