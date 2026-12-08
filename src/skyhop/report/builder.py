"""Markdown + Mermaid migration report (goal.md §8) - summarizes a
MappingResult for a human reviewing the migration before it's applied.
Built entirely from the real rule metadata (confidence, caveats) and the
engine's own gap/unsupported bookkeeping - nothing here re-derives
mapping decisions, it only presents them.
"""

from skyhop.mapping.engine import MappingResult


def build_report(result: MappingResult) -> str:
    sections = [
        "# Migration Report",
        "",
        _summary(result),
        "",
        _mapped_table(result),
    ]
    if result.gaps:
        sections += ["", _gaps_table(result)]
    if result.unsupported:
        sections += ["", _unsupported_list(result)]
    sections += ["", _diagram(result)]
    return "\n".join(sections) + "\n"


def _summary(result: MappingResult) -> str:
    return "\n".join(
        [
            f"- Resources mapped: {len(result.mapped)}",
            f"- Gaps needing review: {len(result.gaps)}",
            f"- Unsupported resources: {len(result.unsupported)}",
        ]
    )


def _escape_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _mapped_table(result: MappingResult) -> str:
    lines = [
        "## Mapped Resources",
        "",
        "| GCP resource | AWS type | Confidence | Caveats |",
        "| --- | --- | --- | --- |",
    ]
    for mapped in result.mapped:
        caveats = _escape_cell("; ".join(mapped.caveats)) if mapped.caveats else ""
        lines.append(
            f"| {mapped.source_id} | {mapped.terraform_type} | {mapped.confidence} | {caveats} |"
        )
    return "\n".join(lines)


def _gaps_table(result: MappingResult) -> str:
    lines = [
        "## Gaps",
        "",
        "| Resource | Attribute | Reason |",
        "| --- | --- | --- |",
    ]
    for gap in result.gaps:
        lines.append(f"| {gap.resource_id} | {gap.attribute} | {_escape_cell(gap.reason)} |")
    return "\n".join(lines)


def _unsupported_list(result: MappingResult) -> str:
    lines = ["## Unsupported Resources", ""]
    lines += [f"- {resource_id}" for resource_id in result.unsupported]
    return "\n".join(lines)


def _diagram(result: MappingResult) -> str:
    lines = ["## Diagram", "", "```mermaid", "graph LR"]
    for i, mapped in enumerate(result.mapped):
        target = f"{mapped.terraform_type}.{mapped.name}"
        lines.append(f'  n{i}["{mapped.source_id}"] --> t{i}["{target}"]')
    for i, resource_id in enumerate(result.unsupported):
        lines.append(f'  u{i}["{resource_id} (unsupported)"]')
    lines.append("```")
    return "\n".join(lines)
