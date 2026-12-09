"""Phase 4.4 exit proof: the span tree carries goal.md §12's migration.*
custom attributes - run_id, source/target provider, resource_count,
rule_id, tier - with real values from a real run, not placeholders.

migration.cache_hit is deliberately not emitted: there is no real cache
anywhere in the v0 engine yet (goal.md's list anticipates one, e.g. for
Terraform MCP grounding or live GCP discovery in a later phase), and a
constant/fabricated value would be worse than leaving it out until there
is something real to report.
"""

from pathlib import Path

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from skyhop.pipeline import RunState, compile_graph
from skyhop.telemetry.otel import build_tracer_provider, run_span

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "v0-sample"


def _run(tmp_path: Path, run_id: str):
    exporter = InMemorySpanExporter()
    provider = build_tracer_provider(exporter)
    compiled = compile_graph(tracer_provider=provider)
    config = {"configurable": {"thread_id": run_id}}

    with run_span(provider, run_id=run_id):
        compiled.invoke(
            RunState(source_dir=str(FIXTURE_DIR), out_dir=str(tmp_path / "out")), config=config
        )

    return exporter.get_finished_spans()


def test_run_span_carries_run_id_and_provider_attributes(tmp_path: Path):
    spans = _run(tmp_path, "run-attrs")

    run = next(s for s in spans if s.name == "skyhop.run")
    assert run.attributes["migration.run_id"] == "run-attrs"
    assert run.attributes["migration.source_provider"] == "gcp"
    assert run.attributes["migration.target_provider"] == "aws"


def test_discover_span_carries_the_real_resource_count(tmp_path: Path):
    spans = _run(tmp_path, "run-count")

    discover_span = next(s for s in spans if s.name == "skyhop.node.discover")
    assert discover_span.attributes["migration.resource_count"] == 10


def test_map_span_records_one_event_per_resource_with_rule_id_and_tier(tmp_path: Path):
    spans = _run(tmp_path, "run-events")

    map_span = next(s for s in spans if s.name == "skyhop.node.map")
    assert len(map_span.events) == 10

    by_resource = {e.attributes["migration.resource_id"]: e for e in map_span.events}
    instance_event = by_resource["google_compute_instance.web"]
    assert instance_event.name == "migration.resource_mapped"
    assert instance_event.attributes["migration.rule_id"] == "gcp-compute-instance-to-aws-instance"
    assert instance_event.attributes["migration.tier"] == 2

    subnet_event = by_resource["google_compute_subnetwork.app"]
    assert subnet_event.attributes["migration.tier"] == 3

    vpc_event = by_resource["google_compute_network.vpc"]
    assert vpc_event.attributes["migration.tier"] == 1


def test_no_unsupported_events_for_the_real_v0_fixture(tmp_path: Path):
    spans = _run(tmp_path, "run-unsupported")

    map_span = next(s for s in spans if s.name == "skyhop.node.map")
    unsupported_events = [e for e in map_span.events if e.name == "migration.resource_unsupported"]
    assert unsupported_events == []
