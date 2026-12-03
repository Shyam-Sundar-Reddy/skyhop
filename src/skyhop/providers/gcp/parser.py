from pathlib import Path

import hcl2

from skyhop.model import Relation, Resource, ResourceGraph

# v0 resource slice (goal.md SS7.1) - source_type -> canonical kind.
KIND_BY_SOURCE_TYPE = {
    "google_compute_network": "compute.network",
    "google_compute_subnetwork": "compute.subnetwork",
    "google_compute_firewall": "compute.firewall",
    "google_compute_instance": "compute.instance",
    "google_compute_disk": "compute.disk",
    "google_compute_address": "compute.address",
    "google_storage_bucket": "storage.bucket",
    "google_sql_database_instance": "sql.instance",
    "google_dns_managed_zone": "dns.zone",
    "google_service_account": "iam.service_account",
}


def parse_directory(path: str | Path) -> ResourceGraph:
    """Parse every .tf file in path into a ResourceGraph.

    Unsupported resource types are skipped, not dropped silently: callers can
    diff the .tf source against the returned graph to see what was skipped.
    """
    resources = []
    for tf_file in sorted(Path(path).glob("*.tf")):
        resources.extend(_parse_file(tf_file))

    graph = ResourceGraph(resources=resources)
    _resolve_relations(graph)
    return graph


def _parse_file(tf_file: Path) -> list[Resource]:
    with tf_file.open(encoding="utf-8") as f:
        document = hcl2.load(f)

    resources = []
    for block in document.get("resource", []):
        for raw_source_type, named_blocks in block.items():
            source_type = _unquote(raw_source_type)
            kind = KIND_BY_SOURCE_TYPE.get(source_type)
            if kind is None:
                continue
            for raw_name, attributes in named_blocks.items():
                name = _unquote(raw_name)
                resources.append(
                    Resource(
                        id=f"{source_type}.{name}",
                        kind=kind,
                        source_type=source_type,
                        attributes=_clean(attributes),
                    )
                )
    return resources


def _unquote(value: str) -> str:
    """python-hcl2 keeps HCL string-literal quotes in the raw dict it returns
    (labels and attribute values alike) so literals stay distinguishable from
    bare expressions - strip them back off for our own attribute values."""
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1]
    return value


def _clean(value: object) -> object:
    if isinstance(value, str):
        return _unquote(value)
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if k != "__is_block__"}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def _resolve_relations(graph: ResourceGraph) -> None:
    """Find every other resource id referenced in a resource's attributes.

    HCL2 keeps unresolved expressions (e.g. "${google_compute_network.vpc.id}")
    as plain strings, so a substring scan against known ids is enough - no
    expression evaluation needed.
    """
    known_ids = {r.id for r in graph.resources}
    for resource in graph.resources:
        referenced: set[str] = set()
        _scan_for_references(resource.attributes, known_ids, referenced)
        referenced.discard(resource.id)
        resource.relations = [
            Relation(type="references", target=target) for target in sorted(referenced)
        ]


def _scan_for_references(value: object, known_ids: set[str], found: set[str]) -> None:
    if isinstance(value, str):
        found.update(resource_id for resource_id in known_ids if resource_id in value)
    elif isinstance(value, dict):
        for v in value.values():
            _scan_for_references(v, known_ids, found)
    elif isinstance(value, list):
        for v in value:
            _scan_for_references(v, known_ids, found)
