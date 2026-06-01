# LLM Router — task-type → model, as data

A ~150-line, zero-dependency router that maps a **task type** to the cheapest Claude
model that holds quality, calls the model, and returns a normalized result. Pulled
from a production solo-operator stack and sanitized.

```bash
node router.js --task=classify --prompt="Is this email a reply or a bounce? <text>"
node router.js --task=draft-email-cold --prompt="..." --json
echo "long text" | node router.js --task=summarize --stdin
```

```js
const { route } = require('./router');
const { response, model, cost_usd } = await route({
  task_type: 'summarize',
  prompt: longText,
});
```

## Why this design

**1. Routing is data, not control flow.**
The `ROUTING` table is the whole API surface. Adding a task type or moving a task to a
cheaper tier is a one-line edit with no code path to retest. Most routers bury this
decision inside `if/else` ladders that drift; keeping it as a flat object makes the
cost/quality policy auditable at a glance.

**2. Quality-as-policy, not cost-at-all-costs.**
An earlier version of this router sent light tasks (classify/tag/summarize) to a local
8B model to save money. It was deleted. At low-to-medium volume the savings were noise,
and the quality variance wasn't — an 8B model approximating a voice-sensitive draft is a
silent failure that costs more than the tokens it saves. The surviving rule:
*the smallest model that holds quality, never smaller.* Voice-sensitive task types
(`draft-email-*`, `follow-up`) are pinned to `sonnet` deliberately.

**3. Fallback is a floor, not a queue.**
On a 429/quota error the call retries **once** against `haiku` — the tier most likely to
still be available when higher tiers are throttled — then fails loudly. No backoff storm,
no hidden queue that makes latency unpredictable. A caller that needs durability adds it
on top; the router stays simple and honest about what it does.

**4. Shells out to the CLI on purpose.**
Calling the `claude` CLI (rather than the HTTP SDK) means auth, model aliases, and
fallback are handled by a tool that's already configured on the box, and the same router
works for both library and command-line callers. The trade-off — process spawn overhead
per call — is irrelevant at this volume and buys a lot of simplicity.

## Trade-offs / limitations

- **Process-per-call.** Fine for human-paced or batch work; not for high-QPS serving.
  For that, swap `runClaude` for an SDK client behind the same `route()` signature.
- **Single retry.** Deliberate. Durability belongs to the caller.
- **No streaming.** Returns the full response. Streaming would change the result shape.
- **CLI coupling.** Expects `claude` on PATH (override with `CLAUDE_BIN`).

## Config

| Env | Default | Purpose |
|---|---|---|
| `CLAUDE_BIN` | `claude` | Path to the Claude Code CLI |
| `WORKDIR` | `process.cwd()` | Directory the CLI runs in |

See `.env.example`. Run the smoke test with `node test/router.test.js`.
