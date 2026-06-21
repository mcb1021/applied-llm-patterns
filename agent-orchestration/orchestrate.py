"""Planner -> workers -> synthesizer: fan a task out, run the parts concurrently,
merge the results. The orchestration most multi-agent tutorials hand-wave.

The shape:
    1. a *planner* call splits the task into independent subtasks
    2. *worker* calls run those subtasks concurrently (bounded)
    3. a *synthesizer* call merges the worker outputs into one answer

The model calls go through a single injected `complete` function, so the
orchestration logic is testable without a network or an API key (see
test_orchestrate.py) and the model backend is swappable.

Run it for real:
    pip install anthropic
    export ANTHROPIC_API_KEY=...
    python orchestrate.py "Compare three note-taking apps for a solo founder"
"""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import dataclass

MODEL = "claude-opus-4-8"

_PLAN_SCHEMA = {
    "type": "object",
    "properties": {"subtasks": {"type": "array", "items": {"type": "string"}}},
    "required": ["subtasks"],
    "additionalProperties": False,
}


@dataclass
class WorkerResult:
    subtask: str
    output: str
    ok: bool


class Orchestrator:
    """`complete(system, prompt, schema=None)` -> str (or dict when schema given).
    Inject a fake one in tests; the default talks to the Anthropic SDK."""

    def __init__(self, complete=None, max_concurrency: int = 4):
        self.complete = complete or _anthropic_complete
        self._sem = asyncio.Semaphore(max_concurrency)

    async def plan(self, task: str) -> list[str]:
        """Split into independent subtasks. One subtask is a valid plan — don't
        invent parallelism that isn't there."""
        result = await self.complete(
            system="You break a task into independent subtasks that can each be "
                   "done without the others' results. If the task is already "
                   "atomic, return it unchanged as a single subtask.",
            prompt=task,
            schema=_PLAN_SCHEMA,
        )
        subtasks = result.get("subtasks") if isinstance(result, dict) else None
        return subtasks or [task]

    async def _work(self, subtask: str) -> WorkerResult:
        """Run one subtask. A worker that throws becomes a failed result, not a
        crashed run — the synthesizer is told what's missing and works around it."""
        async with self._sem:  # bound concurrency; don't open 50 sockets at once
            try:
                output = await self.complete(
                    system="You complete one focused subtask. Be concise and concrete.",
                    prompt=subtask,
                )
                return WorkerResult(subtask, output, ok=True)
            except Exception as e:  # noqa: BLE001 — isolate one worker's failure
                return WorkerResult(subtask, f"(failed: {e})", ok=False)

    async def synthesize(self, task: str, results: list[WorkerResult]) -> str:
        brief = "\n\n".join(
            f"## {r.subtask}\n{r.output}" + ("" if r.ok else "  [INCOMPLETE]")
            for r in results
        )
        return await self.complete(
            system="You merge subtask results into one coherent answer to the "
                   "original task. Note any gaps from incomplete subtasks rather "
                   "than papering over them.",
            prompt=f"Original task:\n{task}\n\nSubtask results:\n{brief}",
        )

    async def run(self, task: str) -> str:
        subtasks = await self.plan(task)
        results = await asyncio.gather(*(self._work(s) for s in subtasks))
        if len(results) == 1:  # nothing to merge — skip the synthesizer call
            return results[0].output
        return await self.synthesize(task, list(results))


# --- Default backend: the Anthropic SDK ---------------------------------------

_client = None


async def _anthropic_complete(system: str, prompt: str, schema: dict | None = None):
    global _client
    if _client is None:
        from anthropic import AsyncAnthropic
        _client = AsyncAnthropic()
    kwargs = dict(
        model=MODEL,
        max_tokens=4096,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        thinking={"type": "adaptive"},  # current models: adaptive, not budget_tokens
    )
    if schema is not None:
        kwargs["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    msg = await _client.messages.create(**kwargs)
    text = next(b.text for b in msg.content if b.type == "text")
    return json.loads(text) if schema is not None else text


if __name__ == "__main__":
    task = " ".join(sys.argv[1:]) or "Explain what this orchestrator does, in one paragraph."
    print(asyncio.run(Orchestrator().run(task)))
