#!/usr/bin/env bash
# Idempotent start/restart for the shared-server deployment:
# Caddy (Basic Auth, 127.0.0.1:8085) -> Cloudflare quick tunnel -> Avatar (127.0.0.1:8791).
set -euo pipefail

HOME_DIR="${HOME:-/home/michael}"
APP_DIR="$HOME_DIR/avatar"
CADDY_PORT=8085
APP_PORT=8791
URL_FILE="$HOME_DIR/avatar-url.txt"
CADDYFILE="$APP_DIR/Caddyfile.avatar"

cd "$APP_DIR"

if [ ! -x ".venv/bin/avatar" ]; then
  echo "Creating virtualenv and installing Avatar..."
  PYTHON_BIN="${PYTHON_BIN:-$(command -v python3.12 || command -v python3.13 || command -v python3)}"
  "$PYTHON_BIN" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install . >/dev/null
fi

if [ ! -f "$CADDYFILE" ]; then
  echo "Writing Caddyfile.avatar (shared Basic Auth copied from Caddyfile.portmemo)..."
  AUTH_LINES="$(grep -A2 'basic_auth {' "$HOME_DIR/Caddyfile.portmemo" | head -3)"
  if [ -z "$AUTH_LINES" ]; then
    echo "Could not read the shared basic_auth block from $HOME_DIR/Caddyfile.portmemo" >&2
    exit 1
  fi
  {
    printf '{\n    admin off\n    auto_https off\n}\n\n'
    printf ':%s {\n    bind 127.0.0.1\n    %s\n' "$CADDY_PORT" "$(echo "$AUTH_LINES" | head -1)"
    echo "$AUTH_LINES" | tail -n +2 | sed 's/^/    /'
    printf '    reverse_proxy 127.0.0.1:%s {\n        header_up Host {upstream_hostport}\n        header_up Origin "http://127.0.0.1:%s"\n    }\n}\n' "$APP_PORT" "$APP_PORT"
  } > "$CADDYFILE"
fi

if ! ss -ltn 2>/dev/null | grep -q "127.0.0.1:$CADDY_PORT "; then
  echo "Starting Caddy on 127.0.0.1:$CADDY_PORT..."
  nohup "$HOME_DIR/.local/bin/caddy" run --config "$CADDYFILE" --adapter caddyfile >> "$HOME_DIR/avatar-caddy.log" 2>&1 &
  echo $! > "$HOME_DIR/avatar-caddy.pid"
  sleep 1
fi

NEED_TUNNEL=1
if [ -f "$HOME_DIR/avatar-tunnel.pid" ] && kill -0 "$(cat "$HOME_DIR/avatar-tunnel.pid")" 2>/dev/null \
   && [ -f "$URL_FILE" ] && grep -q 'trycloudflare.com' "$URL_FILE"; then
  NEED_TUNNEL=0
fi
if [ "$NEED_TUNNEL" = "1" ]; then
  echo "Starting Cloudflare quick tunnel..."
  nohup "$HOME_DIR/.local/bin/cloudflared" tunnel --url "http://127.0.0.1:$CADDY_PORT" --no-autoupdate > "$HOME_DIR/avatar-tunnel.log" 2>&1 &
  echo $! > "$HOME_DIR/avatar-tunnel.pid"
  URL=""
  for _ in $(seq 1 40); do
    URL="$(grep -Eo 'https://[a-zA-Z0-9-]+\.trycloudflare\.com' "$HOME_DIR/avatar-tunnel.log" | head -1 || true)"
    [ -n "$URL" ] && break
    sleep 1
  done
  if [ -z "$URL" ]; then
    echo "Cloudflare tunnel did not print a URL; see $HOME_DIR/avatar-tunnel.log" >&2
    exit 1
  fi
  echo "$URL" > "$URL_FILE"
fi

if [ -f "$HOME_DIR/avatar.pid" ] && kill -0 "$(cat "$HOME_DIR/avatar.pid")" 2>/dev/null; then
  kill "$(cat "$HOME_DIR/avatar.pid")" 2>/dev/null || true
  sleep 1
fi

echo "Starting Avatar on 127.0.0.1:$APP_PORT..."
nohup env AVATAR_HOME="$HOME_DIR/.avatar" "$APP_DIR/.venv/bin/avatar" serve \
  --port "$APP_PORT" --home "$HOME_DIR/.avatar" --log-level warning --no-access-log \
  > "$HOME_DIR/avatar-service.log" 2>&1 &
echo $! > "$HOME_DIR/avatar.pid"

for _ in $(seq 1 40); do
  if curl -fsS "http://127.0.0.1:$APP_PORT/api/health" >/dev/null 2>&1; then break; fi
  sleep 0.5
done
curl -fsS "http://127.0.0.1:$APP_PORT/api/health" >/dev/null

echo "Avatar is running: $(cat "$URL_FILE") (Basic Auth required at the edge)"
