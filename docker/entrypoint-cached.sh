#!/bin/sh
# Cached startup for the scientific-data-mcp Python MCP.
#
# First start: create a venv, download wheels once, install.
# Later starts: reuse the venv and skip pip entirely.
#
# Environment:
#   SCIENTIFIC_DATA_MCP_BASE     default /config/scientific-data-mcp
#   SCIENTIFIC_DATA_MCP_VERSION  default 0.20.0
#   SCIENTIFIC_DATA_MCP_HOST     default 0.0.0.0
#   SCIENTIFIC_DATA_MCP_PORT     default 3003
set -eu

BASE=${SCIENTIFIC_DATA_MCP_BASE:-/config/scientific-data-mcp}
VERSION=${SCIENTIFIC_DATA_MCP_VERSION:-0.20.0}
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

# Wheelhouse is platform-specific; keep it in the same persistent volume.
if [ ! -f "$WHEELS/.complete-$VERSION" ]; then
  echo "downloading scientific-data-mcp==$VERSION wheels"
  "$VENV/bin/pip" download --dest "$WHEELS" "scientific-data-mcp==$VERSION"
  touch "$WHEELS/.complete-$VERSION"
fi

if [ ! -f "$VENV/.installed-$VERSION" ]; then
  echo "installing scientific-data-mcp==$VERSION (offline wheelhouse)"
  "$VENV/bin/pip" install --no-index --find-links "$WHEELS" "scientific-data-mcp==$VERSION"
  touch "$VENV/.installed-$VERSION"
fi

echo "starting scientific-data-mcp $VERSION on $HOST:$PORT"
exec "$VENV/bin/scientific-data-mcp" --http --host "$HOST" --port "$PORT"
