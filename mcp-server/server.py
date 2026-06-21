"""A custom MCP server that exposes a deterministic document checker as LLM tools.

The pattern this demonstrates: an LLM should not eyeball a document for rule
violations one paragraph at a time — that's slow, costs tokens, and the model
will miss things or invent things. Put the rules in code (see rulecheck.py),
expose the checker over the Model Context Protocol, and let the model *call* it.
The model decides *what* to check and *how to act* on the findings; the
deterministic checker decides *whether each rule is actually met*.

Run it:
    pip install mcp
    python server.py            # speaks MCP over stdio

Point any MCP client at it (Claude Desktop, Claude Code, the Anthropic SDK's
MCP tool helpers) and the three tools below appear as callable tools.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

import rulecheck

mcp = FastMCP("doc-rulecheck")


@mcp.tool()
def list_rulesets() -> list[str]:
    """List the rulesets this server can check a document against."""
    return rulecheck.list_rulesets()


@mcp.tool()
def describe_ruleset(ruleset: str) -> str:
    """Explain what a named ruleset checks, so the model can pick the right one."""
    return rulecheck.describe_ruleset(ruleset)


@mcp.tool()
def check_document(text: str, ruleset: str = "final-report") -> dict:
    """Check a document against a ruleset. Returns structured findings (a redline),
    not prose — so the caller can act on each finding by line and rule id."""
    return rulecheck.check_document(text, ruleset)


if __name__ == "__main__":
    mcp.run()
