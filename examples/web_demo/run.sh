#!/bin/bash
#
# Start/stop the web demo in dev or prod mode.
#
# Usage:
#   ./run.sh dev          Start backend + Vite dev server (hot reload)
#   ./run.sh prod         Build frontend, then serve everything from Python
#   ./run.sh stop         Stop any running demo processes
#   ./run.sh build        Build the frontend only
#   ./run.sh status       Show running demo processes
#
# Environment:
#   BACKEND_PORT          Backend port          (default: 3001)
#   FRONTEND_PORT         Vite dev server port  (default: 3000)

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FRONTEND_DIR="$SCRIPT_DIR/frontend"
PIDFILE_BACKEND="$SCRIPT_DIR/.backend.pid"
PIDFILE_FRONTEND="$SCRIPT_DIR/.frontend.pid"
BACKEND_PORT="${BACKEND_PORT:-3001}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"

# ─── Helpers ──────────────────────────────────────────────────────────────────

red()   { printf '\033[0;31m%s\033[0m\n' "$*"; }
green() { printf '\033[0;32m%s\033[0m\n' "$*"; }
dim()   { printf '\033[0;90m%s\033[0m\n' "$*"; }

ensure_frontend_deps() {
  if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
    echo "Installing frontend dependencies..."
    (cd "$FRONTEND_DIR" && npm install)
  fi
}

write_pid() {
  # $1 = pidfile, $2 = pid
  echo "$2" > "$1"
}

read_pid() {
  # $1 = pidfile — prints pid if file exists and process is alive
  if [ -f "$1" ]; then
    local pid
    pid=$(cat "$1")
    if kill -0 "$pid" 2>/dev/null; then
      echo "$pid"
      return 0
    fi
    rm -f "$1"
  fi
  return 1
}

kill_pid() {
  # $1 = pidfile, $2 = label
  if pid=$(read_pid "$1"); then
    echo "Stopping $2 (pid $pid)..."
    kill "$pid" 2>/dev/null || true
    # Wait up to 5 seconds for graceful exit
    for _ in $(seq 1 50); do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.1
    done
    # Force kill if still alive
    if kill -0 "$pid" 2>/dev/null; then
      kill -9 "$pid" 2>/dev/null || true
    fi
    rm -f "$1"
    green "  $2 stopped."
  fi
}

# ─── Commands ─────────────────────────────────────────────────────────────────

cmd_stop() {
  local found=0
  if [ -f "$PIDFILE_BACKEND" ] || [ -f "$PIDFILE_FRONTEND" ]; then
    found=1
  fi

  kill_pid "$PIDFILE_FRONTEND" "frontend"
  kill_pid "$PIDFILE_BACKEND"  "backend"

  if [ "$found" -eq 0 ]; then
    dim "No running demo processes found."
  fi
}

cmd_status() {
  local running=0

  if pid=$(read_pid "$PIDFILE_BACKEND"); then
    green "Backend  running  (pid $pid) on port $BACKEND_PORT"
    running=1
  else
    dim   "Backend  not running"
  fi

  if pid=$(read_pid "$PIDFILE_FRONTEND"); then
    green "Frontend running  (pid $pid) on port $FRONTEND_PORT"
    running=1
  else
    dim   "Frontend not running"
  fi

  return 0
}

cmd_build() {
  ensure_frontend_deps
  echo "Building frontend..."
  (cd "$FRONTEND_DIR" && npm run build)
  green "Frontend built to frontend/dist/"
}

cmd_dev() {
  # Stop anything already running
  cmd_stop

  ensure_frontend_deps

  # Start backend
  echo "Starting backend on port $BACKEND_PORT..."
  python3 "$SCRIPT_DIR/server.py" --port "$BACKEND_PORT" &
  write_pid "$PIDFILE_BACKEND" $!

  # Start Vite dev server
  echo "Starting Vite dev server on port $FRONTEND_PORT..."
  (cd "$FRONTEND_DIR" && VITE_PORT="$FRONTEND_PORT" npx vite --port "$FRONTEND_PORT") &
  write_pid "$PIDFILE_FRONTEND" $!

  echo ""
  green "Dev mode running:"
  echo "  Frontend:  http://127.0.0.1:$FRONTEND_PORT"
  dim  "  Backend:   http://127.0.0.1:$BACKEND_PORT  (proxied via Vite)"
  echo ""
  dim  "Press Ctrl+C to stop, or run: ./run.sh stop"

  # Wait for either process to exit, then clean up both
  trap 'cmd_stop; exit 0' INT TERM
  wait
}

cmd_prod() {
  # Stop anything already running
  cmd_stop

  # Build frontend if dist/ is missing or stale
  if [ ! -d "$FRONTEND_DIR/dist" ]; then
    cmd_build
  else
    dim "frontend/dist/ exists — skipping build (run './run.sh build' to rebuild)"
  fi

  # Start backend (serves static files from frontend/dist/)
  echo "Starting production server on port $BACKEND_PORT..."
  python3 "$SCRIPT_DIR/server.py" --port "$BACKEND_PORT" &
  write_pid "$PIDFILE_BACKEND" $!

  echo ""
  green "Production mode running:"
  echo "  http://127.0.0.1:$BACKEND_PORT"
  echo ""
  dim  "Press Ctrl+C to stop, or run: ./run.sh stop"

  trap 'cmd_stop; exit 0' INT TERM
  wait
}

# ─── Main ─────────────────────────────────────────────────────────────────────

case "${1:-}" in
  dev)    cmd_dev    ;;
  prod)   cmd_prod   ;;
  stop)   cmd_stop   ;;
  build)  cmd_build  ;;
  status) cmd_status ;;
  *)
    echo "Usage: $0 {dev|prod|stop|build|status}"
    echo ""
    echo "Commands:"
    echo "  dev      Start backend + Vite dev server (hot reload on :$FRONTEND_PORT)"
    echo "  prod     Build frontend and serve from Python server (:$BACKEND_PORT)"
    echo "  stop     Stop all running demo processes"
    echo "  build    Build the frontend to frontend/dist/"
    echo "  status   Show running demo processes"
    exit 1
    ;;
esac
