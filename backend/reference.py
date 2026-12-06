"""Reference data that does not change while the backend runs: the plans, the
handlers, the payout limit and the agent's instructions, each loaded once."""

from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

from backend import db
from backend.errors import NotFound

INSTRUCTIONS = Path(__file__).parent / "instructions"


@cache
def plans() -> dict[str, dict[str, Any]]:
    return {plan["plan"]: plan for plan in db.load("plans.json")["plans"]}


@cache
def add_ons() -> dict[str, dict[str, Any]]:
    return {add_on["add_on"]: add_on for add_on in db.load("plans.json")["add_ons"]}


@cache
def handlers() -> dict[str, dict[str, Any]]:
    return {handler["handler_id"]: handler for handler in db.load("handlers.json")}


@cache
def approval_limit() -> Decimal:
    """The largest payout that needs no handler's sign-off."""
    return Decimal(str(db.load("company.json")["payout_approval_limit"]))


def instructions(name: str) -> str:
    """Return a set of the agent's instructions, read from disk each time so that
    an edit shows without a restart."""
    names = {path.stem for path in INSTRUCTIONS.glob("*.md")}
    if name not in names:
        raise NotFound(f"No instructions called {name}")
    return (INSTRUCTIONS / f"{name}.md").read_text(encoding="utf-8")
