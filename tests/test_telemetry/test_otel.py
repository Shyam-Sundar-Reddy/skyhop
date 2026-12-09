from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from skyhop.telemetry.otel import RUN_SPAN_NAME, SERVICE_NAME, build_tracer_provider, run_span


def test_run_span_creates_one_root_span_named_skyhop_run():
    exporter = InMemorySpanExporter()
    provider = build_tracer_provider(exporter)

    with run_span(provider, run_id="run-1"):
        pass

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    assert spans[0].name == RUN_SPAN_NAME
    assert spans[0].parent is None


def test_run_span_carries_the_migration_run_attributes():
    exporter = InMemorySpanExporter()
    provider = build_tracer_provider(exporter)

    with run_span(provider, run_id="run-42", source_provider="gcp", target_provider="aws"):
        pass

    attrs = exporter.get_finished_spans()[0].attributes
    assert attrs["migration.run_id"] == "run-42"
    assert attrs["migration.source_provider"] == "gcp"
    assert attrs["migration.target_provider"] == "aws"


def test_build_tracer_provider_sets_the_service_name_resource():
    provider = build_tracer_provider(InMemorySpanExporter())

    assert provider.resource.attributes["service.name"] == SERVICE_NAME


def test_configure_is_idempotent():
    from skyhop.telemetry.otel import configure

    first = configure()
    second = configure()

    assert first is second
    assert isinstance(first, TracerProvider)
