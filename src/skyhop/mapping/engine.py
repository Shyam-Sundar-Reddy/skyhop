"""Deterministic mapping engine (goal.md §7) - applies versioned rules
(mapping/rules.py) to a parsed resource graph. Replaces mapping/stub.py,
Phase 1's hardcoded stand-in.

Per resource, a rule's attributes dict is built up as:
  0. rule.defaults - the AWS-side baseline (constants with no GCP source,
     e.g. an EIP's `domain`; also the fallback for an unresolved
     `on_missing: default` attribute below).
  1. attribute rules - direct copy, table lookup, or a `{value}`-style
     template, overwriting the default for that target if resolved.
  2. relation rules - a graph relation to another resource of a given
     kind, turned into a same-run Terraform reference (a `Ref`), e.g. a
     subnet's vpc_id.

An unresolved `on_missing: gap` attribute, or a relation rule with no
matching relation, is reported in MappingResult.gaps rather than guessed
at. A resource kind with no rule is reported in MappingResult.unsupported
rather than silently dropped.
"""

import json
from pathlib import Path

from pydantic import BaseModel

from skyhop.mapping.rules import Rule, load_rules
from skyhop.model import Resource, ResourceGraph

LOOKUP_TABLES_PATH = Path(__file__).parent / "data" / "lookup_tables.json"


class Ref(str):
    """An attribute value that is a raw Terraform expression (e.g. a
    resource reference), not a string literal - the emitter must not
    quote it."""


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
    confidence: str = "unknown"
    rule_id: str = ""
    tier: int = 0


class MappingResult(BaseModel):
    mapped: list[MappedResource] = []
    gaps: list[Gap] = []
    unsupported: list[str] = []


def _load_lookup_tables() -> dict:
    return json.loads(LOOKUP_TABLES_PATH.read_text())


def _tier_for_rule(rule: Rule) -> int:
    """goal.md §12's migration.tier, derived from which mechanism the rule
    actually needs to resolve its attributes - the highest tier any part
    of the rule uses: 3 if it resolves anything via a graph relation
    (e.g. a subnet's vpc_id), else 2 if it uses a lookup table, else 1 for
    a purely direct/default mapping. Tier 4 (unsupported) is assigned by
    the caller - it never reaches a matched rule at all."""
    if any(relation for relation in rule.relations):
        return 3
    if any(attr.table for attr in rule.attributes):
        return 2
    return 1


def _resolve_table_value(table: dict, key: str, target: str):
    entry = table.get(key)
    if entry is None:
        return None
    if isinstance(entry, dict):
        return entry.get(target)
    return entry


def _apply_attribute_rules(
    resource: Resource, rule: Rule, lookup_tables: dict, attributes: dict, gaps: list[Gap]
) -> None:
    for attr in rule.attributes:
        source_value = resource.attributes.get(attr.source)

        if attr.table is not None:
            value = None
            if source_value is not None:
                table = lookup_tables[attr.table]
                value = _resolve_table_value(table, source_value, attr.target)
            if value is None:
                if attr.on_missing == "gap":
                    gaps.append(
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
                gaps.append(
                    Gap(
                        resource_id=resource.id,
                        attribute=attr.target,
                        reason=f"source attribute {attr.source!r} is missing",
                    )
                )
            continue
        value = attr.template.format(value=source_value) if attr.template else source_value
        attributes[attr.target] = value


def _apply_relation_rules(
    resource: Resource,
    graph: ResourceGraph,
    rule: Rule,
    rules_by_kind: dict[str, Rule],
    attributes: dict,
    gaps: list[Gap],
) -> None:
    for relation_rule in rule.relations:
        target_rule = rules_by_kind.get(relation_rule.target_kind)
        ref = None
        if target_rule is not None:
            for relation in resource.relations:
                target = graph.by_id(relation.target)
                if target is not None and target.kind == relation_rule.target_kind:
                    local_name = target.id.split(".", 1)[1]
                    ref = Ref(f"{target_rule.to.terraform_type}.{local_name}.id")
                    break
        if ref is None:
            gaps.append(
                Gap(
                    resource_id=resource.id,
                    attribute=relation_rule.target_attribute,
                    reason=f"no relation to a {relation_rule.target_kind!r} resource found",
                )
            )
            continue
        attributes[relation_rule.target_attribute] = ref


def map_graph(
    graph: ResourceGraph,
    rules: list[Rule] | None = None,
    lookup_tables: dict | None = None,
) -> MappingResult:
    """Apply the versioned rule set to every resource in the graph."""
    rules = rules if rules is not None else load_rules()
    lookup_tables = lookup_tables if lookup_tables is not None else _load_lookup_tables()
    rules_by_kind = {rule.from_.kind: rule for rule in rules}

    result = MappingResult()
    for resource in graph.resources:
        rule = rules_by_kind.get(resource.kind)
        if rule is None:
            result.unsupported.append(resource.id)
            continue

        attributes = dict(rule.defaults)
        _apply_attribute_rules(resource, rule, lookup_tables, attributes, result.gaps)
        _apply_relation_rules(resource, graph, rule, rules_by_kind, attributes, result.gaps)

        result.mapped.append(
            MappedResource(
                source_id=resource.id,
                terraform_type=rule.to.terraform_type,
                name=resource.attributes.get("name", resource.id),
                attributes=attributes,
                caveats=rule.caveats,
                confidence=rule.confidence,
                rule_id=rule.id,
                tier=_tier_for_rule(rule),
            )
        )
    return result
