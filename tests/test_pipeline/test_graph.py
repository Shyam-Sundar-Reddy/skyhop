"""Phase 4.1 exit proof: the LangGraph pipeline must reach the exact same
result as Phases 1-3's direct, straight-line call path (parse -> map ->
emit -> report) on the real v0 fixture - the graph is a reshaping of that
pipeline, not a different one.
"""

from pathlib import Path

from skyhop.generate import emit
from skyhop.mapping import map_graph
from skyhop.pipeline import RunState, compile_graph
from skyhop.providers.gcp import parse_directory
from skyhop.report import build_report

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "v0-sample"


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def test_graph_runs_every_node_in_order(tmp_path: Path):
    compiled = compile_graph()
    out_dir = tmp_path / "out"

    final_state = compiled.invoke(
        RunState(source_dir=str(FIXTURE_DIR), out_dir=str(out_dir)), config=_config("run-order")
    )

    assert final_state["graph"] is not None
    assert final_state["mapping_result"] is not None
    assert final_state["report"] is not None
    assert len(final_state["written_paths"]) == 10


def test_graph_result_matches_the_direct_call_path(tmp_path: Path):
    direct_graph = parse_directory(FIXTURE_DIR)
    direct_result = map_graph(direct_graph)
    direct_report = build_report(direct_result)

    compiled = compile_graph()
    out_dir = tmp_path / "out"
    final_state = compiled.invoke(
        RunState(source_dir=str(FIXTURE_DIR), out_dir=str(out_dir)), config=_config("run-parity")
    )

    assert {m.source_id for m in final_state["mapping_result"].mapped} == {
        m.source_id for m in direct_result.mapped
    }
    assert final_state["mapping_result"].unsupported == direct_result.unsupported
    assert final_state["mapping_result"].gaps == direct_result.gaps
    assert final_state["report"] == direct_report


def test_cost_and_approve_nodes_are_pass_through_stubs(tmp_path: Path):
    out_dir = tmp_path / "out"
    state = RunState(source_dir=str(FIXTURE_DIR), out_dir=str(out_dir))

    from skyhop.pipeline.graph import approve, cost

    assert cost(state) == {}
    assert approve(state) == {}


def test_generate_actually_writes_the_terraform_files(tmp_path: Path):
    out_dir = tmp_path / "out"
    compiled = compile_graph()

    final_state = compiled.invoke(
        RunState(source_dir=str(FIXTURE_DIR), out_dir=str(out_dir)), config=_config("run-write")
    )

    written = list(out_dir.glob("*.tf"))
    assert len(written) == 10
    assert {str(p) for p in written} == set(final_state["written_paths"])


def test_emit_called_directly_matches_the_graphs_generate_node(tmp_path: Path):
    direct_result = map_graph(parse_directory(FIXTURE_DIR))
    direct_written = {p.name for p in emit(direct_result.mapped, tmp_path / "direct")}

    compiled = compile_graph()
    final_state = compiled.invoke(
        RunState(source_dir=str(FIXTURE_DIR), out_dir=str(tmp_path / "graph")),
        config=_config("run-emit-parity"),
    )
    graph_written = {Path(p).name for p in final_state["written_paths"]}

    assert direct_written == graph_written
