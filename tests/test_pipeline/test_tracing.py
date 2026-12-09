"""Phase 4.3 (part 2) exit proof: every pipeline node gets its own child
span under the run's root span - the span tree mirrors the graph.
"""

from pathlib import Path

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from skyhop.pipeline import RunState, compile_graph
from skyhop.pipeline.graph import NODES
from skyhop.telemetry.otel import RUN_SPAN_NAME, build_tracer_provider, run_span

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "v0-sample"


def _run_graph_with_tracing(tmp_path: Path, exporter: InMemorySpanExporter):
    provider = build_tracer_provider(exporter)
    compiled = compile_graph(tracer_provider=provider)
    config = {"configurable": {"thread_id": "tracing-test"}}

    with run_span(provider, run_id="tracing-test"):
        compiled.invoke(
            RunState(source_dir=str(FIXTURE_DIR), out_dir=str(tmp_path / "out")), config=config
        )

    return exporter.get_finished_spans()


def test_every_node_gets_a_span(tmp_path: Path):
    spans = _run_graph_with_tracing(tmp_path, InMemorySpanExporter())

    names = {s.name for s in spans}
    assert RUN_SPAN_NAME in names
    for node_name, _ in NODES:
        assert f"skyhop.node.{node_name}" in names


def test_every_node_span_is_a_child_of_the_run_span(tmp_path: Path):
    spans = _run_graph_with_tracing(tmp_path, InMemorySpanExporter())

    run = next(s for s in spans if s.name == RUN_SPAN_NAME)
    node_spans = [s for s in spans if s.name != RUN_SPAN_NAME]

    assert len(node_spans) == len(NODES)
    for span in node_spans:
        assert span.parent is not None
        assert span.parent.span_id == run.context.span_id


def test_graph_run_without_any_tracer_provider_configured_still_works(tmp_path: Path):
    # compile_graph()/build_graph() with no tracer_provider falls back to
    # OTel's global default (a no-op when nothing has configured a real
    # provider) - a graph run must still succeed, it just records nothing.
    compiled = compile_graph()
    config = {"configurable": {"thread_id": "no-telemetry"}}

    final_state = compiled.invoke(
        RunState(source_dir=str(FIXTURE_DIR), out_dir=str(tmp_path / "out")), config=config
    )

    assert len(final_state["written_paths"]) == 10
