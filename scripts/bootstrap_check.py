#!/usr/bin/env python3
"""Check pinned controller versions and the committed example/tool digests."""
from __future__ import annotations

import hashlib
import platform
import re
import subprocess
import sys
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def fail(message):
    print(f"bootstrap: error: {message}", file=sys.stderr)
    return 1


def main():
    try:
        pins = yaml.safe_load((ROOT / "versions.yml").read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeError):
        return fail("could not read versions.yml")
    if not isinstance(pins, dict) or pins.get("schema") != 1:
        return fail("unsupported versions.yml schema")
    tested = pins.get("tested")
    integrity = pins.get("integrity", {}).get("sha256") if isinstance(pins.get("integrity"), dict) else None
    if not isinstance(tested, dict) or not isinstance(integrity, dict):
        return fail("versions.yml must define tested versions and SHA-256 entries")
    if set(tested) != {"python", "ansible-core", "pyyaml"}:
        return fail("versions.yml must pin Python, ansible-core and PyYAML")
    if set(integrity) != {"factory.example.yml", "scripts/factory.py"}:
        return fail("versions.yml integrity entries do not match the P1 inputs")

    try:
        result = subprocess.run(["ansible-playbook", "--version"], check=True, capture_output=True,
                                text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return fail("ansible-playbook is unavailable or could not report its version")
    match = re.search(r"ansible-playbook \[core ([^]]+)\]", result.stdout)
    if not match:
        return fail("could not parse ansible-core version")
    actual = {"python": platform.python_version(), "ansible-core": match.group(1), "pyyaml": yaml.__version__}
    for name, expected in tested.items():
        if actual.get(name) != str(expected):
            return fail(f"{name} version mismatch: expected pinned {expected}, found {actual.get(name, 'unavailable')}")

    for relative, expected in sorted(integrity.items()):
        if not isinstance(relative, str) or not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            return fail("invalid SHA-256 integrity entry")
        candidate = ROOT / relative
        path = candidate.resolve()
        if candidate.is_symlink() or ROOT not in path.parents or not path.is_file():
            return fail("integrity entry is not a regular repository file")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != expected:
            return fail(f"SHA-256 integrity check failed for {relative}")
    print("Pinned controller versions and SHA-256 integrity checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
