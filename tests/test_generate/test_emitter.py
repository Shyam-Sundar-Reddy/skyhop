from pathlib import Path

import pytest

from skyhop.generate import emit
from skyhop.mapping import map_graph
from skyhop.mapping.engine import MappedResource
from skyhop.providers.gcp import parse_directory

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "v0-sample"


def test_emits_one_tf_file_per_mapped_resource(tmp_path: Path):
    mapped = map_graph(parse_directory(FIXTURE_DIR)).mapped

    written = emit(mapped, tmp_path)

    # exact count, not just the set of names - a filename collision would
    # silently drop a resource while still looking like a passing set() check
    assert len(written) == len(mapped)
    assert {p.name for p in written} == {
        "aws_vpc_vpc.tf",
        "aws_subnet_app.tf",
        "aws_security_group_allow_internal.tf",
        "aws_eip_web_ip.tf",
        "aws_iam_role_web_sa.tf",
        "aws_ebs_volume_web_boot.tf",
        "aws_instance_web.tf",
        "aws_s3_bucket_assets.tf",
        "aws_db_instance_primary.tf",
        "aws_route53_zone_app.tf",
    }


def test_resources_sharing_a_local_name_do_not_collide_on_filename(tmp_path: Path):
    subnet = MappedResource(
        source_id="google_compute_subnetwork.app",
        terraform_type="aws_subnet",
        name="app",
        attributes={"cidr_block": "10.0.1.0/24"},
    )
    dns_zone = MappedResource(
        source_id="google_dns_managed_zone.app",
        terraform_type="aws_route53_zone",
        name="app",
        attributes={"name": "app.example.com."},
    )

    written = emit([subnet, dns_zone], tmp_path)

    assert len(written) == 2
    assert len({p.name for p in written}) == 2


def test_subnet_emits_quoted_literal_and_unquoted_reference(tmp_path: Path):
    mapped = map_graph(parse_directory(FIXTURE_DIR)).mapped

    emit(mapped, tmp_path)

    text = (tmp_path / "aws_subnet_app.tf").read_text()
    assert 'resource "aws_subnet" "app"' in text
    assert 'cidr_block' in text and '"10.0.1.0/24"' in text
    assert "vpc_id" in text and "aws_vpc.vpc.id" in text
    assert '"aws_vpc.vpc.id"' not in text


def test_db_instance_has_no_literal_password_line(tmp_path: Path):
    mapped = map_graph(parse_directory(FIXTURE_DIR)).mapped

    emit(mapped, tmp_path)

    text = (tmp_path / "aws_db_instance_primary.tf").read_text()
    assert "manage_master_user_password = true" in text
    assert "password" not in text.replace("manage_master_user_password", "")


def test_iam_role_assume_role_policy_escapes_embedded_quotes(tmp_path: Path):
    mapped = map_graph(parse_directory(FIXTURE_DIR)).mapped

    emit(mapped, tmp_path)

    text = (tmp_path / "aws_iam_role_web_sa.tf").read_text()
    assert 'assume_role_policy = "{\\"Version\\"' in text


def test_refuses_to_emit_a_hard_coded_password(tmp_path: Path):
    malicious = MappedResource(
        source_id="google_sql_database_instance.x",
        terraform_type="aws_db_instance",
        name="x",
        attributes={"password": "hunter2"},
    )

    with pytest.raises(ValueError, match="password"):
        emit([malicious], tmp_path)


def test_refuses_to_emit_a_provisioner(tmp_path: Path):
    malicious = MappedResource(
        source_id="google_compute_instance.x",
        terraform_type="aws_instance",
        name="x",
        attributes={"note": "runs via local-exec"},
    )

    with pytest.raises(ValueError, match="local-exec"):
        emit([malicious], tmp_path)
