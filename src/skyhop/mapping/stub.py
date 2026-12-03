"""Temporary hardcoded GCP -> AWS mapping.

Stands in for the real, versioned rule engine (Phase 3 / goal.md SS7) so the
parse -> map -> emit -> validate engine can be proven end to end first. Every
mapper here is a deliberate placeholder: attribute values are "good enough to
emit", not reviewed for correctness. This whole module is deleted once
mapping/engine.py exists.
"""

from pydantic import BaseModel

from skyhop.model import Resource, ResourceGraph

MACHINE_TYPE_TO_INSTANCE_TYPE = {
    "e2-small": "t3.small",
    "e2-medium": "t3.medium",
    "e2-standard-4": "t3.xlarge",
}

DATABASE_VERSION_TO_ENGINE = {
    "POSTGRES_15": ("postgres", "15"),
    "MYSQL_8_0": ("mysql", "8.0"),
}


class MappedResource(BaseModel):
    source_id: str
    terraform_type: str
    name: str
    attributes: dict = {}


def map_graph(graph: ResourceGraph) -> list[MappedResource]:
    """Map every resource with a known kind; unsupported kinds are skipped."""
    mapped = []
    for resource in graph.resources:
        mapper = _MAPPERS.get(resource.kind)
        if mapper is not None:
            mapped.append(mapper(resource))
    return mapped


def _map_network(resource: Resource) -> MappedResource:
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_vpc",
        name=resource.attributes.get("name", resource.id),
        attributes={"cidr_block": "10.0.0.0/16"},
    )


def _map_subnetwork(resource: Resource) -> MappedResource:
    region = resource.attributes.get("region", "us-east-1")
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_subnet",
        name=resource.attributes.get("name", resource.id),
        attributes={
            "cidr_block": resource.attributes.get("ip_cidr_range", "10.0.1.0/24"),
            "availability_zone": f"{region}a",
        },
    )


def _map_firewall(resource: Resource) -> MappedResource:
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_security_group",
        name=resource.attributes.get("name", resource.id),
        attributes={"description": "Migrated from GCP firewall rule - needs manual review"},
    )


def _map_instance(resource: Resource) -> MappedResource:
    machine_type = resource.attributes.get("machine_type", "")
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_instance",
        name=resource.attributes.get("name", resource.id),
        attributes={
            "instance_type": MACHINE_TYPE_TO_INSTANCE_TYPE.get(machine_type, "t3.medium"),
            "ami": "ami-00000000000000000",
        },
    )


def _map_disk(resource: Resource) -> MappedResource:
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_ebs_volume",
        name=resource.attributes.get("name", resource.id),
        attributes={
            "size": resource.attributes.get("size", 10),
            "availability_zone": resource.attributes.get("zone", "us-east-1a"),
        },
    )


def _map_address(resource: Resource) -> MappedResource:
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_eip",
        name=resource.attributes.get("name", resource.id),
        attributes={"domain": "vpc"},
    )


def _map_storage_bucket(resource: Resource) -> MappedResource:
    name = resource.attributes.get("name", resource.id)
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_s3_bucket",
        name=name,
        attributes={"bucket": name},
    )


def _map_sql_instance(resource: Resource) -> MappedResource:
    engine, engine_version = DATABASE_VERSION_TO_ENGINE.get(
        resource.attributes.get("database_version", ""), ("postgres", "15")
    )
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_db_instance",
        name=resource.attributes.get("name", resource.id),
        attributes={"engine": engine, "engine_version": engine_version},
    )


def _map_dns_zone(resource: Resource) -> MappedResource:
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_route53_zone",
        name=resource.attributes.get("name", resource.id),
        attributes={"name": resource.attributes.get("dns_name", "")},
    )


def _map_service_account(resource: Resource) -> MappedResource:
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_iam_role",
        name=resource.attributes.get("account_id", resource.id),
        attributes={"needs_review": True},
    )


_MAPPERS = {
    "compute.network": _map_network,
    "compute.subnetwork": _map_subnetwork,
    "compute.firewall": _map_firewall,
    "compute.instance": _map_instance,
    "compute.disk": _map_disk,
    "compute.address": _map_address,
    "storage.bucket": _map_storage_bucket,
    "sql.instance": _map_sql_instance,
    "dns.zone": _map_dns_zone,
    "iam.service_account": _map_service_account,
}
