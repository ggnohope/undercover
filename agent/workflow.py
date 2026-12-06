"""How UnderCover uses the harness: a fresh claim agent decides each claim, and
a queue agent works the queue in one run. The rules for what a failure means for
a claim or a run are the backend's; this module reports what happened."""

import logging
from collections.abc import Callable

from langchain_core.language_models import BaseChatModel

from agent.api import JSON, Backend, BackendError
from agent.harness import AgentSpec, StepRecorder, run_agent, shorten
from agent.tools import (
    CLAIM_TOOLS,
    QUEUE_TOOLS,
    TOOL_ERRORS,
    ClaimContext,
    QueueContext,
    work_in_run,
)

logger = logging.getLogger(__name__)

# A claim agent that takes more steps than this is stuck, and the claim fails.
CLAIM_STEP_LIMIT = 60
# A queue run takes a few steps for each claim (start it, work it, tick it off),
# with room for retries and the summary.
QUEUE_STEPS_PER_CLAIM = 10
QUEUE_BASE_STEPS = 50
ERROR_LENGTH = 200

RELEASED = {
    "requeued": "{claim_id}: failed ({error}), back in the queue",
    "referred": "{claim_id}: failed twice ({error}), referred for a handler",
}


def dollars(amount: float) -> str:
    """Format an amount in US dollars, such as $1,250.00."""
    return f"${amount:,.2f}"


def outcome(claim: JSON) -> str:
    """Describe a decided claim in one line."""
    decision = claim["decision"]
    return (
        f"{claim['claim_id']}: {decision['decision']} {dollars(decision['payout'])}"
        f" ({claim['status']})"
    )


def record_claim_step(context: ClaimContext, text: str) -> None:
    context.api.record_step(context.claim_id, text)


def log_step(_: QueueContext, text: str) -> None:
    logger.info(text)


def decide_claim(api: Backend, model: BaseChatModel, claim_id: str) -> str:
    """Run a fresh claim agent on a claim in progress, close its work through the
    backend, and return the outcome in one line."""
    spec = AgentSpec(
        model=model,
        instructions=api.get_instructions("claim"),
        tools=CLAIM_TOOLS,
        context_schema=ClaimContext,
        middleware=[StepRecorder(record_claim_step), TOOL_ERRORS],
        step_limit=CLAIM_STEP_LIMIT,
    )
    error = run_agent(
        spec, f"Please decide claim {claim_id}.", ClaimContext(api, claim_id)
    )
    if error is None:
        return outcome(api.finish_claim(claim_id))
    reason = shorten(f"{type(error).__name__}: {error}", ERROR_LENGTH)
    released = api.release_claim(claim_id, reason)
    if released["outcome"] == "already_decided":
        return f"{outcome(released['claim'])}, then failed ({reason})"
    return RELEASED[released["outcome"]].format(claim_id=claim_id, error=reason)


def release_stopped_claims(api: Backend) -> None:
    """Release the claims a stopped run left in progress, before a new run."""
    for claim in api.release_stopped_claims():
        logger.info(
            "%s: left in progress by a stopped run, now %s",
            claim["claim_id"],
            claim["status"],
        )


def work_claims(api: Backend, model: BaseChatModel, claim_ids: list[str]) -> list[str]:
    """Work the named claims one by one, each with a fresh claim agent, and
    return a line for each."""
    release_stopped_claims(api)
    lines = []
    for claim_id in claim_ids:
        try:
            api.start_claim(claim_id)
        except BackendError as error:
            lines.append(f"{claim_id}: not started ({error.detail})")
            continue
        lines.append(decide_claim(api, model, claim_id))
    return lines


def queue_step_limit(cap: int) -> int:
    return QUEUE_STEPS_PER_CLAIM * cap + QUEUE_BASE_STEPS


def run_queue(
    api: Backend, model: BaseChatModel, cap: int, work: Callable[[str], str]
) -> str:
    """Run the queue agent over the waiting claims, working at most cap claims
    with work, and return the run's summary. If the queue agent stops before it
    finishes the run, the harness works the claims it missed and finishes it."""
    release_stopped_claims(api)
    context = QueueContext(api, api.create_run(cap)["run_id"], work)
    spec = AgentSpec(
        model=model,
        instructions=api.get_instructions("queue"),
        tools=QUEUE_TOOLS,
        context_schema=QueueContext,
        middleware=[StepRecorder(log_step), TOOL_ERRORS],
        step_limit=queue_step_limit(cap),
    )
    error = run_agent(spec, f"Please work the queue, at most {cap} claims.", context)
    summary = api.get_run(context.run_id)["summary"]
    if summary is None:
        summary = finish_left_run(context, error)
    return summary


def finish_left_run(context: QueueContext, error: Exception | None) -> str:
    """Work the claims the queue agent missed, then finish its run with a
    summary that says so."""
    lines = []
    while missed := context.api.list_missed_claims(context.run_id):
        for claim_id in missed:
            line = work_in_run(context, claim_id)
            logger.info(line)
            lines.append(line)
    stopped = f" ({type(error).__name__}: {error})" if error else ""
    worked = (
        f" The harness worked the claims it missed: {'; '.join(lines)}."
        if lines
        else " No claim within the cap was missed."
    )
    summary = f"The queue agent stopped before finishing the run{stopped}.{worked}"
    context.api.finish_run(context.run_id, summary)
    return summary
