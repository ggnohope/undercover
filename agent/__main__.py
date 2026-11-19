"""Run the UnderCover Agent on the claims named, or on every undecided claim."""

import sys
import uuid

from agent.main import request, run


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
    """Run the agent on each claim and print its decision."""
    for claim_id in claim_ids or undecided_claims():
        print(f"{claim_id}: working", flush=True)
        run(claim_id, str(uuid.uuid4()))
        claim = request("GET", f"/api/claims/{claim_id}").json()
        decision = claim["decision"]
        print(
            f"{claim_id}: {decision['decision']} ${decision['payout']:,.2f}"
            f" ({claim['status']}). {decision['reason']}",
            flush=True,
        )


if __name__ == "__main__":
    main(sys.argv[1:])
