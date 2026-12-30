#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

missing=()
for command in python3 ansible-playbook; do
  if ! command -v "$command" >/dev/null 2>&1; then
    missing+=("$command")
  fi
done
python3 - <<'PY' || missing+=("python3 PyYAML >= 6.0")
import yaml
assert tuple(int(part) for part in yaml.__version__.split(".")[:2]) >= (6, 0)
PY
if ((${#missing[@]})); then
  printf 'Missing controller prerequisites: %s\n' "${missing[*]}" >&2
  printf 'Install them through your approved OS/package-manager workflow, then rerun. No packages were installed.\n' >&2
  exit 1
fi
python3 scripts/factory.py
python3 scripts/factory.py --write
printf 'Controller prerequisites are present. Inventory is ready; no remote hosts were contacted.\n'
