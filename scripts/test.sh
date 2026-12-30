#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

echo "Building web..."
(cd web && npm run build)

for service in agent-service mall-service; do
  echo "Testing ${service}..."
  if [[ ! -x "${service}/.venv/bin/python" ]]; then
    echo "Missing ${service}/.venv. Run 'make install' first." >&2
    exit 1
  fi
  (cd "$service" && ".venv/bin/python" -m pytest)
done

echo "All local checks passed."

