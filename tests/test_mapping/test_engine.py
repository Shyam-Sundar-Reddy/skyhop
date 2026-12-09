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
    assert mapped.rule_id == "gcp-compute-disk-to-aws-ebs-volume"
    assert mapped.tier == 1


def test_tier_is_2_when_the_rule_uses_a_lookup_table():
    graph = ResourceGraph(
        resources=[
            Resource(
                id="google_compute_instance.web",
                kind="compute.instance",
                source_type="google_compute_instance",
                attributes={"machine_type": "e2-medium"},
            )
        ]
    )
    result = map_graph(graph, rules=RULES)
    assert result.mapped[0].tier == 2


def test_tier_is_3_when_the_rule_uses_a_relation():
    graph = ResourceGraph(
        resources=[
            Resource(
                id="google_compute_network.vpc",
                kind="compute.network",
                source_type="google_compute_network",
                attributes={},
            ),
            Resource(
                id="google_compute_subnetwork.app",
                kind="compute.subnetwork",
                source_type="google_compute_subnetwork",
                attributes={"ip_cidr_range": "10.0.1.0/24"},
                relations=[{"type": "references", "target": "google_compute_network.vpc"}],
            ),
        ]
    )
    result = map_graph(graph, rules=RULES)
    subnet = next(m for m in result.mapped if m.source_id == "google_compute_subnetwork.app")
    assert subnet.tier == 3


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
    # no GCP source attribute resolved - the AWS-side defaults are the
    # whole of what gets set.
    assert result.mapped[0].attributes == {"size": 10, "availability_zone": "us-east-1a"}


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
    assert result.mapped[0].attributes["instance_type"] == "t3.medium"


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
    attributes = result.mapped[0].attributes
    assert attributes["engine"] == "postgres"
    assert attributes["engine_version"] == "15"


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
    assert "instance_type" not in result.mapped[0].attributes
    assert len(result.gaps) == 1
    gap = result.gaps[0]
    assert gap.resource_id == "gcp.compute.instance.web"
    assert gap.attribute == "instance_type"


def test_relation_rule_resolves_to_a_same_run_terraform_reference():
    graph = ResourceGraph(
        resources=[
            Resource(
                id="google_compute_network.vpc",
                kind="compute.network",
                source_type="google_compute_network",
                attributes={},
            ),
            Resource(
                id="google_compute_subnetwork.app",
                kind="compute.subnetwork",
                source_type="google_compute_subnetwork",
                attributes={"ip_cidr_range": "10.0.1.0/24"},
                relations=[{"type": "references", "target": "google_compute_network.vpc"}],
            ),
        ]
    )
    result = map_graph(graph, rules=RULES)
    assert result.gaps == []
    subnet = next(m for m in result.mapped if m.source_id == "google_compute_subnetwork.app")
    assert subnet.attributes["vpc_id"] == "aws_vpc.vpc.id"


def test_relation_rule_with_no_matching_relation_reports_a_gap():
    graph = ResourceGraph(
        resources=[
            Resource(
                id="google_compute_subnetwork.app",
                kind="compute.subnetwork",
                source_type="google_compute_subnetwork",
                attributes={"ip_cidr_range": "10.0.1.0/24"},
            ),
        ]
    )
    result = map_graph(graph, rules=RULES)
    assert "vpc_id" not in result.mapped[0].attributes
    assert len(result.gaps) == 1
    assert result.gaps[0].attribute == "vpc_id"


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
