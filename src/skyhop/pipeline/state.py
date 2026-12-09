"""The v0 pipeline's run state (goal.md §12, phase.md 4.2) - the shape
LangGraph (pipeline/graph.py) threads through discover -> normalize -> map
-> document -> cost -> approve -> generate -> validate.

A pydantic model, not a TypedDict: every other stage of this project already
models its data this way, and LangGraph's StateGraph accepts a pydantic
model as its state schema directly.
"""

from pydantic import BaseModel

from skyhop.generate import CheckResult
from skyhop.mapping.engine import MappingResult
from skyhop.model import ResourceGraph


class RunState(BaseModel):
    source_dir: str
    out_dir: str

    graph: ResourceGraph | None = None
    mapping_result: MappingResult | None = None
    report: str | None = None
    written_paths: list[str] = []
    validation: CheckResult | None = None
