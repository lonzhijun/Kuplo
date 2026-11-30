#!/usr/bin/env bash
# Developer entrypoint. The installed product is /Applications/Kuplo.app.
# Uses the same home, migration and service lifecycle as the desktop app.
set -euo pipefail
CORE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ARGS=(--port "${CONSOLE_PORT:-5400}")
[[ "${NO_OPEN:-0}" == "1" ]] || ARGS+=(--open)
exec "${PYTHON:-python3}" "$CORE/console/launch.py" "${ARGS[@]}" "$@"
