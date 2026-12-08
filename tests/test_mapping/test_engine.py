from skyhop.mapping.engine import map_graph
from skyhop.mapping.rules import load_rules
from skyhop.model import Resource, ResourceGraph

RULES = load_rules()


def test_direct_attribute_copy_tier1():
    graph = ResourceGraph(
        resources=[
            Resource(
                id="gcp.compute.disk.boot",
                kind="compute.disk",
                source_type="google_compute_disk",
                attributes={"size": 50, "zone": "us-central1-a"},
            )
        ]
    )
    result = map_graph(graph, rules=RULES)
    assert result.gaps == []
    assert result.unsupported == []
    mapped = result.mapped[0]
    assert mapped.terraform_type == "aws_ebs_volume"
    assert mapped.attributes == {"size": 50, "availability_zone": "us-central1-a"}


def test_missing_attribute_with_on_missing_default_is_skipped_without_a_gap():
    graph = ResourceGraph(
        resources=[
            Resource(
                id="gcp.compute.disk.boot",
                kind="compute.disk",
                source_type="google_compute_disk",
                attributes={},
            )
        ]
    )
    result = map_graph(graph, rules=RULES)
    assert result.gaps == []
    assert result.mapped[0].attributes == {}


def test_table_lookup_tier2():
    graph = ResourceGraph(
        resources=[
            Resource(
                id="gcp.compute.instance.web",
                kind="compute.instance",
                source_type="google_compute_instance",
                attributes={"machine_type": "e2-medium"},
            )
        ]
    )
    result = map_graph(graph, rules=RULES)
    assert result.gaps == []
    assert result.mapped[0].attributes == {"instance_type": "t3.medium"}


def test_table_lookup_resolves_a_dict_shaped_table_entry_by_target_name():
    graph = ResourceGraph(
        resources=[
            Resource(
                id="gcp.sql.instance.primary",
                kind="sql.instance",
                source_type="google_sql_database_instance",
                attributes={"database_version": "POSTGRES_15"},
            )
        ]
    )
    result = map_graph(graph, rules=RULES)
    assert result.gaps == []
    assert result.mapped[0].attributes == {"engine": "postgres"}


def test_unresolved_table_lookup_with_on_missing_gap_reports_a_gap():
    graph = ResourceGraph(
        resources=[
            Resource(
                id="gcp.compute.instance.web",
                kind="compute.instance",
                source_type="google_compute_instance",
                attributes={"machine_type": "n2-standard-99"},
            )
        ]
    )
    result = map_graph(graph, rules=RULES)
    assert result.mapped[0].attributes == {}
    assert len(result.gaps) == 1
    gap = result.gaps[0]
    assert gap.resource_id == "gcp.compute.instance.web"
    assert gap.attribute == "instance_type"


def test_unsupported_kind_is_reported_not_silently_dropped():
    graph = ResourceGraph(
        resources=[
            Resource(
                id="gcp.unknown.thing.x",
                kind="unknown.thing",
                source_type="google_unknown_thing",
                attributes={},
            )
        ]
    )
    result = map_graph(graph, rules=RULES)
    assert result.mapped == []
    assert result.unsupported == ["gcp.unknown.thing.x"]


def test_caveats_from_the_rule_are_attached_to_the_mapped_resource():
    graph = ResourceGraph(
        resources=[
            Resource(
                id="gcp.compute.firewall.allow_internal",
                kind="compute.firewall",
                source_type="google_compute_firewall",
                attributes={},
            )
        ]
    )
    result = map_graph(graph, rules=RULES)
    assert result.mapped[0].caveats
