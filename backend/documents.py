"""The policy wording and the claims manual, split into numbered sections."""

import re
from typing import Any

from backend import db

FILES = {"policy_wording": "policy_wording.md", "claims_manual": "claims_manual.md"}
HEADING = re.compile(r"^## (\d+)\. (.+)$", re.MULTILINE)
SEARCH_LIMIT = 10


def split(text: str) -> dict[str, dict[str, str]]:
    """Split a document at its numbered headings, leaving out the text before
    the first one."""
    headings = list(HEADING.finditer(text))
    ends = [heading.start() for heading in headings[1:]] + [len(text)]
    return {
        heading[1]: {
            "number": heading[1],
            "title": heading[2],
            "text": text[heading.start() : end].strip(),
        }
        for heading, end in zip(headings, ends, strict=True)
    }


SECTIONS = {
    document: split((db.DATA / name).read_text(encoding="utf-8"))
    for document, name in FILES.items()
}


def search(query: str) -> list[dict[str, Any]]:
    """Return the paragraphs of either document that contain the query, ignoring
    case, up to the search limit."""
    found = [
        {
            "document": document,
            "number": section["number"],
            "title": section["title"],
            "text": paragraph,
        }
        for document, sections in SECTIONS.items()
        for section in sections.values()
        for paragraph in section["text"].split("\n\n")
        if query.lower() in paragraph.lower()
    ]
    return found[:SEARCH_LIMIT]
