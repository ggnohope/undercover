"""The API's reference routes: health, the documents, the agent's instructions
and the handlers. None of them touches the database."""

from typing import Any

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from backend import documents, reference
from backend.schemas import (
    Handler,
    Health,
    SearchHit,
    Section,
)

router = APIRouter()


@router.get("/api/health", operation_id="health", response_model=Health)
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@router.get(
    "/api/documents/{document}",
    operation_id="list_sections",
    response_model=list[Section],
)
def list_sections(document: str) -> list[dict[str, str]]:
    """List the numbered sections of policy_wording or claims_manual."""
    return documents.contents(document)


@router.get(
    "/api/documents/{document}/sections/{number}",
    operation_id="read_section",
    response_class=PlainTextResponse,
)
def read_section(document: str, number: str) -> str:
    """Read one numbered section of a document as Markdown."""
    return documents.section(document, number)["text"]


@router.get(
    "/api/search", operation_id="search_documents", response_model=list[SearchHit]
)
def search_documents(query: str) -> list[dict[str, Any]]:
    """Find paragraphs in the policy wording and claims manual with the query."""
    return documents.search(query)


@router.get(
    "/api/instructions/{name}",
    operation_id="get_instructions",
    response_class=PlainTextResponse,
)
def get_instructions(name: reference.InstructionsName) -> str:
    """Get the agent's instructions for the queue or for a claim, as Markdown."""
    return reference.instructions(name)


@router.get("/api/handlers", operation_id="list_handlers", response_model=list[Handler])
def list_handlers() -> list[dict[str, Any]]:
    """List the claims handlers who can sign off payouts."""
    return list(reference.handlers().values())
