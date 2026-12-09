"""OpenTelemetry SDK setup (Phase 4.3, goal.md §12) - a tracer provider
with a console exporter by default, and a context manager for the one
root span a pipeline run gets. Per-node child spans and migration.*
custom attributes are wired in separately (the next two commits).
"""

from collections.abc import Iterator
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource as OTelResource
from opentelemetry.sdk.trace import Span, TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor, SpanExporter

SERVICE_NAME = "skyhop"
RUN_SPAN_NAME = "skyhop.run"


def build_tracer_provider(exporter: SpanExporter | None = None) -> TracerProvider:
    """A fresh TracerProvider, not wired into the global OTel API. Tests
    use this directly (with an in-memory exporter) so they never depend on
    or mutate process-global tracer state."""
    resource = OTelResource.create({"service.name": SERVICE_NAME})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(SimpleSpanProcessor(exporter or ConsoleSpanExporter()))
    return provider


def configure() -> TracerProvider:
    """Sets the process-wide tracer provider once (idempotent - a repeat
    call reuses whatever is already configured). The real CLI/pipeline
    calls this; tests use build_tracer_provider() directly instead."""
    current = trace.get_tracer_provider()
    if isinstance(current, TracerProvider):
        return current
    provider = build_tracer_provider()
    trace.set_tracer_provider(provider)
    return provider


@contextmanager
def run_span(provider: TracerProvider) -> Iterator[Span]:
    """The one root span a pipeline run gets - every node's span (next
    commit) is a child of this."""
    tracer = provider.get_tracer(SERVICE_NAME)
    with tracer.start_as_current_span(RUN_SPAN_NAME) as span:
        yield span
