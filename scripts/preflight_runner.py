#!/usr/bin/env python3
"""Run Ansible preflight while emitting only sanitized host result summaries."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path


RECAP = re.compile(
    r"^([A-Za-z0-9][A-Za-z0-9_.-]*)\s*:\s+ok=(\d+)\s+changed=(\d+)\s+unreachable=(\d+)\s+failed=(\d+)(?:\s|$)",
    re.MULTILINE,
)
SELECTION = re.compile(r"^(?:all|[A-Za-z0-9][A-Za-z0-9_.-]*(?:,[A-Za-z0-9][A-Za-z0-9_.-]*)*)$")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--playbook", type=Path, default=Path(__file__).resolve().parents[1] / "preflight.yml")
    parser.add_argument("--select")
    args = parser.parse_args(argv)
    if args.select is not None and not SELECTION.fullmatch(args.select):
        print("Preflight failed: invalid selection.", file=sys.stderr)
        return 2
    if args.select is not None:
        try:
            inventory_result = subprocess.run(["ansible-inventory", "-i", str(args.inventory), "--list"],
                                              check=True, capture_output=True, text=True, timeout=30)
            groups = json.loads(inventory_result.stdout)
            development = set(groups.get("sessions", {}).get("hosts", []))
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError, AttributeError, TypeError):
            print("Preflight failed: could not validate selected development hosts.", file=sys.stderr)
            return 1
        requested = development if args.select == "all" else set(args.select.split(","))
        if not requested or not requested <= development:
            print("Preflight failed: selection is empty, unknown, or not a development host.", file=sys.stderr)
            return 2
    command = ["ansible-playbook", "-i", str(args.inventory), str(args.playbook)]
    if args.select is not None:
        command.extend(["-e", f"factory_selected={args.select}"])
    environment = dict(os.environ)
    environment["ANSIBLE_NOCOLOR"] = "1"
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=600, env=environment)
    except (OSError, subprocess.SubprocessError):
        print("Preflight failed: Ansible could not complete the checks.", file=sys.stderr)
        return 1

    hosts = RECAP.findall(result.stdout)
    if not hosts:
        print("Preflight failed: Ansible returned no sanitized host summary.", file=sys.stderr)
        return 1
    failed = result.returncode != 0
    for name, _ok, _changed, unreachable, errors in hosts:
        host_failed = int(unreachable) > 0 or int(errors) > 0
        failed = failed or host_failed
        print(f"Preflight {name}: {'failed' if host_failed else 'passed'}")
    if failed:
        print("Preflight failed; raw SSH and fact output was suppressed.", file=sys.stderr)
        return 1
    print("Preflight passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
