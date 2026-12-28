#!/usr/bin/env bash
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$HERE/logs/server.pid" ]; then
  PID="$(cat "$HERE/logs/server.pid")"
  kill "$PID" 2>/dev/null || true
  rm -f "$HERE/logs/server.pid"
fi
