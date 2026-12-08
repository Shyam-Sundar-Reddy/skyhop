from pathlib import Path

from skyhop.mapping.engine import Gap, MappedResource, MappingResult, map_graph
from skyhop.mapping.rules import load_rules
from skyhop.providers.gcp import parse_directory
from skyhop.report import build_report

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "v0-sample"


def test_report_includes_a_table_row_per_mapped_resource():
    result = MappingResult(
        mapped=[
            MappedResource(
                source_id="google_compute_network.vpc",
                terraform_type="aws_vpc",
                name="vpc",
                confidence="high",
                caveats=["GCP VPCs are global; AWS VPCs are regional."],
            )
        ]
    )
    report = build_report(result)
    assert "Resources mapped: 1" in report
    assert "| google_compute_network.vpc | aws_vpc | high |" in report
    assert "GCP VPCs are global" in report


def test_report_omits_the_gaps_and_unsupported_sections_when_there_are_none():
    result = MappingResult(mapped=[])
    report = build_report(result)
    assert "## Gaps" not in report
    assert "## Unsupported Resources" not in report


def test_report_includes_a_gaps_table_when_there_are_gaps():
    gap = Gap(
        resource_id="google_compute_instance.web", attribute="instance_type", reason="no entry"
    )
    result = MappingResult(gaps=[gap])
    report = build_report(result)
    assert "## Gaps" in report
    assert "| google_compute_instance.web | instance_type | no entry |" in report


def test_report_includes_an_unsupported_section():
    result = MappingResult(unsupported=["google_unknown_thing.x"])
    report = build_report(result)
    assert "## Unsupported Resources" in report
    assert "- google_unknown_thing.x" in report


def test_report_includes_a_mermaid_diagram_block():
    result = MappingResult(
        mapped=[
            MappedResource(
                source_id="google_compute_network.vpc", terraform_type="aws_vpc", name="vpc"
            )
        ],
        unsupported=["google_unknown_thing.x"],
    )
    report = build_report(result)
    assert "```mermaid" in report
    assert "graph LR" in report
    assert 'n0["google_compute_network.vpc"] --> t0["aws_vpc.vpc"]' in report
    assert 'u0["google_unknown_thing.x (unsupported)"]' in report


def test_building_the_real_v0_fixture_report_end_to_end():
    graph = parse_directory(FIXTURE_DIR)
    result = map_graph(graph, rules=load_rules())

    report = build_report(result)

    assert "Resources mapped: 10" in report
    assert "Unsupported resources: 0" in report
    assert "aws_vpc" in report
    assert "```mermaid" in report
