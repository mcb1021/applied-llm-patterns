# Agent Orchestration — plan, fan out, synthesize

A ~130-line multi-agent orchestrator: a **planner** call splits a task into
independent subtasks, **worker** calls run them concurrently (bounded), and a
**synthesizer** call merges the outputs into one answer. Built on the Anthropic
SDK (`claude-opus-4-8`), with the model backend injected so the orchestration
logic runs — and is tested — without a network or an API key.

```bash
pip install anthropic
export ANTHROPIC_API_KEY=...
python orchestrate.py "Compare three note-taking apps for a solo founder"

python test_orchestrate.py     # 4 smoke tests, no network, no key
```

## Why this design

**1. The model backend is injected, so the orchestration is testable.**
Every model call goes through one `complete(system, prompt, schema=None)`
function passed into the `Orchestrator`. The default talks to the Anthropic SDK;
the tests pass a fake that returns canned plans and echoes work. That one seam is
what lets you assert the behavior that actually matters — fan-out happened, a
failed worker was tolerated, an atomic task skipped the merge — with zero LLM
calls. Orchestration code that can only be exercised by spending tokens against a
live model is orchestration code that never gets tested.

**2. A failed worker is a result, not a crash.**
Workers run under `asyncio.gather`, and each `_work` catches its own exceptions
and returns a `WorkerResult(ok=False)`. One subtask hitting a rate limit or a bad
response doesn't take down the whole run — the synthesizer is handed what
succeeded, told which parts are `[INCOMPLETE]`, and instructed to note the gap
rather than paper over it. Partial answers beat an all-or-nothing failure.

**3. Concurrency is bounded.**
A `Semaphore(max_concurrency)` caps how many workers hit the API at once. Fan-out
without a bound is how you turn one user request into a rate-limit storm; the cap
keeps the pattern usable on a real account.

**4. One subtask is a valid plan.**
The planner is told to return an atomic task unchanged, and `run` skips the
synthesizer entirely when there's a single result — no second model call to
"merge" one thing. The orchestrator doesn't manufacture parallelism that isn't in
the task; it spends an extra call only when there's genuinely something to split.

## Trade-offs / limitations

- **Independent subtasks only.** This is fan-out/fan-in: workers don't see each
  other's output. Tasks where step 2 needs step 1's result want a pipeline, not
  this — a different (and simpler) shape.
- **Planner quality is the ceiling.** A bad decomposition produces a bad answer.
  For high-stakes runs, validate or constrain the plan (cap subtask count, require
  a schema — already done here) before fanning out.
- **No shared memory or retries.** A failed worker is reported, not retried. Add a
  retry wrapper around `_work` if your backend is flaky; keep the orchestrator
  honest about what it does by default.
- **Cost scales with fan-out.** N subtasks is N+2 model calls (plan + N workers +
  synthesize). Worth it when the subtasks are genuinely parallel and slow; wasteful
  on a task one call would answer.
