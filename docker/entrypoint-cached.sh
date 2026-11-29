#!/bin/sh
# Cached, self-updating startup for the scientific-data-mcp MCP.
#
# No SCIENTIFIC_DATA_MCP_VERSION: follow the latest PyPI release. The
# entrypoint checks PyPI at startup and every SCIENTIFIC_DATA_MCP_UPDATE_INTERVAL
# seconds (default 300; 0 disables periodic checks), installs new versions
# from a per-version wheelhouse, and removes old wheelhouses.
#
# Set SCIENTIFIC_DATA_MCP_VERSION=0.20.1 to pin instead (no auto-update).
set -eu

BASE=${SCIENTIFIC_DATA_MCP_BASE:-/config/scientific-data-mcp}
PIN=${SCIENTIFIC_DATA_MCP_VERSION:-}
HOST=${SCIENTIFIC_DATA_MCP_HOST:-0.0.0.0}
PORT=${SCIENTIFIC_DATA_MCP_PORT:-3003}
INTERVAL=${SCIENTIFIC_DATA_MCP_UPDATE_INTERVAL:-60}
PYTHON=${PYTHON:-python3}

VENV="$BASE/venv"
WHEELS="$BASE/wheels"
mkdir -p "$BASE" "$WHEELS" "$BASE/pip-cache"

export PIP_CACHE_DIR=${PIP_CACHE_DIR:-"$BASE/pip-cache"}
export PIP_DISABLE_PIP_VERSION_CHECK=1

if [ ! -x "$VENV/bin/python" ]; then
  echo "creating venv at $VENV"
  "$PYTHON" -m venv "$VENV"
fi

current_version() {
  "$VENV/bin/python" - <<'PY' 2>/dev/null || true
from importlib.metadata import version
print(version("scientific-data-mcp"))
PY
}

latest_version() {
  "$VENV/bin/python" - <<'PY'
import json, sys, urllib.request
try:
    with urllib.request.urlopen(
        "https://pypi.org/pypi/scientific-data-mcp/json", timeout=10
    ) as response:
        print(json.load(response)["info"]["version"])
except Exception:
    sys.exit(1)
PY
}

download_version() {
  version=$1
  wheel_dir="$WHEELS/$version"
  mkdir -p "$wheel_dir"
  if [ -f "$wheel_dir/.complete" ]; then
    return 0
  fi
  echo "downloading scientific-data-mcp==$version wheels"
  if "$VENV/bin/pip" download --dest "$wheel_dir" "scientific-data-mcp==$version"; then
    touch "$wheel_dir/.complete"
    return 0
  fi
  return 1
}

install_version() {
  version=$1
  wheel_dir="$WHEELS/$version"
  if [ ! -f "$wheel_dir/.complete" ]; then
    return 1
  fi
  echo "installing scientific-data-mcp==$version (offline wheelhouse)"
  if ! "$VENV/bin/pip" install --no-index --find-links "$wheel_dir" "scientific-data-mcp==$version"; then
    return 1
  fi
  echo "$version" > "$VENV/.version"
  # Remove old wheelhouses only after a successful install.
  for old in "$WHEELS"/*; do
    [ -e "$old" ] || continue
    [ "$old" = "$wheel_dir" ] && continue
    rm -rf "$old"
  done
  rm -f "$VENV"/.installed-*
  return 0
}

ensure_initial_version() {
  current=$(current_version)
  if [ -n "$PIN" ]; then
    target=$PIN
  else
    if target=$(latest_version); then
      echo "latest PyPI version: $target"
    else
      target=$current
      echo "warning: PyPI lookup failed; using installed version ${target:-<none>}" >&2
    fi
  fi
  if [ -z "$target" ]; then
    echo "no installed version and no version could be resolved" >&2
    exit 1
  fi
  if [ "$current" = "$target" ] && [ -x "$VENV/bin/scientific-data-mcp" ]; then
    echo "scientific-data-mcp $target already installed"
    return 0
  fi
  if download_version "$target" && install_version "$target"; then
    return 0
  fi
  if [ -n "$current" ] && [ -x "$VENV/bin/scientific-data-mcp" ]; then
    echo "warning: could not install $target; starting installed $current" >&2
    return 0
  fi
  echo "could not install scientific-data-mcp $target" >&2
  exit 1
}

SERVER_PID=
stop_server() {
  if [ -n "$SERVER_PID" ] && kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" 2>/dev/null || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
  SERVER_PID=
}
trap 'stop_server; exit 0' TERM INT

ensure_initial_version

while :; do
  echo "starting scientific-data-mcp $(current_version) on $HOST:$PORT"
  "$VENV/bin/scientific-data-mcp" --http --host "$HOST" --port "$PORT" &
  SERVER_PID=$!

  while kill -0 "$SERVER_PID" 2>/dev/null; do
    if [ "$INTERVAL" -le 0 ] || [ -n "$PIN" ]; then
      wait "$SERVER_PID" 2>/dev/null || true
      break
    fi
    sleep "$INTERVAL" &
    SLEEP_PID=$!
    wait "$SLEEP_PID" || true

    current=$(current_version)
    if ! latest=$(latest_version); then
      continue
    fi
    if [ "$latest" = "$current" ]; then
      continue
    fi

    echo "new version $latest (installed $current); downloading"
    if ! download_version "$latest"; then
      echo "warning: download of $latest failed; keeping $current" >&2
      continue
    fi

    stop_server
    if install_version "$latest"; then
      echo "updated to $latest"
      break
    fi

    echo "warning: install of $latest failed; restoring $current" >&2
    if [ -n "$current" ] && download_version "$current" && install_version "$current"; then
      echo "restored $current"
    else
      echo "could not restore $current" >&2
      exit 1
    fi
    break
  done

  wait "$SERVER_PID" 2>/dev/null || true
  SERVER_PID=
  sleep 2
done
