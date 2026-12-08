"""Phase 3.7/3.8 exit test: `skyhop map` runs the v0 fixture end to end
through a single command - parse -> map -> emit -> validate -> report.
"""

from pathlib import Path

from typer.testing import CliRunner

from skyhop.interfaces.cli import app

runner = CliRunner()

FIXTURE_DIR = Path(__file__).parents[2] / "fixtures" / "v0-sample"


def test_map_command_writes_terraform_and_prints_a_report(tmp_path: Path):
    out_dir = tmp_path / "out"

    result = runner.invoke(app, ["map", str(FIXTURE_DIR), "--out", str(out_dir)])

    assert result.exit_code == 0, result.output
    written = list(out_dir.glob("*.tf"))
    assert len(written) == 10
    assert "# Migration Report" in result.output
    assert "Resources mapped: 10" in result.output
    assert "Unsupported resources: 0" in result.output
    assert "```mermaid" in result.output


def test_map_command_requires_the_out_option(tmp_path: Path):
    result = runner.invoke(app, ["map", str(FIXTURE_DIR)])

    assert result.exit_code != 0
    assert "--out" in result.output
