#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if (($# > 1)); then
  printf 'Usage: ./bootstrap.sh [SERVER[,SERVER]|all]\n' >&2
  exit 2
fi
selection_args=()
if (($# == 1)); then
  selection_args=(--select "$1")
fi

if [[ ! -f factory.yml ]]; then
  printf 'Missing factory.yml. Copy factory.example.yml to factory.yml and edit the SSH aliases before bootstrapping.\n' >&2
  exit 2
fi
source scripts/bootstrap_prereqs.sh
ensure_controller_prerequisites
python3 scripts/bootstrap_check.py
python3 scripts/factory.py "${selection_args[@]}"
python3 scripts/factory.py "${selection_args[@]}" --write
printf 'Controller prerequisites are present. Inventory is ready; no remote hosts were contacted.\n'
