from pathlib import Path

from skyhop.mapping import map_graph
from skyhop.providers.gcp import parse_directory

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "v0-sample"

EXPECTED_TERRAFORM_TYPE_BY_SOURCE_ID = {
    "google_compute_network.vpc": "aws_vpc",
    "google_compute_subnetwork.app": "aws_subnet",
    "google_compute_firewall.allow_internal": "aws_security_group",
    "google_compute_address.web_ip": "aws_eip",
    "google_service_account.web_sa": "aws_iam_role",
    "google_compute_disk.web_boot": "aws_ebs_volume",
    "google_compute_instance.web": "aws_instance",
    "google_storage_bucket.assets": "aws_s3_bucket",
    "google_sql_database_instance.primary": "aws_db_instance",
    "google_dns_managed_zone.app": "aws_route53_zone",
}


def test_maps_every_v0_fixture_resource_to_its_aws_equivalent():
    graph = parse_directory(FIXTURE_DIR)

    mapped = map_graph(graph)

    assert {m.source_id: m.terraform_type for m in mapped} == EXPECTED_TERRAFORM_TYPE_BY_SOURCE_ID


def test_instance_machine_type_is_looked_up():
    graph = parse_directory(FIXTURE_DIR)

    mapped = map_graph(graph)

    instance = next(m for m in mapped if m.source_id == "google_compute_instance.web")
    assert instance.attributes["instance_type"] == "t3.medium"


def test_subnet_and_firewall_get_a_vpc_id_reference_to_the_mapped_vpc():
    graph = parse_directory(FIXTURE_DIR)

    mapped = map_graph(graph)

    subnet = next(m for m in mapped if m.source_id == "google_compute_subnetwork.app")
    firewall = next(m for m in mapped if m.source_id == "google_compute_firewall.allow_internal")
    assert subnet.attributes["vpc_id"] == "aws_vpc.vpc.id"
    assert firewall.attributes["vpc_id"] == "aws_vpc.vpc.id"


def test_db_instance_has_no_hard_coded_password():
    graph = parse_directory(FIXTURE_DIR)

    mapped = map_graph(graph)

    db = next(m for m in mapped if m.source_id == "google_sql_database_instance.primary")
    assert db.attributes["manage_master_user_password"] is True
    assert "password" not in db.attributes


def test_iam_role_gets_an_assume_role_policy():
    graph = parse_directory(FIXTURE_DIR)

    mapped = map_graph(graph)

    role = next(m for m in mapped if m.source_id == "google_service_account.web_sa")
    assert "assume_role_policy" in role.attributes
