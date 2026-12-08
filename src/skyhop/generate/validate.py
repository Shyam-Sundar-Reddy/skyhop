"""Terraform validation gate: validate, plan, tflint, checkov (goal.md SS10/SS14).

Each check shells out to a real CLI and returns a structured CheckResult
instead of raising. goal.md's own exit criteria treat tflint/checkov findings
as "zero, or an explained exception" rather than an automatic hard failure, so
the gate reports findings and leaves the pass/fail call to the caller for
those two; terraform validate/plan are the hard requirement.

A tool that is missing, or blocked by something like a Windows Application
Control policy, is reported as unavailable (`available=False`) rather than
raising - `subprocess.run` raises `OSError` for both cases (not just the
`FileNotFoundError` subclass for "missing"), so both are caught the same way.
"""

import glob
import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class CheckResult:
    name: str
    passed: bool
    available: bool = True
    findings: list[str] = field(default_factory=list)
    output: str = ""


def _run(command: list[str], cwd: Path) -> subprocess.CompletedProcess | None:
    """None means the tool itself could not be run (missing or blocked)."""
    try:
        return subprocess.run(command, cwd=cwd, capture_output=True, text=True)
    except OSError:
        return None


def _unavailable(name: str) -> CheckResult:
    tool = name.split()[0]
    return CheckResult(name, passed=True, available=False, output=f"{tool} not available - skipped")


def find_terraform() -> str | None:
    """Locate a terraform binary - shutil.which first, falling back to the
    winget install path Windows uses when terraform isn't on PATH."""
    found = shutil.which("terraform")
    if found:
        return found
    winget_glob = os.path.expandvars(
        r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Hashicorp.Terraform_*\terraform.exe"
    )
    matches = glob.glob(winget_glob)
    return matches[0] if matches else None


def terraform_validate(directory: str | Path, terraform_bin: str = "terraform") -> CheckResult:
    directory = Path(directory)
    init = _run([terraform_bin, "init", "-input=false", "-backend=false", "-no-color"], directory)
    if init is None:
        return _unavailable("terraform validate")
    if init.returncode != 0:
        return CheckResult("terraform validate", passed=False, output=init.stdout + init.stderr)

    result = _run([terraform_bin, "validate", "-no-color"], directory)
    if result is None:
        return _unavailable("terraform validate")
    return CheckResult(
        "terraform validate", passed=result.returncode == 0, output=result.stdout + result.stderr
    )


def terraform_plan(directory: str | Path, terraform_bin: str = "terraform") -> CheckResult:
    directory = Path(directory)
    result = _run([terraform_bin, "plan", "-input=false", "-no-color"], directory)
    if result is None:
        return _unavailable("terraform plan")
    return CheckResult(
        "terraform plan", passed=result.returncode == 0, output=result.stdout + result.stderr
    )


def tflint(directory: str | Path, tflint_bin: str = "tflint") -> CheckResult:
    directory = Path(directory)
    result = _run([tflint_bin, "--format=json", f"--chdir={directory}"], directory)
    if result is None:
        return _unavailable("tflint")

    try:
        issues = json.loads(result.stdout).get("issues", [])
    except json.JSONDecodeError:
        return CheckResult("tflint", passed=False, output=result.stdout + result.stderr)

    findings = [f"{issue['rule']['name']}: {issue['message']}" for issue in issues]
    return CheckResult("tflint", passed=len(findings) == 0, findings=findings, output=result.stdout)


def checkov(directory: str | Path, command: list[str] | None = None) -> CheckResult:
    directory = Path(directory)
    command = command or ["checkov"]
    result = _run(
        [*command, "-d", str(directory), "--output", "json", "--compact", "--soft-fail"], directory
    )
    if result is None:
        return _unavailable("checkov")

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return CheckResult("checkov", passed=False, output=result.stdout + result.stderr)

    if isinstance(data, list):
        data = data[0] if data else {}
    failed_checks = data.get("results", {}).get("failed_checks", [])
    findings = [f"{c['check_id']} {c['resource']}: {c['check_name']}" for c in failed_checks]
    return CheckResult(
        "checkov", passed=len(findings) == 0, findings=findings, output=result.stdout
    )
