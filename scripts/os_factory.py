#!/usr/bin/env python3
"""Run the guarded P2-A OS configure and read-only verify workflows."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import factory


ROOT = Path(__file__).resolve().parents[1]


def run(command):
    return subprocess.run(command, cwd=ROOT, check=False).returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("configure", "verify"))
    parser.add_argument("selection", nargs="?", default="", help="development host alias list or all")
    args = parser.parse_args(argv)

    try:
        configured_hosts = factory.load_config(ROOT / "factory.yml")
        selected_hosts = factory.select_hosts(configured_hosts, args.selection or None)
        if not any(host["role"] == "development" for host in selected_hosts):
            print("OS configure and verify require at least one selected development server.", file=sys.stderr)
            return 2
    except factory.ConfigError as exc:
        print(f"factory: error: {exc}", file=sys.stderr)
        return 2

    factory_args = ["--write", "--inventory", "inventory.factory.yml"]
    if args.selection:
        factory_args.extend(("--select", args.selection))
    result = factory.main(factory_args)
    if result:
        return result

    # Inventory generation only writes the local, mode-0600 inventory. This
    # read-only gate must pass for every selected host before configure starts.
    gate = ["python3", "scripts/preflight_runner.py", "--inventory", "inventory.factory.yml",
            "--playbook", "os-preflight.yml"]
    if args.selection:
        gate.extend(("--select", args.selection))
    result = run(gate)
    if result:
        print("OS preflight failed; no host configuration was started.", file=sys.stderr)
        return result

    playbook = "os-configure.yml" if args.action == "configure" else "os-verify.yml"
    return run(["ansible-playbook", "-i", "inventory.factory.yml", playbook])


if __name__ == "__main__":
    raise SystemExit(main())
