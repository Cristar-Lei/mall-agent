#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [[ ! -f config/config.yaml ]]; then
  if [[ ! -f config/config.example.yaml ]]; then
    echo "Missing config/config.example.yaml" >&2
    exit 1
  fi
  cp config/config.example.yaml config/config.yaml
  echo "Created config/config.yaml from config/config.example.yaml"
fi
