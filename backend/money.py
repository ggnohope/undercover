"""Money in US dollars: whole cents inside the backend, and decimal dollars with
at most two places at the API."""

from decimal import Decimal
from typing import Annotated

from pydantic import Field, PlainSerializer

# Parsed as an exact decimal, so a payout is never compared as a float. JSON
# carries it as a number.
Money = Annotated[
    Decimal,
    Field(ge=0, max_digits=12, decimal_places=2),
    PlainSerializer(float, return_type=float, when_used="json"),
]


def to_cents(amount: Decimal) -> int:
    return int(amount * 100)


def from_cents(cents: int) -> Decimal:
    return Decimal(cents).scaleb(-2)


def dollars(amount: Decimal) -> str:
    """Format an amount, such as $1,250.00."""
    return f"${amount:,.2f}"
