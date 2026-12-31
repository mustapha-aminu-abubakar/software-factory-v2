#!/usr/bin/env python3
"""Run Ansible preflight while emitting only sanitized host result summaries."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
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
        # Verbose Ansible output can precede JSON on stdout. Keep inventory
        # (including private connection details) in a controller-only directory.
        try:
            with tempfile.TemporaryDirectory(prefix="factory-selection-") as directory:
                output = Path(directory) / "inventory.json"
                subprocess.run(
                    ["ansible-inventory", "-i", str(args.inventory), "--list", "--output", str(output)],
                    check=True, capture_output=True, timeout=30,
                    env={**os.environ, "ANSIBLE_LOCAL_TEMP": directory},
                )
                groups = json.loads(output.read_bytes())
        except subprocess.TimeoutExpired:
            print("Preflight failed: inventory resolution timed out.", file=sys.stderr)
            return 1
        except subprocess.CalledProcessError as exc:
            print(f"Preflight failed: ansible-inventory exited with status {exc.returncode}.", file=sys.stderr)
            return 1
        except OSError:
            print("Preflight failed: cannot run ansible-inventory or access local inventory files.", file=sys.stderr)
            return 1
        except (ValueError, RecursionError):
            print("Preflight failed: invalid inventory JSON.", file=sys.stderr)
            return 1
        sessions = groups.get("sessions", {}) if isinstance(groups, dict) else None
        names = sessions.get("hosts", []) if isinstance(sessions, dict) else None
        if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
            print("Preflight failed: invalid development inventory structure.", file=sys.stderr)
            return 1
        development = set(names)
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
