"""Phase 4.2 exit proof: a run killed mid-graph resumes from its last
checkpoint without repeating completed nodes.

Simulates the "killed mid-graph" half with LangGraph's own
`interrupt_after` (the officially supported way to pause a compiled graph
deterministically, rather than actually crashing the process) and proves
the "without repeating completed nodes" half by counting real calls to
each node function across both the interrupted run and the resume.
"""

from pathlib import Path

import skyhop.pipeline.graph as graph_module
from skyhop.pipeline import RunState
from skyhop.pipeline.graph import build_graph

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "v0-sample"


def _counting_nodes(call_counts: dict) -> list:
    def counted(name, fn):
        def wrapped(state):
            call_counts[name] += 1
            return fn(state)

        return wrapped

    return [(name, counted(name, fn)) for name, fn in graph_module.NODES]


def test_resumed_run_does_not_repeat_nodes_completed_before_the_interrupt(
    tmp_path: Path, monkeypatch
):
    call_counts = dict.fromkeys([name for name, _ in graph_module.NODES], 0)
    monkeypatch.setattr(graph_module, "NODES", _counting_nodes(call_counts))

    from langgraph.checkpoint.memory import MemorySaver

    checkpointer = MemorySaver()
    compiled = build_graph().compile(checkpointer=checkpointer, interrupt_after=["map"])
    config = {"configurable": {"thread_id": "resume-test"}}
    out_dir = tmp_path / "out"
    initial_state = RunState(source_dir=str(FIXTURE_DIR), out_dir=str(out_dir))

    compiled.invoke(initial_state, config=config)
    # interrupted right after "map" - nothing past it should have run yet.
    assert call_counts["discover"] == 1
    assert call_counts["normalize"] == 1
    assert call_counts["map"] == 1
    assert call_counts["document"] == 0
    assert call_counts["generate"] == 0

    final_state = compiled.invoke(None, config=config)
    # resuming must not repeat discover/normalize/map.
    assert call_counts["discover"] == 1
    assert call_counts["normalize"] == 1
    assert call_counts["map"] == 1
    assert call_counts["document"] == 1
    assert call_counts["generate"] == 1
    assert final_state["report"] is not None
    assert len(final_state["written_paths"]) == 10


def test_two_different_thread_ids_do_not_share_checkpoint_state(tmp_path: Path):
    from langgraph.checkpoint.memory import MemorySaver

    compiled = build_graph().compile(checkpointer=MemorySaver())

    state_a = RunState(source_dir=str(FIXTURE_DIR), out_dir=str(tmp_path / "a"))
    state_b = RunState(source_dir=str(FIXTURE_DIR), out_dir=str(tmp_path / "b"))

    result_a = compiled.invoke(state_a, config={"configurable": {"thread_id": "thread-a"}})
    result_b = compiled.invoke(state_b, config={"configurable": {"thread_id": "thread-b"}})

    assert result_a["written_paths"] != result_b["written_paths"]
    assert len(result_a["written_paths"]) == 10
    assert len(result_b["written_paths"]) == 10
