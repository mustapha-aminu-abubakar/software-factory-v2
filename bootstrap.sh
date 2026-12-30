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

missing=()
for command in python3 ansible-playbook; do
  if ! command -v "$command" >/dev/null 2>&1; then
    missing+=("$command")
  fi
done
python3 -c 'import yaml' 2>/dev/null || missing+=("python3 PyYAML")
if ((${#missing[@]})); then
  printf 'Missing controller prerequisites: %s\n' "${missing[*]}" >&2
  printf 'Install them through your approved OS/package-manager workflow, then rerun. No packages were installed.\n' >&2
  exit 1
fi
python3 scripts/bootstrap_check.py
python3 scripts/factory.py "${selection_args[@]}"
python3 scripts/factory.py "${selection_args[@]}" --write
printf 'Controller prerequisites are present. Inventory is ready; no remote hosts were contacted.\n'
