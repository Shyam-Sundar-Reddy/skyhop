"""skyhop CLI (Phase 3.7, goal.md §7) - `skyhop map` is the one command
that runs the v0 engine end to end: parse -> map -> emit -> validate ->
report.
"""

from pathlib import Path

import typer

from skyhop.generate import emit, find_terraform, terraform_validate
from skyhop.mapping import map_graph
from skyhop.providers.gcp import parse_directory
from skyhop.report import build_report

app = typer.Typer(add_completion=False, no_args_is_help=True)


@app.callback()
def callback() -> None:
    """skyhop - an agentic GCP-to-AWS Terraform migration toolkit."""


@app.command(name="map")
def map_command(
    source: Path = typer.Argument(..., help="Directory of GCP Terraform (.tf) files"),
    out: Path = typer.Option(
        ..., "--out", help="Directory to write the mapped AWS Terraform into"
    ),
) -> None:
    """Parse GCP Terraform, map it to AWS, emit Terraform, validate, and report."""
    graph = parse_directory(source)
    result = map_graph(graph)
    emit(result.mapped, out)

    terraform_bin = find_terraform()
    if terraform_bin is not None:
        validation = terraform_validate(out, terraform_bin=terraform_bin)
        if not validation.passed:
            typer.echo(validation.output, err=True)
            raise typer.Exit(code=1)

    typer.echo(build_report(result))


def main() -> None:
    app()
