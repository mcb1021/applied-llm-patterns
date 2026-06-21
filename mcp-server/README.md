# MCP Server — expose a deterministic checker as LLM tools

A ~150-line [Model Context Protocol](https://modelcontextprotocol.io) server that
hands an LLM three tools for reviewing a document against a ruleset. Built on the
official `mcp` Python SDK (`FastMCP`), speaks MCP over stdio, and drops into any
MCP client — Claude Desktop, Claude Code, or the Anthropic SDK's MCP helpers.

```bash
pip install mcp
python server.py          # serves over stdio
```

Tools exposed:

| Tool | Returns |
|---|---|
| `list_rulesets()` | The ruleset names this server knows |
| `describe_ruleset(name)` | What that ruleset checks — so the model picks the right one |
| `check_document(text, ruleset)` | Structured findings (a redline): line, rule id, severity, message |

## Why this design

**1. The model decides what to check; code decides whether the rule is met.**
Asking a model to "read this and flag rule violations" is the wrong division of
labor — it's slow, spends tokens re-reading, and at scale it misses real
violations and invents fake ones. The durable split is: the deterministic
checker owns the verdict on each rule, and the model owns judgment — which
ruleset applies, how to phrase the findings, what to do next. MCP is the seam
that lets them collaborate instead of one impersonating the other.

**2. The ruleset registry is the whole API surface.**
A rule is a pure `(lines) -> [Finding]` function. A ruleset is a named list of
rules. Supporting a new document class is one registration in `RULESETS` with no
other change — the same move a plan-review system makes when it onboards a new
jurisdiction's comment library. Keeping the extension point as flat data, not
buried in control flow, is what makes the server cheap to grow.

**3. Findings are structured, not prose.**
`check_document` returns `{line, rule_id, severity, message}` per finding, sorted
by line — a redline, not a paragraph. The caller can act on each finding by
location and rule without re-reading the document, and a `passed` boolean keyed
off `blocker`-severity findings gives a one-glance gate. Returning prose here
would force every consumer to re-parse what the server already knew exactly.

**4. Three tools, not one.**
Discovery (`list_rulesets` / `describe_ruleset`) is split from the action
(`check_document`). A single "check this somehow" tool forces the model to guess
what's available; letting it orient first, then act with the right ruleset, is
both more reliable and cheaper than a mega-tool that hides its own options.

## Trade-offs / limitations

- **The shipped rulesets are illustrative.** `final-report` (required sections,
  no leftover placeholders) and `plain-language` (sentence length) exist to show
  the shape. Real value comes from the rules *you* register — the framework is
  the point, not the two examples.
- **Deterministic checks only.** Rules are regex/heuristic. A rule that needs
  semantic judgment ("is this argument supported?") doesn't belong here — that's
  the model's half of the split, not the checker's.
- **stdio transport.** Fine for local clients and subprocess use. A networked
  deployment would wrap the same tools in an HTTP/SSE transport; the rule and
  ruleset code is unchanged.
- **No document parsing.** Input is text. PDFs/DOCX get converted upstream before
  they reach `check_document`.

## Wiring it to a client

Any MCP client launches it as a subprocess. For Claude Code / Claude Desktop, add
to the MCP config:

```json
{
  "mcpServers": {
    "doc-rulecheck": { "command": "python", "args": ["server.py"] }
  }
}
```

From the Anthropic Python SDK, convert its tools for the tool runner with
`anthropic.lib.tools.mcp` (`pip install "anthropic[mcp]"`) and the model can call
`check_document` mid-conversation.
