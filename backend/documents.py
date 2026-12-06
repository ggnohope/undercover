"""The policy wording and the claims manual, split into numbered sections."""

import re
from functools import cache
from typing import Any

from backend import db
from backend.errors import NotFound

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


@cache
def sections() -> dict[str, dict[str, dict[str, str]]]:
    """Return every document's sections by number, loaded once."""
    return {
        document: split((db.DATA / name).read_text(encoding="utf-8"))
        for document, name in FILES.items()
    }


def contents(document: str) -> list[dict[str, str]]:
    """Return the number and title of each section of a document."""
    if document not in sections():
        raise NotFound(f"{document} was not found")
    return [
        {"number": entry["number"], "title": entry["title"]}
        for entry in sections()[document].values()
    ]


def section(document: str, number: str) -> dict[str, str]:
    """Return one section of a document."""
    if number not in sections().get(document, {}):
        raise NotFound(f"Section {number} of {document} was not found")
    return sections()[document][number]


def search(query: str) -> list[dict[str, Any]]:
    """Return the paragraphs of either document that contain the query, ignoring
    case, up to the search limit."""
    found = [
        {
            "document": document,
            "number": entry["number"],
            "title": entry["title"],
            "text": paragraph,
        }
        for document, entries in sections().items()
        for entry in entries.values()
        for paragraph in entry["text"].split("\n\n")
        if query.lower() in paragraph.lower()
    ]
    return found[:SEARCH_LIMIT]
