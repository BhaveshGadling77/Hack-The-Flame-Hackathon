#!/bin/bash
# Starts the demo page and opens it. On a Mac, double-click this file. On Linux, run ./start-gui.command
cd "$(dirname "$0")/engine" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v uv >/dev/null; then echo "uv is missing. Get it from https://docs.astral.sh/uv/ and start this again."; exit 1; fi
[ -f .env ] || echo "engine/.env is missing, so live questions may fail. Recorded runs still work."
PORT="${PORT:-8790}"
( for _ in $(seq 120); do
    if curl -s "http://127.0.0.1:$PORT/health" >/dev/null; then
      if command -v open >/dev/null; then open "http://127.0.0.1:$PORT"; else xdg-open "http://127.0.0.1:$PORT" >/dev/null 2>&1; fi
      break
    fi
    sleep 0.5
  done ) &
exec uv run gui.py --port "$PORT"
