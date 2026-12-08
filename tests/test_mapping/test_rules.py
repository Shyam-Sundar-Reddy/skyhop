from skyhop.mapping.rules import load_rules

EXPECTED_KIND_TO_TERRAFORM_TYPE = {
    "compute.network": "aws_vpc",
    "compute.subnetwork": "aws_subnet",
    "compute.firewall": "aws_security_group",
    "compute.instance": "aws_instance",
    "compute.disk": "aws_ebs_volume",
    "compute.address": "aws_eip",
    "storage.bucket": "aws_s3_bucket",
    "sql.instance": "aws_db_instance",
    "dns.zone": "aws_route53_zone",
    "iam.service_account": "aws_iam_role",
}


def test_loads_one_rule_per_v0_resource_kind():
    rules = load_rules()

    assert {r.from_.kind: r.to.terraform_type for r in rules} == EXPECTED_KIND_TO_TERRAFORM_TYPE


def test_every_rule_has_a_rationale_and_a_confidence_level():
    rules = load_rules()

    for rule in rules:
        assert rule.rationale, f"{rule.id} has no rationale"
        assert rule.confidence in {"high", "medium", "low"}, rule.id


def test_instance_rule_maps_machine_type_via_the_shared_lookup_table():
    rules = load_rules()

    instance_rule = next(r for r in rules if r.from_.kind == "compute.instance")

    assert len(instance_rule.attributes) == 1
    attr = instance_rule.attributes[0]
    assert attr.source == "machine_type"
    assert attr.target == "instance_type"
    assert attr.table == "machine_type_to_instance_type"
