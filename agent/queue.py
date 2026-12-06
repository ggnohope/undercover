"""The UnderCover Agent's queue agent, which works the whole queue in one run."""

import json
import threading
from typing import Any, Literal

import httpx
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel

from agent.main import describe, get, model, request, work_claim

# LangChain runs the tool calls of one reply in parallel, but claims are worked
# one at a time, to stay within the model provider's rate limits.
LOCK = threading.Lock()

CLAIM_FIELDS = [
    "claim_id",
    "claim_type",
    "summary",
    "amount_claimed",
    "submitted_on",
    "failures",
]
TodoStatus = Literal["to_do", "in_progress", "done", "left_for_handler"]


class Todo(BaseModel):
    content: str
    status: TodoStatus


def waiting_claims() -> list[dict[str, Any]]:
    """Return the claims waiting in the queue, in queue order."""
    return [
        claim
        for claim in request("GET", "/api/claims").json()
        if claim["status"] == "waiting"
    ]


def release_stopped_claims() -> list[str]:
    """Count a claim left in progress by a run that stopped as a failure of that
    claim, so that no claim stays stuck, and return a line for each."""
    lines = []
    for claim in request("GET", "/api/claims").json():
        if claim["status"] == "in_progress":
            claim_id = claim["claim_id"]
            response = request(
                "POST",
                f"/api/claims/{claim_id}/release",
                {"error": "The previous run stopped while working on this claim"},
            )
            response.raise_for_status()
            lines.append(
                f"{claim_id}: left in progress by a stopped run, now "
                f"{response.json()['status']}"
            )
    return lines


class Run:
    """One run of the queue agent: its cap, the claims it has worked and its
    summary once it is finished."""

    def __init__(self, cap: int) -> None:
        response = request("POST", "/api/runs", {"cap": cap})
        response.raise_for_status()
        self.run_id: int = response.json()["run_id"]
        self.cap = cap
        self.worked: list[str] = []
        self.summary: str | None = None

    def work(self, claim_id: str) -> str:
        """Work one claim with a fresh claim agent, within the cap."""
        with LOCK:
            status = get(claim_id)["status"]
            if status != "waiting":
                return f"{claim_id} is {status}, not waiting, so it was not worked."
            if claim_id not in self.worked and len(self.worked) >= self.cap:
                return (
                    f"The run is capped at {self.cap} claims and has worked "
                    f"{', '.join(self.worked)}, so {claim_id} stays in the queue."
                )
            if claim_id not in self.worked:
                self.worked.append(claim_id)
            return work_claim(claim_id)

    def missed(self) -> list[str]:
        """Return the claims still waiting that the run should work: its own claims
        that went back to the queue, and new ones while there is room in the cap."""
        waiting = [claim["claim_id"] for claim in waiting_claims()]
        retries = [claim_id for claim_id in self.worked if claim_id in waiting]
        room = self.cap - len(self.worked)
        new = [claim_id for claim_id in waiting if claim_id not in self.worked]
        return retries + new[:room]

    def close(self, summary: str) -> None:
        """Finish the run with its summary."""
        request(
            "POST", f"/api/runs/{self.run_id}/finish", {"summary": summary}
        ).raise_for_status()
        self.summary = summary

    def finish(self, summary: str) -> str:
        """Finish the run, unless it has missed a claim."""
        missed = self.missed()
        if missed:
            return (
                "Not finished. These claims are waiting within the cap: "
                f"{', '.join(missed)}. Work them, then finish."
            )
        self.close(summary)
        return "Finished."


def saved(response: httpx.Response, done: str) -> str:
    """Return the backend's error, or a short confirmation that keeps the queue
    agent's context small."""
    if response.is_error:
        return f"Error {response.status_code}: {response.text}"
    return done


def queue_tools(run: Run) -> list[BaseTool]:
    """Return the queue agent's tools for one run."""

    @tool
    def list_waiting_claims() -> str:
        """List the claims waiting in the queue, each with its id, type, summary,
        amount claimed, submitted date and earlier failures."""
        return json.dumps(
            [{key: claim[key] for key in CLAIM_FIELDS} for claim in waiting_claims()]
        )

    @tool
    def write_todos(todos: list[Todo]) -> str:
        """Write the run's to-do list, replacing the one before. Each item has its
        content and a status: to_do, in_progress, done or left_for_handler."""
        response = request(
            "PUT",
            f"/api/runs/{run.run_id}/todos",
            {"todos": [todo.model_dump() for todo in todos]},
        )
        return saved(response, f"Saved {len(todos)} items.")

    @tool
    def update_todo(number: int, status: TodoStatus) -> str:
        """Set the status of one item on the run's to-do list, by its number."""
        response = request(
            "POST", f"/api/runs/{run.run_id}/todos/{number}", {"status": status}
        )
        return saved(response, f"Item {number} is {status}.")

    @tool("work_claim")
    def work(claim_id: str) -> str:
        """Hand one waiting claim to a fresh claim agent, which decides it, and get
        back one line: the decision and payout, or what went wrong."""
        return run.work(claim_id)

    @tool
    def finish_run(summary: str) -> str:
        """Finish the run with a short summary for the handlers. It is refused while
        a claim within the cap is still waiting."""
        return run.finish(summary)

    return [list_waiting_claims, write_todos, update_todo, work, finish_run]


def step_limit(cap: int) -> int:
    """Return enough graph steps for a run of this cap, with room for retries."""
    return 10 * cap + 50


def run_queue(cap: int, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the queue agent over the waiting claims, working at most cap claims,
    and return the run's summary."""
    for line in release_stopped_claims():
        print(line, flush=True)
    run = Run(cap)
    instructions = request("GET", "/api/instructions/queue").text
    agent = create_agent(
        llm or model(), tools=queue_tools(run), system_prompt=instructions
    )
    stopped = ""
    try:
        for update in agent.stream(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": f"Please work the queue, at most {cap} claims.",
                    }
                ]
            },
            config={
                "configurable": {"thread_id": thread_id},
                "recursion_limit": step_limit(cap),
            },
            stream_mode="updates",
        ):
            for state in update.values():
                for message in state["messages"]:
                    for text in describe(message):
                        print(text, flush=True)
    # A failing queue agent must not leave the run open: the harness finishes it.
    except Exception as error:
        stopped = f" ({type(error).__name__}: {error})"
        print(f"The queue agent failed{stopped}", flush=True)
    if run.summary is None:
        lines = [run.work(claim_id) for claim_id in run.missed()]
        for line in lines:
            print(line, flush=True)
        worked = (
            f" The harness worked the claims it missed: {'; '.join(lines)}."
            if lines
            else " No claim within the cap was missed."
        )
        run.close(f"The queue agent stopped before finishing the run{stopped}.{worked}")
    return run.summary or ""
