#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

command -v docker >/dev/null 2>&1 || {
  echo "Docker is required. Install Docker Desktop first." >&2
  exit 1
}
command -v make >/dev/null 2>&1 || {
  echo "GNU Make is required. On macOS install Xcode Command Line Tools or GNU Make." >&2
  exit 1
}
command -v node >/dev/null 2>&1 || {
  echo "Node.js 22 or newer is required for local web development." >&2
  exit 1
}
command -v python3 >/dev/null 2>&1 || {
  echo "Python 3.11 or newer is required for local service development." >&2
  exit 1
}

echo "Installing web dependencies..."
(
  cd web
  if [[ -f package-lock.json ]]; then
    npm ci
  else
    npm install
  fi
)

for service in agent-service mall-service; do
  echo "Creating ${service}/.venv..."
  python3 -m venv "${service}/.venv"
  "${service}/.venv/bin/python" -m pip install --upgrade pip
  "${service}/.venv/bin/python" -m pip install -r "${service}/requirements-dev.txt"
done

echo "Local dependencies installed."
echo "Use 'make start', 'make check' and 'make stop' for the Docker deployment."

