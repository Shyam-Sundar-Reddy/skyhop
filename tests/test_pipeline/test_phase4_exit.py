"""Phase 4 exit test (phase.md): the whole phase running together against
the real v0 fixture - LangGraph pipeline, checkpointing, and OpenTelemetry
tracing, with a real terraform validate/plan when terraform is available.
Plays the same role for Phase 4 that test_v0_engine.py played for Phase 1.

Known, deliberately-deferred gap: LangGraph's checkpoint serializer warns
that it's deserializing our custom pydantic types (ResourceGraph,
MappingResult) via an "unregistered type" fallback that "will be blocked
in a future version." Not fixed here - it's a forward-compat warning, not
a current failure, and registering allowed_msgpack_modules is a
later-phase concern once a persistent (non-MemorySaver) checkpointer is
actually in play.
"""

import glob
import os
import shutil
from pathlib import Path

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from skyhop.generate import checkov, tflint
from skyhop.pipeline import RunState, compile_graph
from skyhop.pipeline.graph import NODES
from skyhop.telemetry.otel import build_tracer_provider, run_span

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "v0-sample"


def _find_terraform() -> str | None:
    found = shutil.which("terraform")
    if found:
        return found
    winget_glob = os.path.expandvars(
        r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Hashicorp.Terraform_*\terraform.exe"
    )
    matches = glob.glob(winget_glob)
    return matches[0] if matches else None


def test_full_pipeline_runs_checkpointed_and_traced_against_the_real_fixture(tmp_path: Path):
    exporter = InMemorySpanExporter()
    provider = build_tracer_provider(exporter)
    compiled = compile_graph(tracer_provider=provider)  # default MemorySaver checkpointer
    out_dir = tmp_path / "out"
    config = {"configurable": {"thread_id": "phase4-exit"}}

    with run_span(provider, run_id="phase4-exit"):
        final_state = compiled.invoke(
            RunState(source_dir=str(FIXTURE_DIR), out_dir=str(out_dir)), config=config
        )

    # the real rule engine, end to end through the graph.
    assert final_state["mapping_result"].unsupported == []
    assert final_state["mapping_result"].gaps == []
    assert len(final_state["mapping_result"].mapped) == 10
    assert len(final_state["written_paths"]) == 10
    assert "# Migration Report" in final_state["report"]

    # checkpointing: the run's final state is retrievable from the
    # checkpointer by its thread_id after the run completes.
    snapshot = compiled.get_state(config)
    assert snapshot.values["mapping_result"] is not None
    assert len(snapshot.values["written_paths"]) == 10

    # telemetry: the full span tree, root included, actually got recorded.
    spans = exporter.get_finished_spans()
    names = {s.name for s in spans}
    assert "skyhop.run" in names
    for node_name, _ in NODES:
        assert f"skyhop.node.{node_name}" in names
    run = next(s for s in spans if s.name == "skyhop.run")
    assert run.attributes["migration.run_id"] == "phase4-exit"

    # informational only, per goal.md's "zero findings, or an explained
    # exception" - same posture test_v0_engine.py takes, just run here so
    # the full gate completes without crashing.
    assert tflint(out_dir).name == "tflint"
    assert checkov(out_dir).name == "checkov"


@pytest.mark.skipif(_find_terraform() is None, reason="terraform is not installed/on PATH")
def test_full_pipeline_passes_real_terraform_validate_and_plan(tmp_path: Path):
    compiled = compile_graph()
    out_dir = tmp_path / "out"
    config = {"configurable": {"thread_id": "phase4-exit-tf"}}

    final_state = compiled.invoke(
        RunState(source_dir=str(FIXTURE_DIR), out_dir=str(out_dir)), config=config
    )

    assert final_state["validation"] is not None
    assert final_state["validation"].passed, final_state["validation"].output
