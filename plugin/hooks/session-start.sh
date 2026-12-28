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
    # The first call of a version fetches it. Claude Code drops all that a hook past its timeout printed, so past 6 seconds this one goes on without the tool and leaves the fetch running.
    answer="$(mktemp)"
    (cd "$PROJECT_DIR" && exec "$SCRIPT_DIR/../bin/memento" help) >"$answer" 2>&1 &
    launcher=$!
    while kill -0 "$launcher" 2>/dev/null && [ "$SECONDS" -lt 6 ]; do sleep 0.1; done
    if kill -0 "$launcher" 2>/dev/null; then
      echo "the memento tool is still being fetched: run memento patdown in a minute; if it does not run then, read the records as the pat-down skill says."
    elif wait "$launcher"; then
      echo "memento patdown:"
      (cd "$PROJECT_DIR" && "$SCRIPT_DIR/../bin/memento" patdown 2>&1) || echo "patdown did not run; read the records yourself, as the pat-down skill says."
      echo
      echo "memento verbs:"
      # Names alone: past 10,000 characters Claude Code shows a hook's first 2,000 and files the rest.
      sed -n 's/^\([a-z_ ]*\): .*/\1/p' "$answer" | paste -sd, - | sed 's/,/, /g'
      echo "What each does: memento help."
    else
      cat "$answer"
      echo "the memento tool did not run: follow the steps each skill describes; read the records as the pat-down skill says."
    fi
    rm -f "$answer"
  else
    echo "uv is not installed, so the memento tool is unavailable: follow the steps each skill describes; read the records as the pat-down skill says."
  fi
fi
exit 0
