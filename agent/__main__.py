"""Run the UnderCover Agent on the claims named, or on every undecided claim."""

import sys

from agent.main import request, work_claim


def undecided_claims() -> list[str]:
    """Return the ids of the claims with no decision, including any a failed run
    left in progress, in queue order."""
    claims = request("GET", "/api/claims").json()
    return [
        claim["claim_id"]
        for claim in claims
        if claim["status"] in {"waiting", "in_progress"}
    ]


def main(claim_ids: list[str]) -> None:
    """Work each claim and print its outcome."""
    for claim_id in claim_ids or undecided_claims():
        print(f"{claim_id}: working", flush=True)
        print(work_claim(claim_id), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
