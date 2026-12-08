"""Deterministic mapping engine (goal.md §7) - applies versioned rules
(mapping/rules.py) to a parsed resource graph.

Tiers implemented here:
  1. Direct attribute copy - rule attribute has no `table`.
  2. Table-backed attribute lookup - rule attribute names a table in
     mapping/data/lookup_tables.json.
  4. Unsupported kind - no rule matches the resource's kind. Reported in
     `MappingResult.unsupported`, never silently dropped (mapping/stub.py's
     `map_graph` drops these).

Tier 3 (relation-based cross-resource references, e.g. a subnet's vpc_id)
stays mapping/stub.py's job until 3.5 wires this engine into the real
pipeline.
"""

import json
from pathlib import Path

from pydantic import BaseModel

from skyhop.mapping.rules import Rule, load_rules
from skyhop.model import ResourceGraph

LOOKUP_TABLES_PATH = Path(__file__).parent / "data" / "lookup_tables.json"


class Gap(BaseModel):
    """An attribute the rule set could not resolve for this resource -
    needs a human or a later, more complete rule, not a silent default."""

    resource_id: str
    attribute: str
    reason: str


class MappedResource(BaseModel):
    source_id: str
    terraform_type: str
    name: str
    attributes: dict = {}
    caveats: list[str] = []


class MappingResult(BaseModel):
    mapped: list[MappedResource] = []
    gaps: list[Gap] = []
    unsupported: list[str] = []


def _load_lookup_tables() -> dict:
    return json.loads(LOOKUP_TABLES_PATH.read_text())


def _resolve_table_value(table: dict, key: str, target: str):
    entry = table.get(key)
    if entry is None:
        return None
    if isinstance(entry, dict):
        return entry.get(target)
    return entry


def map_graph(
    graph: ResourceGraph,
    rules: list[Rule] | None = None,
    lookup_tables: dict | None = None,
) -> MappingResult:
    """Apply tier 1/2/4 rules to every resource in the graph."""
    rules = rules if rules is not None else load_rules()
    lookup_tables = lookup_tables if lookup_tables is not None else _load_lookup_tables()
    rules_by_kind = {rule.from_.kind: rule for rule in rules}

    result = MappingResult()
    for resource in graph.resources:
        rule = rules_by_kind.get(resource.kind)
        if rule is None:
            result.unsupported.append(resource.id)
            continue

        attributes: dict = {}
        for attr in rule.attributes:
            source_value = resource.attributes.get(attr.source)

            if attr.table is not None:
                value = None
                if source_value is not None:
                    table = lookup_tables[attr.table]
                    value = _resolve_table_value(table, source_value, attr.target)
                if value is None:
                    if attr.on_missing == "gap":
                        result.gaps.append(
                            Gap(
                                resource_id=resource.id,
                                attribute=attr.target,
                                reason=f"no {attr.table} entry for {source_value!r}",
                            )
                        )
                    continue
                attributes[attr.target] = value
                continue

            if source_value is None:
                if attr.on_missing == "gap":
                    result.gaps.append(
                        Gap(
                            resource_id=resource.id,
                            attribute=attr.target,
                            reason=f"source attribute {attr.source!r} is missing",
                        )
                    )
                continue
            attributes[attr.target] = source_value

        result.mapped.append(
            MappedResource(
                source_id=resource.id,
                terraform_type=rule.to.terraform_type,
                name=resource.attributes.get("name", resource.id),
                attributes=attributes,
                caveats=rule.caveats,
            )
        )
    return result
