import asyncio

from skyhop.generate.terraform_mcp import (
    extract_known_arguments,
    ground,
    missing_attributes,
)
from skyhop.mapping.engine import MappedResource

AWS_SUBNET_DOCS = """
## Argument Reference

This resource supports the following arguments:

* `vpc_id` - (Required) The VPC ID.
* `cidr_block` - (Required) The CIDR block for the subnet.
* `availability_zone` - (Optional) AZ for the subnet.
"""


def test_extract_known_arguments_parses_doc_bullets():
    assert extract_known_arguments(AWS_SUBNET_DOCS) == {
        "vpc_id",
        "cidr_block",
        "availability_zone",
    }


def test_extract_known_arguments_on_unparseable_text_is_empty():
    assert extract_known_arguments("no bullets here at all") == set()


def test_missing_attributes_flags_unrecognized_keys():
    known = {"vpc_id", "cidr_block", "availability_zone"}
    attributes = {"vpc_id": "...", "made_up_arg": "x"}

    assert missing_attributes(attributes, known) == ["made_up_arg"]


def test_missing_attributes_never_flags_when_docs_did_not_parse():
    assert missing_attributes({"anything": "x"}, set()) == []


class _FakeGrounder:
    def __init__(self, known: set[str]):
        self._known = known

    async def known_arguments(self, provider: str, terraform_type: str) -> set[str]:
        assert provider == "aws"
        assert terraform_type == "aws_subnet"
        return self._known


def test_ground_calls_through_to_the_grounder_and_flags_unknown_attributes():
    mapped = MappedResource(
        source_id="google_compute_subnetwork.app",
        terraform_type="aws_subnet",
        name="app",
        attributes={"vpc_id": "aws_vpc.vpc.id", "made_up_arg": "x"},
    )
    grounder = _FakeGrounder({"vpc_id", "cidr_block", "availability_zone"})

    result = asyncio.run(ground(grounder, "aws", mapped))

    assert result == ["made_up_arg"]
