#!/bin/bash
# checkpoint-counter.sh — a PostToolUse hook that writes a running checkpoint log
# of an agent session, instead of *asking the model* to checkpoint.
#
# The problem this solves:
#   Agents are bad at remembering to log their own progress. If you put "checkpoint
#   every N steps" in the system prompt, the model treats it as a soft suggestion and
#   skips it under load. This hook removes the model from the compliance loop entirely:
#   the harness fires it after every tool call, it counts, and on a threshold it appends
#   a short checkpoint line to a session log. Deterministic, not best-effort.
#
# How it works (Claude Code hook contract):
#   The harness pipes a JSON event on stdin, e.g.
#     {"session_id":"...","tool_name":"Write","tool_input":{"file_path":"/abs/path"}}
#   This script extracts a human label (file path, or first 60 chars of a Bash command),
#   appends it to an event buffer, bumps a counter, and on threshold flushes a deduped
#   one-line summary of recent activity into the session log.
#
# Wire it up via .claude/settings.json (see settings.example.json):
#   - SessionStart → `checkpoint-counter.sh init`   (creates log, resets counters)
#   - PostToolUse  → `checkpoint-counter.sh check`   (reads the JSON event on stdin)
#
# Modes:
#   init   — ensure today's session log exists; reset counter + event buffer
#   check  — read JSON event from stdin; label + buffer + bump + checkpoint-on-threshold

set -u

# --- Config (override via env) ---------------------------------------------
WORKDIR="${WORKDIR:-$PWD}"
LOG_DIR="${CHECKPOINT_LOG_DIR:-$WORKDIR/.session-log}"
THRESHOLD="${CHECKPOINT_THRESHOLD:-5}"
COUNTER_FILE="${TMPDIR:-/tmp}/agent-checkpoint-count"
EVENTS_FILE="${TMPDIR:-/tmp}/agent-checkpoint-events"
TODAY=$(date +%Y-%m-%d)
DAY_LONG=$(date +%A)
LOG_FILE="$LOG_DIR/$TODAY.md"

_short_path() {
  local p="$1"
  if [[ "$p" == "$WORKDIR"/* ]]; then
    echo "${p#$WORKDIR/}"
  else
    basename "$p"
  fi
}

# Pull a value at a dotted path out of a JSON blob. No jq dependency — uses python3.
_json_value() {
  local key="$1"   # e.g. "tool_input.file_path"
  local json="$2"
  python3 -c "
import json, sys
try:
    d = json.loads(sys.argv[2])
    cur = d
    for part in sys.argv[1].split('.'):
        cur = cur.get(part, '') if isinstance(cur, dict) else ''
        if cur == '':
            break
    print(cur if cur else '', end='')
except Exception:
    pass
" "$key" "$json" 2>/dev/null
}

case "${1:-}" in
  init)
    mkdir -p "$LOG_DIR"
    if [ ! -f "$LOG_FILE" ]; then
      DAY_SHORT=$(echo "$DAY_LONG" | head -c 3)
      printf '# %s — %s\n\n' "$TODAY" "$DAY_SHORT" > "$LOG_FILE"
    fi
    echo "Session log: $LOG_FILE (checkpoints every $THRESHOLD tool calls)"
    echo 0 > "$COUNTER_FILE"
    : > "$EVENTS_FILE"
    ;;

  check)
    JSON=$(cat)
    TOOL=$(_json_value "tool_name" "$JSON")
    FILE_PATH=$(_json_value "tool_input.file_path" "$JSON")
    COMMAND=$(_json_value "tool_input.command" "$JSON")

    # If the agent edited the session log itself, treat that as a manual checkpoint
    # and reset — don't double-count.
    if [[ "$FILE_PATH" == *"$LOG_DIR"/* ]]; then
      echo 0 > "$COUNTER_FILE"
      : > "$EVENTS_FILE"
      exit 0
    fi

    # Build a short event label.
    if [ -n "$FILE_PATH" ]; then
      LABEL="$TOOL $(_short_path "$FILE_PATH")"
    elif [ -n "$COMMAND" ]; then
      CMD_SHORT=$(echo "$COMMAND" | tr '\n' ' ' | cut -c 1-60)
      LABEL="Bash: $CMD_SHORT"
    else
      LABEL="$TOOL"
    fi
    echo "$(date +%H:%M) $LABEL" >> "$EVENTS_FILE"

    # Bump counter.
    COUNT=0
    [ -f "$COUNTER_FILE" ] && COUNT=$(cat "$COUNTER_FILE" 2>/dev/null || echo 0)
    COUNT=$((COUNT + 1))
    echo $COUNT > "$COUNTER_FILE"

    # On threshold, flush a deduped one-liner into the session log.
    if [ "$COUNT" -ge "$THRESHOLD" ]; then
      mkdir -p "$LOG_DIR"
      if [ ! -f "$LOG_FILE" ]; then
        DAY_SHORT=$(echo "$DAY_LONG" | head -c 3)
        printf '# %s — %s\n\n' "$TODAY" "$DAY_SHORT" > "$LOG_FILE"
      fi
      EVENTS=$(tail -n "$COUNT" "$EVENTS_FILE" 2>/dev/null \
        | awk '{$1=""; sub(/^ /,""); print}' | awk '!seen[$0]++' | head -6 | paste -sd " · " -)
      TS=$(date +%H:%M)
      {
        if ! grep -q "^## Auto-checkpoint log" "$LOG_FILE"; then
          printf '\n## Auto-checkpoint log\n\n'
          printf '_Appended by `checkpoint-counter.sh` every %s tool calls. Orientation breadcrumbs, not a replacement for a real session summary._\n\n' "$THRESHOLD"
        fi
        echo "- [$TS] (after $COUNT calls): ${EVENTS:-(no specifics captured)}"
      } >> "$LOG_FILE"
      echo 0 > "$COUNTER_FILE"
      : > "$EVENTS_FILE"
      # Silent on success: stdout would be fed back to the model as hook output.
    fi
    ;;

  *)
    echo "Usage: $0 {init | check}  (check reads a JSON event from stdin)" >&2
    exit 64
    ;;
esac
