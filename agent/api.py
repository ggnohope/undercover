"""The UnderCover backend's API, as the agent uses it. This is the only module
that knows the backend's address and paths."""

from decimal import Decimal
from typing import Any

import httpx
from pydantic_core import to_jsonable_python

JSON = dict[str, Any]


class BackendError(Exception):
    """The backend refused a request."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(f"Error {status}: {detail}")
        self.status = status
        self.detail = detail


def error_detail(response: httpx.Response) -> str:
    """Return why the backend refused a request. A request that failed
    validation lists each field with what was wrong with it."""
    if response.headers.get("content-type") != "application/json":
        return response.text
    detail = response.json()["detail"]
    if isinstance(detail, list):
        return "; ".join(
            f"{'.'.join(map(str, error['loc'][1:]))}: {error['msg']}"
            for error in detail
        )
    return detail


class Backend:
    """A client for the UnderCover backend, with one method per operation."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    @classmethod
    def connect(cls, url: str) -> "Backend":
        return cls(httpx.Client(base_url=url, timeout=30))

    def send(
        self,
        method: str,
        path: str,
        body: JSON | None = None,
        params: dict[str, str] | None = None,
    ) -> httpx.Response:
        response = self.client.request(
            method, path, json=to_jsonable_python(body), params=params
        )
        if response.is_error:
            raise BackendError(response.status_code, error_detail(response))
        return response

    def list_claims(self) -> list[JSON]:
        return self.send("GET", "/api/claims").json()

    def get_claim(self, claim_id: str) -> JSON:
        return self.send("GET", f"/api/claims/{claim_id}").json()

    def get_policy(self, policy_id: str) -> JSON:
        return self.send("GET", f"/api/policies/{policy_id}").json()

    def get_claim_history(self, customer_id: str) -> list[JSON]:
        return self.send("GET", f"/api/customers/{customer_id}/claim-history").json()

    def list_sections(self, document: str) -> list[JSON]:
        return self.send("GET", f"/api/documents/{document}").json()

    def read_section(self, document: str, number: int) -> str:
        return self.send("GET", f"/api/documents/{document}/sections/{number}").text

    def search_documents(self, query: str) -> list[JSON]:
        return self.send("GET", "/api/search", params={"query": query}).json()

    def get_instructions(self, name: str) -> str:
        return self.send("GET", f"/api/instructions/{name}").text

    def start_claim(self, claim_id: str) -> None:
        self.send("POST", f"/api/claims/{claim_id}/start")

    def record_step(self, claim_id: str, text: str) -> None:
        self.send("POST", f"/api/claims/{claim_id}/steps", {"text": text})

    def record_read(self, claim_id: str, document: str, number: int) -> None:
        self.send(
            "POST",
            f"/api/claims/{claim_id}/reads",
            {"document": document, "number": str(number)},
        )

    def record_decision(self, claim_id: str, decision: JSON) -> JSON:
        """Record a decision: its kind, payout, reason and policy section."""
        return self.send("POST", f"/api/claims/{claim_id}/decision", decision).json()

    def pay_claim(self, claim_id: str, amount: Decimal) -> JSON:
        return self.send(
            "POST", f"/api/claims/{claim_id}/payment", {"amount": amount}
        ).json()

    def finish_claim(self, claim_id: str) -> JSON:
        return self.send("POST", f"/api/claims/{claim_id}/finish").json()

    def release_claim(self, claim_id: str, error: str) -> JSON:
        return self.send(
            "POST", f"/api/claims/{claim_id}/release", {"error": error}
        ).json()

    def release_stopped_claims(self) -> list[JSON]:
        return self.send("POST", "/api/claims/release-stopped").json()

    def create_run(self, cap: int) -> JSON:
        return self.send("POST", "/api/runs", {"cap": cap}).json()

    def get_run(self, run_id: int) -> JSON:
        return self.send("GET", f"/api/runs/{run_id}").json()

    def start_run_claim(self, run_id: int, claim_id: str) -> None:
        self.send("POST", f"/api/runs/{run_id}/claims/{claim_id}")

    def list_missed_claims(self, run_id: int) -> list[str]:
        return self.send("GET", f"/api/runs/{run_id}/missed").json()

    def plan_run(self, run_id: int, claim_ids: list[str]) -> JSON:
        return self.send(
            "PUT", f"/api/runs/{run_id}/todos", {"claim_ids": claim_ids}
        ).json()

    def finish_run(self, run_id: int, summary: str) -> JSON:
        return self.send(
            "POST", f"/api/runs/{run_id}/finish", {"summary": summary}
        ).json()
