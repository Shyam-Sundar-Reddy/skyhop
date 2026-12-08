"""v0 engine exit test (phase.md): parse -> map -> emit -> validate/plan,
proven end to end on the v0 fixture against the real versioned rule engine
(Phase 3). tflint/checkov run too but only inform the report - goal.md's
exit bar is "zero findings, or an explained exception," not an automatic
failure.
"""

import glob
import os
import shutil
from pathlib import Path

import pytest

from skyhop.generate import checkov, emit, terraform_plan, terraform_validate, tflint
from skyhop.mapping import map_graph
from skyhop.providers.gcp import parse_directory

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "v0-sample"

PROVIDERS_TF = """
terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_region_validation      = true
}
"""


def _find_terraform() -> str | None:
    found = shutil.which("terraform")
    if found:
        return found
    winget_glob = os.path.expandvars(
        r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Hashicorp.Terraform_*\terraform.exe"
    )
    matches = glob.glob(winget_glob)
    return matches[0] if matches else None


@pytest.mark.skipif(_find_terraform() is None, reason="terraform is not installed/on PATH")
def test_v0_engine_parses_maps_emits_and_validates_the_fixture_end_to_end(tmp_path: Path):
    graph = parse_directory(FIXTURE_DIR)
    assert len(graph.resources) == 10

    result = map_graph(graph)
    assert result.unsupported == [], "every v0 resource kind must have a rule"
    assert result.gaps == [], result.gaps
    assert len(result.mapped) == 10

    written = emit(result.mapped, tmp_path)
    assert len(written) == 10, "no two resources should collide on one output file"

    (tmp_path / "providers.tf").write_text(PROVIDERS_TF)
    terraform_bin = _find_terraform()

    validate_result = terraform_validate(tmp_path, terraform_bin=terraform_bin)
    assert validate_result.passed, validate_result.output

    plan_result = terraform_plan(tmp_path, terraform_bin=terraform_bin)
    assert plan_result.passed, plan_result.output
    assert "10 to add, 0 to change, 0 to destroy" in plan_result.output

    # informational only, per goal.md's "zero findings, or an explained
    # exception" - never asserted to block Phase 1's exit, just run so the
    # full gate completes without crashing.
    assert tflint(tmp_path).name == "tflint"
    assert checkov(tmp_path).name == "checkov"
