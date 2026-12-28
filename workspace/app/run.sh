#!/usr/bin/env bash
# 启动沙盘静态服务器（幂等：已在跑则直接返回）
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PORT="${PORT:-4173}"
mkdir -p "$HERE/logs"
if [ -f "$HERE/logs/server.pid" ] && kill -0 "$(cat "$HERE/logs/server.pid")" 2>/dev/null; then
  echo "[run] already running (pid $(cat "$HERE/logs/server.pid")) on port $PORT"
  exit 0
fi
NODE_BIN="${NODE_BIN:-node}"
if ! command -v "$NODE_BIN" >/dev/null 2>&1; then
  for c in "$HOME/toolchain/node/bin/node" "$HOME/tools/node/bin/node"; do
    [ -x "$c" ] && NODE_BIN="$c" && break
  done
fi
nohup "$NODE_BIN" "$HERE/serve.mjs" "$PORT" > "$HERE/logs/server.log" 2>&1 &
echo $! > "$HERE/logs/server.pid"
for i in $(seq 1 50); do
  if curl -s -o /dev/null -w "%{http_code}" "127.0.0.1:$PORT/" | grep -q 200; then
    echo "[run] ready on port $PORT (pid $(cat "$HERE/logs/server.pid"))"
    exit 0
  fi
  sleep 0.2
done
echo "[run] server did not become ready; see $HERE/logs/server.log" >&2
exit 1
