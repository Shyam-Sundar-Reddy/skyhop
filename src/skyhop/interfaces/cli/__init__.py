"""skyhop CLI (Phase 3.7, goal.md §7) - `skyhop map` is the one command
that runs the v0 engine end to end. As of Phase 4, it runs through the
LangGraph pipeline (pipeline/graph.py) - checkpointed and traced - instead
of calling parse/map/emit/validate directly: discover -> normalize -> map
-> document -> cost -> approve -> generate -> validate.
"""

import uuid
from pathlib import Path

import typer

from skyhop.pipeline import RunState, compile_graph
from skyhop.telemetry import configure, run_span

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
    run_id = uuid.uuid4().hex
    provider = configure()
    compiled = compile_graph(tracer_provider=provider)
    config = {"configurable": {"thread_id": run_id}}

    with run_span(provider, run_id=run_id):
        final_state = compiled.invoke(
            RunState(source_dir=str(source), out_dir=str(out)), config=config
        )

    validation = final_state["validation"]
    if validation is not None and not validation.passed:
        typer.echo(validation.output, err=True)
        raise typer.Exit(code=1)

    typer.echo(final_state["report"])


def main() -> None:
    app()
