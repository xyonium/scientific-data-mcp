#!/bin/sh
# Cached, self-updating startup for the scientific-data-mcp MCP.
#
# No SCIENTIFIC_DATA_MCP_VERSION: resolve the latest PyPI release once at
# startup, install it if needed, and remove old wheelhouses.
# Set SCIENTIFIC_DATA_MCP_VERSION=0.20.1 to pin instead.
#
# There is intentionally no periodic update loop: a restart is the deploy.
set -eu

BASE=${SCIENTIFIC_DATA_MCP_BASE:-/config/scientific-data-mcp}
PIN=${SCIENTIFIC_DATA_MCP_VERSION:-}
HOST=${SCIENTIFIC_DATA_MCP_HOST:-0.0.0.0}
PORT=${SCIENTIFIC_DATA_MCP_PORT:-3003}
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
else
  if download_version "$target" && install_version "$target"; then
    :
  elif [ -n "$current" ] && [ -x "$VENV/bin/scientific-data-mcp" ]; then
    echo "warning: could not install $target; starting installed $current" >&2
    target=$current
  else
    echo "could not install scientific-data-mcp $target" >&2
    exit 1
  fi
fi

echo "starting scientific-data-mcp $target on $HOST:$PORT"
exec "$VENV/bin/scientific-data-mcp" --http --host "$HOST" --port "$PORT"
