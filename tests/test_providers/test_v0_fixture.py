from pathlib import Path

import pytest
from lark.exceptions import UnexpectedToken

from skyhop.providers.gcp import parse_directory

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "v0-sample"

EXPECTED_KIND_BY_ID = {
    "google_compute_network.vpc": "compute.network",
    "google_compute_subnetwork.app": "compute.subnetwork",
    "google_compute_firewall.allow_internal": "compute.firewall",
    "google_compute_address.web_ip": "compute.address",
    "google_service_account.web_sa": "iam.service_account",
    "google_compute_disk.web_boot": "compute.disk",
    "google_compute_instance.web": "compute.instance",
    "google_storage_bucket.assets": "storage.bucket",
    "google_sql_database_instance.primary": "sql.instance",
    "google_dns_managed_zone.app": "dns.zone",
}


def test_v0_fixture_parses_into_expected_canonical_graph():
    graph = parse_directory(FIXTURE_DIR)

    assert {r.id: r.kind for r in graph.resources} == EXPECTED_KIND_BY_ID

    subnet = graph.by_id("google_compute_subnetwork.app")
    assert {r.target for r in subnet.relations} == {"google_compute_network.vpc"}

    firewall = graph.by_id("google_compute_firewall.allow_internal")
    assert {r.target for r in firewall.relations} == {"google_compute_network.vpc"}

    instance = graph.by_id("google_compute_instance.web")
    assert {r.target for r in instance.relations} == {
        "google_compute_disk.web_boot",
        "google_compute_subnetwork.app",
        "google_compute_address.web_ip",
        "google_service_account.web_sa",
    }

    bucket = graph.by_id("google_storage_bucket.assets")
    assert bucket.relations == []


def test_malformed_hcl_raises_instead_of_crashing_silently(tmp_path: Path):
    (tmp_path / "broken.tf").write_text('resource "google_compute_network" "vpc" {')

    with pytest.raises(UnexpectedToken):
        parse_directory(tmp_path)
