"""Run the UnderCover Agent over the queue, or on the claims named.

npm run agent                 works every undecided claim in one run
npm run agent -- --cap 5      works at most five claims, leaving the rest waiting
npm run agent -- CLM-1001     works the claims named, without the queue agent
"""

import argparse
import sys
import uuid

from agent.main import request, work_claim
from agent.queue import run_queue


def undecided_claims() -> list[str]:
    """Return the ids of the claims with no decision, including any a stopped run
    left in progress, in queue order."""
    claims = request("GET", "/api/claims").json()
    return [
        claim["claim_id"]
        for claim in claims
        if claim["status"] in {"waiting", "in_progress"}
    ]


def main(args: list[str]) -> None:
    """Work the claims named, or run the queue agent with a cap."""
    parser = argparse.ArgumentParser(prog="npm run agent --")
    parser.add_argument("claim_ids", nargs="*", help="claims to work, such as CLM-1001")
    parser.add_argument("--cap", type=int, help="the most claims a queue run works")
    options = parser.parse_args(args)
    for claim_id in options.claim_ids:
        print(f"{claim_id}: working", flush=True)
        print(work_claim(claim_id), flush=True)
    if options.claim_ids:
        return
    cap = options.cap or len(undecided_claims())
    if cap == 0:
        print("No claims are waiting.")
        return
    print(f"\n{run_queue(cap, str(uuid.uuid4()))}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
