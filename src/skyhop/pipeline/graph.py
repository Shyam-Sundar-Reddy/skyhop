"""LangGraph pipeline skeleton (Phase 4.1, goal.md §12) - wraps Phases 1-3's
parse -> map -> emit -> validate engine in an explicit graph instead of a
straight-line script: discover -> normalize -> map -> document -> cost ->
approve -> generate -> validate.

cost and approve are pass-through stubs until Phases 5-6 add real budget
estimation and a human-approval gate - they're wired into the graph's shape
now so later phases only need to fill in a node body, not reshape the
graph.
"""

from collections.abc import Callable

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

from skyhop.generate import emit, find_terraform, terraform_validate
from skyhop.mapping import map_graph
from skyhop.pipeline.state import RunState
from skyhop.providers.gcp import parse_directory
from skyhop.report import build_report
from skyhop.telemetry.otel import SERVICE_NAME


def discover(state: RunState) -> dict:
    graph = parse_directory(state.source_dir)
    trace.get_current_span().set_attribute("migration.resource_count", len(graph.resources))
    return {"graph": graph}


def normalize(state: RunState) -> dict:
    # v0's parser already normalizes GCP attributes into the canonical
    # Resource shape (goal.md §6) - nothing left to do until live discovery
    # (Phase 5) needs real cleanup/dedup across multiple sources.
    return {}


def map_resources(state: RunState) -> dict:
    result = map_graph(state.graph)
    span = trace.get_current_span()
    for mapped in result.mapped:
        span.add_event(
            "migration.resource_mapped",
            attributes={
                "migration.resource_id": mapped.source_id,
                "migration.rule_id": mapped.rule_id,
                "migration.tier": mapped.tier,
            },
        )
    for source_id in result.unsupported:
        span.add_event(
            "migration.resource_unsupported",
            attributes={"migration.resource_id": source_id, "migration.tier": 4},
        )
    return {"mapping_result": result}


def document(state: RunState) -> dict:
    return {"report": build_report(state.mapping_result)}


def cost(state: RunState) -> dict:
    """Pass-through stub - Phase 6 adds real cost estimation."""
    return {}


def approve(state: RunState) -> dict:
    """Pass-through stub - Phase 6 adds a real human-approval gate."""
    return {}


def generate(state: RunState) -> dict:
    written = emit(state.mapping_result.mapped, state.out_dir)
    return {"written_paths": [str(path) for path in written]}


def validate(state: RunState) -> dict:
    terraform_bin = find_terraform()
    if terraform_bin is None:
        return {}
    return {"validation": terraform_validate(state.out_dir, terraform_bin=terraform_bin)}


NODES = [
    ("discover", discover),
    ("normalize", normalize),
    ("map", map_resources),
    ("document", document),
    ("cost", cost),
    ("approve", approve),
    ("generate", generate),
    ("validate", validate),
]


def _traced(node_name: str, fn: Callable, tracer_provider: TracerProvider | None) -> Callable:
    """Wraps a node so every real invocation gets its own child span under
    whatever span is current when the graph runs (run_span(), normally).
    Uses the global tracer provider when none is given - OTel's own no-op
    default - so a graph run with no telemetry configured still works,
    it just doesn't record anything."""

    def wrapped(state: RunState) -> dict:
        tracer = trace.get_tracer(SERVICE_NAME, tracer_provider=tracer_provider)
        with tracer.start_as_current_span(f"skyhop.node.{node_name}"):
            return fn(state)

    return wrapped


def build_graph(tracer_provider: TracerProvider | None = None) -> StateGraph:
    """The uncompiled graph - exposed separately from compile_graph() so a
    caller can attach a checkpointer, interrupt points, etc. before
    compiling."""
    graph = StateGraph(RunState)
    for name, node in NODES:
        graph.add_node(name, _traced(name, node, tracer_provider))

    graph.add_edge(START, NODES[0][0])
    for (name, _), (next_name, _) in zip(NODES[:-1], NODES[1:], strict=True):
        graph.add_edge(name, next_name)
    graph.add_edge(NODES[-1][0], END)
    return graph


def compile_graph(
    checkpointer: BaseCheckpointSaver | None = None,
    tracer_provider: TracerProvider | None = None,
    **compile_kwargs,
) -> CompiledStateGraph:
    """Compiles with a checkpointer by default (phase.md 4.2: "the run's
    state shape, checkpointed so a run is resumable") - an in-memory
    MemorySaver unless the caller supplies a different one (e.g. a
    persistent store in a later phase). Once a checkpointer is attached,
    every invoke() needs a `config={"configurable": {"thread_id": ...}}`
    identifying the run."""
    if checkpointer is None:
        checkpointer = MemorySaver()
    return build_graph(tracer_provider).compile(checkpointer=checkpointer, **compile_kwargs)
