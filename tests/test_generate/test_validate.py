import glob
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from skyhop.generate import checkov, emit, terraform_plan, terraform_validate, tflint
from skyhop.mapping import map_graph
from skyhop.providers.gcp import parse_directory

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "v0-sample"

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
    # local-dev fallback: a winget install doesn't update PATH until a new shell
    import os

    winget_glob = os.path.expandvars(
        r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Hashicorp.Terraform_*\terraform.exe"
    )
    matches = glob.glob(winget_glob)
    return matches[0] if matches else None


def test_terraform_validate_reports_unavailable_for_a_missing_binary(tmp_path: Path):
    result = terraform_validate(tmp_path, terraform_bin="skyhop-no-such-terraform-binary")

    assert result.available is False


def test_terraform_plan_reports_unavailable_for_a_missing_binary(tmp_path: Path):
    result = terraform_plan(tmp_path, terraform_bin="skyhop-no-such-terraform-binary")

    assert result.available is False


def test_tflint_reports_unavailable_for_a_missing_binary(tmp_path: Path):
    result = tflint(tmp_path, tflint_bin="skyhop-no-such-tflint-binary")

    assert result.available is False
    assert result.passed is True  # unavailable is informational, never blocking


def test_checkov_reports_unavailable_for_a_missing_command(tmp_path: Path):
    result = checkov(tmp_path, command=["skyhop-no-such-checkov-command"])

    assert result.available is False
    assert result.passed is True


def test_tflint_parses_json_issues(tmp_path: Path, monkeypatch):
    fake_issues = {
        "issues": [
            {"rule": {"name": "aws_instance_invalid_type"}, "message": "invalid instance type"}
        ]
    }

    def fake_run(command, cwd):
        return subprocess.CompletedProcess(command, 2, stdout=json.dumps(fake_issues), stderr="")

    monkeypatch.setattr("skyhop.generate.validate._run", fake_run)

    result = tflint(tmp_path)

    assert result.available is True
    assert result.passed is False
    assert result.findings == ["aws_instance_invalid_type: invalid instance type"]


def test_tflint_passes_with_no_issues(tmp_path: Path, monkeypatch):
    def fake_run(command, cwd):
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps({"issues": []}), stderr="")

    monkeypatch.setattr("skyhop.generate.validate._run", fake_run)

    result = tflint(tmp_path)

    assert result.passed is True
    assert result.findings == []


def test_checkov_parses_failed_checks(tmp_path: Path, monkeypatch):
    fake_report = {
        "results": {
            "failed_checks": [
                {
                    "check_id": "CKV_AWS_21",
                    "resource": "aws_s3_bucket.assets",
                    "check_name": "Ensure versioning",
                }
            ]
        }
    }

    def fake_run(command, cwd):
        return subprocess.CompletedProcess(command, 1, stdout=json.dumps(fake_report), stderr="")

    monkeypatch.setattr("skyhop.generate.validate._run", fake_run)

    result = checkov(tmp_path)

    assert result.passed is False
    assert result.findings == ["CKV_AWS_21 aws_s3_bucket.assets: Ensure versioning"]


def test_checkov_passes_with_no_failed_checks(tmp_path: Path, monkeypatch):
    def fake_run(command, cwd):
        return subprocess.CompletedProcess(
            command, 0, stdout=json.dumps({"results": {"failed_checks": []}}), stderr=""
        )

    monkeypatch.setattr("skyhop.generate.validate._run", fake_run)

    result = checkov(tmp_path)

    assert result.passed is True
    assert result.findings == []


@pytest.mark.skipif(_find_terraform() is None, reason="terraform is not installed/on PATH")
def test_v0_fixture_passes_real_terraform_validate_and_plan(tmp_path: Path):
    mapped = map_graph(parse_directory(FIXTURE_DIR)).mapped
    emit(mapped, tmp_path)
    (tmp_path / "providers.tf").write_text(PROVIDERS_TF)
    terraform_bin = _find_terraform()

    validate_result = terraform_validate(tmp_path, terraform_bin=terraform_bin)
    plan_result = terraform_plan(tmp_path, terraform_bin=terraform_bin)

    assert validate_result.passed is True, validate_result.output
    assert plan_result.passed is True, plan_result.output
    assert "10 to add" in plan_result.output
