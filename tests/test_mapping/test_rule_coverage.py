"""Rule-pack coverage harness (Phase 3.4).

Every versioned rule in rule_definitions/ must have at least one real
fixture resource exercising it, and every v0 fixture resource must have a
matching rule. A rule added without fixture coverage, or a fixture kind
added without a rule, should fail here loudly - not pass silently and
surface as a missing resource later, in a real migration.
"""

from pathlib import Path

from skyhop.mapping.engine import map_graph
from skyhop.mapping.rules import load_rules
from skyhop.providers.gcp.parser import parse_directory

FIXTURES_DIR = Path(__file__).parent.parent.parent / "fixtures" / "v0-sample"


def test_every_rule_has_at_least_one_fixture_resource():
    rule_kinds = {rule.from_.kind for rule in load_rules()}
    fixture_kinds = {resource.kind for resource in parse_directory(FIXTURES_DIR).resources}
    missing = rule_kinds - fixture_kinds
    assert not missing, f"rules with no fixture coverage: {missing}"


def test_every_fixture_resource_kind_has_a_matching_rule():
    graph = parse_directory(FIXTURES_DIR)
    result = map_graph(graph, rules=load_rules())
    assert result.unsupported == [], f"fixture resources with no rule: {result.unsupported}"


def test_mapping_the_v0_fixture_set_produces_no_gaps():
    """The v0 fixtures were written to exercise every rule cleanly: this
    pins today's gap count at zero so a future rule or fixture change that
    introduces an unresolved attribute is caught here, not downstream."""
    graph = parse_directory(FIXTURES_DIR)
    result = map_graph(graph, rules=load_rules())
    assert result.gaps == []
