"""Phase 2.2: apply the fixture's emitted AWS Terraform against a running
LocalStack, for the subset of resources that actually emulate well. Only
runs when SKYHOP_LOCALSTACK_ENDPOINT is set - see conftest.py. Coverage
gaps (what's deliberately left out here) are documented in Phase 2.3.
"""

import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import requires_localstack

from skyhop.generate import emit
from skyhop.mapping import map_graph
from skyhop.mapping.engine import MappedResource
from skyhop.providers.gcp import parse_directory

FIXTURE_DIR = Path(__file__).parents[1] / "fixtures" / "v0-sample"

# The v0 resource kinds LocalStack's free tier actually emulates well.
LOCALSTACK_FRIENDLY_TERRAFORM_TYPES = {
    "aws_vpc",
    "aws_subnet",
    "aws_security_group",
    "aws_s3_bucket",
    "aws_instance",
}

PROVIDERS_TF = """
terraform {{
  required_providers {{
    aws = {{
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }}
  }}
}}

provider "aws" {{
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_requesting_account_id  = true
  s3_use_path_style           = true

  endpoints {{
    ec2 = "{endpoint}"
    s3  = "{endpoint}"
  }}
}}
"""


def _localstack_friendly(mapped: list[MappedResource]) -> list[MappedResource]:
    return [m for m in mapped if m.terraform_type in LOCALSTACK_FRIENDLY_TERRAFORM_TYPES]


def _run(terraform_bin: str, cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([terraform_bin, *args], cwd=cwd, capture_output=True, text=True)


@requires_localstack
def test_apply_and_destroy_localstack_friendly_resources(tmp_path: Path, localstack_endpoint: str):
    terraform_bin = shutil.which("terraform")
    if terraform_bin is None:
        pytest.skip("terraform is not installed/on PATH")

    mapped = _localstack_friendly(map_graph(parse_directory(FIXTURE_DIR)).mapped)
    assert mapped, "fixture produced no LocalStack-friendly resources to apply"
    emit(mapped, tmp_path)
    (tmp_path / "providers.tf").write_text(PROVIDERS_TF.format(endpoint=localstack_endpoint))

    init = _run(terraform_bin, tmp_path, "init", "-input=false", "-no-color")
    assert init.returncode == 0, init.stdout + init.stderr

    try:
        apply = _run(terraform_bin, tmp_path, "apply", "-input=false", "-auto-approve", "-no-color")
        assert apply.returncode == 0, apply.stdout + apply.stderr
    finally:
        _run(terraform_bin, tmp_path, "destroy", "-input=false", "-auto-approve", "-no-color")
