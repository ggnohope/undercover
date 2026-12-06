from decimal import Decimal

import httpx
import pytest

from agent.api import Backend, BackendError


def test_a_refusal_raises_with_the_backend_reason(api):
    with pytest.raises(BackendError) as error:
        api.get_claim("CLM-9999")
    assert error.value.status == 404
    assert error.value.detail == "CLM-9999 was not found"
    assert str(error.value) == "Error 404: CLM-9999 was not found"


def test_an_error_that_is_not_json_keeps_its_text():
    backend = Backend(
        httpx.Client(
            base_url="http://backend",
            transport=httpx.MockTransport(
                lambda _: httpx.Response(502, text="Bad gateway")
            ),
        )
    )
    with pytest.raises(BackendError, match="Error 502: Bad gateway"):
        backend.list_claims()


def test_amounts_are_sent_exactly(api):
    api.start_claim("CLM-1001")
    api.record_decision(
        "CLM-1001",
        {
            "decision": "approve",
            "payout": Decimal("420.10"),
            "reason": "Covered. The costs are paid.",
            "policy_section": "3. Trip Delay",
        },
    )
    assert api.pay_claim("CLM-1001", Decimal("420.10"))["amount"] == 420.1


def test_a_search_query_is_sent_as_a_parameter(api):
    assert api.search_documents("meals & receipts") == []
    assert api.search_documents("wild animals")


def test_connect():
    assert Backend.connect("http://backend:8000").client.base_url == (
        "http://backend:8000"
    )


def test_a_request_that_fails_validation_says_which_field_and_why(api):
    api.start_claim("CLM-1001")
    with pytest.raises(BackendError) as error:
        api.record_decision(
            "CLM-1001",
            {
                "decision": "decline",
                "payout": 0,
                "reason": "Not covered.",
                "policy_section": "9. General exclusions",
            },
        )
    assert error.value.detail == (
        "reason: Value error, The reason has 1 sentence; it needs two or three."
    )
