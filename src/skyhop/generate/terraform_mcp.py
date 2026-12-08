"""Terraform MCP server client - grounds emitted resource arguments against
real provider docs (goal.md SS9, SS16).

Connects over stdio to HashiCorp's Terraform MCP server
(https://developer.hashicorp.com/terraform/mcp-server). That server's own
reference docs don't reliably pin its tool names (the README's own example
tool isn't in its reference tables) and the docs tools return markdown, not a
structured schema - so this client discovers the right tool via
`list_tools()` at connect time and parses argument names out of the markdown
itself, instead of hardcoding a tool name or a response shape that isn't
actually documented.

HashiCorp's README says: "Do not use the MCP server with untrusted MCP
clients or LLMs." Only call this from trusted, server-side code with
sanitized inputs - never pass it raw user/resource text.

Running the real server needs Docker and network access to pull the image,
neither available in this sandbox, so `TerraformMcpGrounder` itself is
untested here (same opt-in posture as the Phase 2 LocalStack smoke test) -
what's testable without a live server (markdown parsing, the missing-argument
check) has full unit coverage below.
"""

import re
from typing import Protocol

from skyhop.mapping.engine import MappedResource

DEFAULT_SERVER_COMMAND = ["docker", "run", "-i", "--rm", "hashicorp/terraform-mcp-server:1.5.0"]

# Candidates in preference order - the README's example (search_provider_docs)
# isn't in the server's own reference tables, so fall back to the documented
# get_provider_details if it's the one actually registered.
DOCS_TOOL_CANDIDATES = ("search_provider_docs", "get_provider_details")

# HashiCorp's generated provider docs list arguments as top-level bullets,
# e.g. "* `cidr_block` - (Required) The CIDR block for the VPC."
_ARG_BULLET = re.compile(r"^\s*[-*]\s*`([a-zA-Z0-9_]+)`", re.MULTILINE)


class SchemaGrounder(Protocol):
    async def known_arguments(self, provider: str, terraform_type: str) -> set[str]: ...


def extract_known_arguments(markdown_docs: str) -> set[str]:
    """Argument names from a provider doc page's markdown."""
    return set(_ARG_BULLET.findall(markdown_docs))


def missing_attributes(attributes: dict, known_arguments: set[str]) -> list[str]:
    """Attribute keys with no match in the real provider docs - likely invented.

    An empty known_arguments set means the docs didn't parse (or the lookup
    failed) - never flag anything in that case, a parsing gap isn't evidence
    of a bad attribute.
    """
    if not known_arguments:
        return []
    return sorted(key for key in attributes if key not in known_arguments)


class TerraformMcpGrounder:
    """Talks to a real, locally-run Terraform MCP server over stdio."""

    def __init__(self, command: list[str] | None = None):
        self._command = command or DEFAULT_SERVER_COMMAND

    async def known_arguments(self, provider: str, terraform_type: str) -> set[str]:
        # Imported lazily: the mcp SDK's stdio transport isn't exercised
        # outside a real server run, and keeping it out of this method's
        # callers' import path keeps the rest of this module testable without it.
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(command=self._command[0], args=self._command[1:])
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            available = {tool.name for tool in (await session.list_tools()).tools}
            tool_name = next((c for c in DOCS_TOOL_CANDIDATES if c in available), None)
            if tool_name is None:
                raise RuntimeError(
                    f"terraform-mcp-server exposes none of {DOCS_TOOL_CANDIDATES}; "
                    f"it offers: {sorted(available)}"
                )
            result = await session.call_tool(
                tool_name, {"provider": provider, "resource": terraform_type}
            )
            text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
            return extract_known_arguments(text)


async def ground(
    grounder: SchemaGrounder, provider: str, mapped: MappedResource
) -> list[str]:
    """Attribute names on `mapped` the real provider docs don't recognize."""
    known = await grounder.known_arguments(provider, mapped.terraform_type)
    return missing_attributes(mapped.attributes, known)
