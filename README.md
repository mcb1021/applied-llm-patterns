# applied-llm-patterns

Small, production-tested patterns from a solo-operator LLM stack — the kind of plumbing
that doesn't show up in framework tutorials but decides whether an agent system is
reliable or flaky in real use.

Each directory is one pattern: a working, dependency-light example plus a README that
explains **the design choice and the trade-off being made** — because the code is the
easy part; knowing *why* it's shaped that way is the transferable skill.

These were extracted and sanitized from a private system that runs day-to-day operations
for a one-person business (outbound, content, scheduling, lightweight automation). No
proprietary data ships here — just the patterns.

## Patterns

| Pattern | What it demonstrates |
|---|---|
| [`llm-router/`](./llm-router) | Task-type → model routing as **data**; quality-as-policy over premature cost optimization; fallback as a floor, not a queue. |
| [`mcp-server/`](./mcp-server) | A custom **Model Context Protocol** server: expose a deterministic checker as LLM tools so the model decides *what* to check and code decides *whether each rule is met*. |
| [`agent-orchestration/`](./agent-orchestration) | **Plan → fan out → synthesize** multi-agent orchestration with an injected model backend, so the logic is tested without a network; a failed worker degrades, it doesn't crash. |
| [`checkpoint-hook/`](./checkpoint-hook) | Taking the model **out of the compliance loop** — a PostToolUse hook does the work the model would otherwise be asked (and fail) to do reliably. |

## Principles these share

1. **Make the policy data.** Routing tables, thresholds, and task maps live as flat
   config you can read at a glance — not buried in control flow that drifts.
2. **Don't ask the model to do what a hook can guarantee.** Anything that must happen
   on a schedule shouldn't depend on the model remembering to do it.
3. **Smallest model that holds quality, never smaller.** Cost optimization that quietly
   degrades voice-sensitive output costs more than it saves.
4. **Fail loud, don't queue silently.** Simple, honest failure modes beat hidden
   durability that makes latency unpredictable.
5. **Let the model judge; let code decide facts.** Don't ask a model to verify what a
   deterministic checker can settle — expose the checker as a tool and let the model
   choose when to call it and how to act on the result.

## Running

Each pattern is self-contained. For the router:

```bash
cd llm-router
node test/router.test.js     # smoke tests, no network required
```

For the MCP server:

```bash
cd mcp-server
pip install mcp
python server.py             # speaks MCP over stdio; point any MCP client at it
python test_rulecheck.py     # 5 smoke tests, no network
```

For the orchestrator:

```bash
cd agent-orchestration
python test_orchestrate.py   # 4 smoke tests, no network, no API key
```

## License

MIT — see [LICENSE](./LICENSE).
