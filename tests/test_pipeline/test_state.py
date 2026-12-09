from skyhop.generate import CheckResult
from skyhop.mapping.engine import MappingResult
from skyhop.model import ResourceGraph
from skyhop.pipeline import RunState


def test_run_state_requires_only_source_and_out_dir():
    state = RunState(source_dir="gcp-terraform", out_dir="out")

    assert state.graph is None
    assert state.mapping_result is None
    assert state.report is None
    assert state.written_paths == []
    assert state.validation is None


def test_run_state_holds_every_pipeline_stage_output():
    state = RunState(
        source_dir="gcp-terraform",
        out_dir="out",
        graph=ResourceGraph(resources=[]),
        mapping_result=MappingResult(),
        report="# Migration Report\n",
        written_paths=["out/aws_vpc_vpc.tf"],
        validation=CheckResult(name="terraform validate", passed=True),
    )

    assert isinstance(state.graph, ResourceGraph)
    assert isinstance(state.mapping_result, MappingResult)
    assert state.report == "# Migration Report\n"
    assert state.written_paths == ["out/aws_vpc_vpc.tf"]
    assert state.validation.passed is True
