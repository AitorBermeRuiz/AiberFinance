"""Whatever a caller sends that the OpenAPI document allows, the service answers what
the document says it answers, and never with a failure of its own (a 5xx)."""

from typing import Any

import pytest
import schemathesis
from conftest import CAPTURE_TOKEN
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, settings
from schemathesis.checks import not_a_server_error
from schemathesis.specs.openapi.checks import response_schema_conformance


@pytest.fixture
def documented_api(api: TestClient) -> schemathesis.BaseSchema:
    return schemathesis.openapi.from_asgi("/openapi.json", api.app)


schema = schemathesis.pytest.from_fixture("documented_api")


# One store for all the examples of an operation: what one leaves, the next may find.
@schema.parametrize()
@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_every_answer_is_documented_and_none_is_a_server_error(
    case: schemathesis.Case[Any],
) -> None:
    case.call_and_validate(
        # With the token: without it the capture door only ever answers 401.
        headers={"X-Api-Token": CAPTURE_TOKEN},
        checks=[not_a_server_error, response_schema_conformance],
    )
