"""Smoke tests for the orchestration logic. No network, no API key:

    python test_orchestrate.py

A fake `complete` stands in for the model so we can assert the orchestration
behavior — fan-out happens, a failed worker is tolerated, an atomic task skips
the synthesizer — without any LLM calls.
"""

import asyncio

from orchestrate import Orchestrator


def run(coro):
    return asyncio.run(coro)


def make_fake(plan, fail_on=None):
    """A complete() that returns `plan` for the planner call and echoes work for
    workers; raises for any subtask in `fail_on`."""
    fail_on = fail_on or set()

    async def complete(system, prompt, schema=None):
        if schema is not None:                       # planner call
            return {"subtasks": plan}
        if prompt in fail_on:                        # a worker we want to fail
            raise RuntimeError("boom")
        if prompt.startswith("Original task:"):      # synthesizer call
            return "MERGED:" + prompt
        return f"did:{prompt}"                        # a worker
    return complete


def test_fans_out_and_synthesizes():
    orch = Orchestrator(complete=make_fake(["a", "b", "c"]))
    out = run(orch.run("parent"))
    assert out.startswith("MERGED:"), out
    # all three subtask outputs reached the synthesizer
    for s in ("did:a", "did:b", "did:c"):
        assert s in out, out


def test_atomic_task_skips_synthesizer():
    orch = Orchestrator(complete=make_fake(["just one"]))
    out = run(orch.run("parent"))
    assert out == "did:just one", out  # single subtask returns directly, no merge


def test_failed_worker_is_tolerated():
    orch = Orchestrator(complete=make_fake(["a", "b"], fail_on={"b"}))
    out = run(orch.run("parent"))
    assert out.startswith("MERGED:")           # run still completes
    assert "did:a" in out                       # healthy worker present
    assert "[INCOMPLETE]" in out                # failed worker flagged, not dropped


def test_empty_plan_falls_back_to_whole_task():
    orch = Orchestrator(complete=make_fake([]))
    out = run(orch.run("parent"))
    assert out == "did:parent", out  # empty plan -> treat the task as one subtask


if __name__ == "__main__":
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
            passed += 1
    print(f"\n{passed} passed")
