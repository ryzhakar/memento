#!/bin/bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="${CLAUDE_PROJECT_DIR:-.}"

# Gate: no charter, no project for memento to orient in.
[ -f "$PROJECT_DIR/CLAUDE.md" ] || exit 0

cat "$SCRIPT_DIR/templates/orientation-reminder.txt"

# With a memento schema in the project, print the measure itself; a failure leaves the reminder alone.
if [ -f "$PROJECT_DIR/.claude/memento.yaml" ]; then
  echo
  if command -v uv >/dev/null 2>&1; then
    # Claude Code drops all that a hook past its timeout (hooks.json) printed, the reminder too. So the tool runs beside this script, and past the limit the script ends without it: the first call of a version fetches it, and a machine just started reads it slowly from its disk.
    limit="${MEMENTO_START_SECONDS:-15}"
    answers="$(mktemp -d)"
    (
      cd "$PROJECT_DIR" && "$SCRIPT_DIR/../bin/memento" help >"$answers/help" 2>&1 || exit 1
      "$SCRIPT_DIR/../bin/memento" patdown >"$answers/patdown" 2>&1 || echo "patdown did not run; read the records yourself, as the pat-down skill says." >>"$answers/patdown"
    ) >/dev/null 2>&1 &
    tool=$!
    while kill -0 "$tool" 2>/dev/null && [ "$SECONDS" -lt "$limit" ]; do sleep 0.1; done
    if kill -0 "$tool" 2>/dev/null; then
      echo "the memento tool has not answered within $limit seconds; it may still be being fetched, or this machine has just started: run memento patdown in a minute; if it does not run then, read the records as the pat-down skill says."
    elif wait "$tool"; then
      echo "memento patdown:"
      cat "$answers/patdown"
      echo
      echo "memento verbs:"
      # Names alone: past 10,000 characters Claude Code shows a hook's first 2,000 and files the rest.
      sed -n 's/^\([a-z_ ]*\): .*/\1/p' "$answers/help" | paste -sd, - | sed 's/,/, /g'
      echo "What each does: memento help."
    else
      cat "$answers/help"
      echo "the memento tool did not run: follow the steps each skill describes; read the records as the pat-down skill says."
    fi
    rm -rf "$answers"
  else
    echo "uv is not installed, so the memento tool is unavailable: follow the steps each skill describes; read the records as the pat-down skill says."
  fi
fi
exit 0
