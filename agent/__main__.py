"""Run the UnderCover Agent over the queue, or on the claims named.

npm run agent                 works every undecided claim in one run
npm run agent -- --cap 5      works at most five claims, leaving the rest waiting
npm run agent -- CLM-1001     works the claims named, without the queue agent
"""

import argparse
import logging
import sys

from langchain_core.language_models import BaseChatModel

from agent.api import Backend
from agent.config import load_settings
from agent.harness import chat_model
from agent.workflow import decide_claim, run_queue, work_claims

UNDECIDED = {"waiting", "in_progress"}


def main(args: list[str], api: Backend, model: BaseChatModel) -> None:
    """Work the claims named, or run the queue agent with a cap."""
    parser = argparse.ArgumentParser(prog="npm run agent --")
    parser.add_argument("claim_ids", nargs="*", help="claims to work, such as CLM-1001")
    parser.add_argument("--cap", type=int, help="the most claims a queue run works")
    options = parser.parse_args(args)
    if options.claim_ids:
        for line in work_claims(api, model, options.claim_ids):
            print(line, flush=True)
        return
    undecided = [c for c in api.list_claims() if c["status"] in UNDECIDED]
    cap = options.cap or len(undecided)
    if cap == 0:
        print("No claims are waiting.")
        return
    summary = run_queue(
        api, model, cap, lambda claim_id: decide_claim(api, model, claim_id)
    )
    print(f"\n{summary}", flush=True)


if __name__ == "__main__":
    settings = load_settings()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # Keep the HTTP client's request lines out of the run's output.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    main(sys.argv[1:], Backend.connect(settings.backend_url), chat_model(settings))
