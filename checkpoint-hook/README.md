# Checkpoint Hook — deterministic session logging for coding agents

A PostToolUse hook that writes a running checkpoint log of an agent session **without
asking the model to do it.** Drop-in for Claude Code; the pattern generalizes to any
agent harness that exposes tool-call hooks.

## The problem

"Checkpoint your progress every few steps" is a classic system-prompt instruction that
agents quietly ignore. The model is busy doing the task; logging its own progress is the
first thing it drops under load. So your session logs are empty exactly when a run goes
long and you most need to reconstruct what happened.

## The pattern: take the model out of the compliance loop

Anything that *must* happen on a schedule shouldn't depend on the model choosing to do
it. The harness already fires a hook after every tool call — so let the hook count, and
let it write. The model can't forget a hook.

```
SessionStart ─→ checkpoint-counter.sh init     # create log, reset counters
PostToolUse  ─→ checkpoint-counter.sh check     # count; flush a line every N calls
```

On the Nth tool call the hook appends one deduped line — timestamp + the last few files
touched / commands run — to a dated session log:

```markdown
## Auto-checkpoint log

- [11:43] (after 5 calls): router.js · README.md · Bash: node test/router.test.js
- [11:51] (after 5 calls): checkpoint-counter.sh · settings.example.json
```

## Why it's built this way

- **No `jq` dependency.** JSON extraction uses `python3`, which is on every box this
  runs on. One fewer thing to install on a fresh machine.
- **Dedupe + truncate.** Five calls editing the same file collapse to one entry; the line
  is capped at six items. The log stays skimmable instead of becoming a keystroke dump.
- **Self-edit detection.** If the agent edits the session log itself (a real, manual
  checkpoint), the counter resets so you don't get a redundant auto-line right after.
- **Silent on success.** Hook stdout is fed back to the model as context, so the happy
  path prints nothing — no token tax, no noise in the agent's window.
- **Env-configurable.** `CHECKPOINT_THRESHOLD`, `CHECKPOINT_LOG_DIR`, `WORKDIR` override
  the defaults; nothing is hard-coded to one machine.

## Trade-offs / limitations

- **Breadcrumbs, not a summary.** This captures *what was touched*, not *why*. It's there
  so a cold reader (or the model after a context reset) can orient, not to replace a
  real end-of-session summary.
- **Wall-clock timestamps only.** No durations or token counts; add them in the `check`
  branch if you want them.
- **Bash + python3 + GNU coreutils.** Written for Linux/WSL/macOS shells.

## Setup

1. Copy `checkpoint-counter.sh` into your project (e.g. `scripts/`), `chmod +x` it.
2. Merge `settings.example.json` into `.claude/settings.json`.
3. Start a session and run a few tools — watch `.session-log/<date>.md` fill in.
