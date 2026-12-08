"""Versioned mapping rule files (goal.md SS7.2) - the real, deterministic
mapping engine Phase 3 builds, replacing stub.py's hardcoded stand-in.

A rule is plain data: which GCP kind maps to which AWS terraform_type, which
attributes carry over (directly, or via a named lookup table), and the
rationale/caveats a human reviewing the migration report should see. The
engine (mapping/engine.py) is what actually applies these - this module only
loads and validates them.
"""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field

RULE_DEFINITIONS_DIR = Path(__file__).parent / "rule_definitions"


class FromRef(BaseModel):
    provider: str
    kind: str


class ToRef(BaseModel):
    provider: str
    terraform_type: str


class AttributeRule(BaseModel):
    source: str = Field(alias="from")
    target: str = Field(alias="to")
    table: str | None = None
    on_missing: str = "gap"

    model_config = {"populate_by_name": True}


class Rule(BaseModel):
    id: str
    version: int
    from_: FromRef = Field(alias="from")
    to: ToRef
    confidence: str
    attributes: list[AttributeRule] = []
    caveats: list[str] = []
    rationale: str = ""

    model_config = {"populate_by_name": True}


def load_rules(rules_dir: Path | None = None) -> list[Rule]:
    """Load and validate every *.yaml rule file in rules_dir (default:
    the bundled v0 rule set). Raises on a malformed rule - a bad rule file
    should fail loudly, not silently be skipped."""
    rules_dir = rules_dir or RULE_DEFINITIONS_DIR
    rules = []
    for path in sorted(rules_dir.glob("*.yaml")):
        data = yaml.safe_load(path.read_text())
        rules.append(Rule.model_validate(data))
    return rules
