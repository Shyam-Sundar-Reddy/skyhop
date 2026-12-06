"""Opt-in LocalStack smoke test harness (phase.md Phase 2).

Not a required gate - terraform validate/plan (Phase 1) already is. These
tests only run when a LocalStack endpoint is explicitly configured, so a
plain `pytest` run never needs Docker, a LocalStack auth token, or network
access to anything.
"""

import os

import pytest

LOCALSTACK_ENDPOINT_ENV = "SKYHOP_LOCALSTACK_ENDPOINT"


def localstack_configured() -> bool:
    return bool(os.environ.get(LOCALSTACK_ENDPOINT_ENV))


requires_localstack = pytest.mark.skipif(
    not localstack_configured(),
    reason=f"set {LOCALSTACK_ENDPOINT_ENV} to run LocalStack smoke tests",
)


@pytest.fixture
def localstack_endpoint() -> str:
    return os.environ[LOCALSTACK_ENDPOINT_ENV]
