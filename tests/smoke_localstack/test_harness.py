"""Proves the opt-in harness itself works, independent of whether LocalStack
is actually configured on the machine running these tests. The real
apply/destroy-against-LocalStack test is Phase 2.2.
"""

from conftest import LOCALSTACK_ENDPOINT_ENV, localstack_configured, requires_localstack


def test_not_configured_by_default(monkeypatch):
    monkeypatch.delenv(LOCALSTACK_ENDPOINT_ENV, raising=False)

    assert localstack_configured() is False


def test_configured_when_endpoint_env_is_set(monkeypatch):
    monkeypatch.setenv(LOCALSTACK_ENDPOINT_ENV, "http://localhost:4566")

    assert localstack_configured() is True


@requires_localstack
def test_endpoint_fixture_returns_the_configured_value(localstack_endpoint):
    # Only runs when SKYHOP_LOCALSTACK_ENDPOINT is actually set - on a
    # plain `pytest` run with no LocalStack configured, this is skipped.
    assert localstack_endpoint.startswith("http")
