from pathlib import Path

from skyhop.providers.gcp import parse_directory

NETWORK_TF = """
resource "google_compute_network" "vpc" {
  name = "app-vpc"
}
"""

SUBNET_TF = """
resource "google_compute_subnetwork" "app" {
  name    = "app-subnet"
  network = google_compute_network.vpc.id
  region  = "asia-south1"
}
"""


def test_parses_resources_and_resolves_references(tmp_path: Path):
    (tmp_path / "network.tf").write_text(NETWORK_TF)
    (tmp_path / "subnet.tf").write_text(SUBNET_TF)

    graph = parse_directory(tmp_path)

    network = graph.by_id("google_compute_network.vpc")
    subnet = graph.by_id("google_compute_subnetwork.app")
    assert network is not None
    assert network.kind == "compute.network"
    assert subnet is not None
    assert subnet.kind == "compute.subnetwork"
    assert [r.target for r in subnet.relations] == ["google_compute_network.vpc"]
    assert network.relations == []


def test_skips_unsupported_resource_types(tmp_path: Path):
    (tmp_path / "unsupported.tf").write_text(
        'resource "google_project_iam_member" "x" { role = "roles/viewer" }'
    )

    graph = parse_directory(tmp_path)

    assert graph.resources == []
