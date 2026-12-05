"""Temporary hardcoded GCP -> AWS mapping.

Stands in for the real, versioned rule engine (Phase 3 / goal.md SS7) so the
parse -> map -> emit -> validate engine can be proven end to end first. Every
mapper here is a deliberate placeholder: attribute values are "good enough to
pass terraform validate/plan", not reviewed for correctness. This whole
module is deleted once mapping/engine.py exists.
"""

import json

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

# kind -> AWS terraform_type, so a relation's target id can be turned into a
# same-run Terraform reference without a second lookup table.
KIND_TO_TERRAFORM_TYPE = {
    "compute.network": "aws_vpc",
    "compute.subnetwork": "aws_subnet",
    "compute.firewall": "aws_security_group",
    "compute.instance": "aws_instance",
    "compute.disk": "aws_ebs_volume",
    "compute.address": "aws_eip",
    "storage.bucket": "aws_s3_bucket",
    "sql.instance": "aws_db_instance",
    "dns.zone": "aws_route53_zone",
    "iam.service_account": "aws_iam_role",
}

EC2_TRUST_POLICY = json.dumps(
    {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "ec2.amazonaws.com"},
                "Action": "sts:AssumeRole",
            }
        ],
    }
)


class Ref(str):
    """An attribute value that is a raw Terraform expression (e.g. a resource
    reference), not a string literal - the emitter must not quote it."""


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
            mapped.append(mapper(resource, graph))
    return mapped


def _ref_to(graph: ResourceGraph, resource: Resource, target_kind: str) -> Ref | None:
    """First relation target of the given kind, as an `aws_type.local_name.id` ref."""
    for relation in resource.relations:
        target = graph.by_id(relation.target)
        if target is not None and target.kind == target_kind:
            terraform_type = KIND_TO_TERRAFORM_TYPE[target_kind]
            local_name = target.id.split(".", 1)[1]
            return Ref(f"{terraform_type}.{local_name}.id")
    return None


def _map_network(resource: Resource, graph: ResourceGraph) -> MappedResource:
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_vpc",
        name=resource.attributes.get("name", resource.id),
        attributes={"cidr_block": "10.0.0.0/16"},
    )


def _map_subnetwork(resource: Resource, graph: ResourceGraph) -> MappedResource:
    region = resource.attributes.get("region", "us-east-1")
    attributes = {
        "cidr_block": resource.attributes.get("ip_cidr_range", "10.0.1.0/24"),
        "availability_zone": f"{region}a",
    }
    vpc_ref = _ref_to(graph, resource, "compute.network")
    if vpc_ref is not None:
        attributes["vpc_id"] = vpc_ref
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_subnet",
        name=resource.attributes.get("name", resource.id),
        attributes=attributes,
    )


def _map_firewall(resource: Resource, graph: ResourceGraph) -> MappedResource:
    attributes = {"description": "Migrated from GCP firewall rule - needs manual review"}
    vpc_ref = _ref_to(graph, resource, "compute.network")
    if vpc_ref is not None:
        attributes["vpc_id"] = vpc_ref
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_security_group",
        name=resource.attributes.get("name", resource.id),
        attributes=attributes,
    )


def _map_instance(resource: Resource, graph: ResourceGraph) -> MappedResource:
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


def _map_disk(resource: Resource, graph: ResourceGraph) -> MappedResource:
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_ebs_volume",
        name=resource.attributes.get("name", resource.id),
        attributes={
            "size": resource.attributes.get("size", 10),
            "availability_zone": resource.attributes.get("zone", "us-east-1a"),
        },
    )


def _map_address(resource: Resource, graph: ResourceGraph) -> MappedResource:
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_eip",
        name=resource.attributes.get("name", resource.id),
        attributes={"domain": "vpc"},
    )


def _map_storage_bucket(resource: Resource, graph: ResourceGraph) -> MappedResource:
    name = resource.attributes.get("name", resource.id)
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_s3_bucket",
        name=name,
        attributes={"bucket": name},
    )


def _map_sql_instance(resource: Resource, graph: ResourceGraph) -> MappedResource:
    engine, engine_version = DATABASE_VERSION_TO_ENGINE.get(
        resource.attributes.get("database_version", ""), ("postgres", "15")
    )
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_db_instance",
        name=resource.attributes.get("name", resource.id),
        attributes={
            "engine": engine,
            "engine_version": engine_version,
            # required by the aws_db_instance schema; kept minimal/placeholder
            # on purpose - real sizing/credentials are Phase 3's job.
            "instance_class": "db.t3.medium",
            "allocated_storage": 20,
            "username": "app_admin",
            # avoids a hard-coded password: AWS manages it in Secrets Manager.
            "manage_master_user_password": True,
        },
    )


def _map_dns_zone(resource: Resource, graph: ResourceGraph) -> MappedResource:
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_route53_zone",
        name=resource.attributes.get("name", resource.id),
        attributes={"name": resource.attributes.get("dns_name", "")},
    )


def _map_service_account(resource: Resource, graph: ResourceGraph) -> MappedResource:
    return MappedResource(
        source_id=resource.id,
        terraform_type="aws_iam_role",
        name=resource.attributes.get("account_id", resource.id),
        # draft trust policy only - goal.md SS3 says IAM mapping is always
        # needs_review, never auto-trusted.
        attributes={"assume_role_policy": EC2_TRUST_POLICY},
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
