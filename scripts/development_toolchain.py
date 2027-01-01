#!/usr/bin/env python3
"""Configure and verify the isolated P2-C development account on one private host."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import private_access

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("configure", "verify"))
    parser.add_argument("host", help="one development host alias enrolled in Tailscale")
    parser.add_argument("--config", type=Path, default=ROOT / "factory.yml")
    parser.add_argument("--known-hosts", type=Path, default=Path.home() / ".ssh/known_hosts")
    args = parser.parse_args(argv)
    try:
        host = private_access.selected(args.config, args.host)
    except private_access.factory.ConfigError as exc:
        print(f"P2-C: error: {exc}", file=sys.stderr)
        return 2
    if not private_access.verify_pin(host["ssh"]["host"], args.known_hosts):
        print("P2-C: a verified SSH host key for this alias is required in known_hosts", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="factory-dev-toolchain-") as directory:
        inventory = Path(directory) / "private.yml"
        private_access.factory.write_private(inventory, json.dumps(private_access.render_inventory(
            host, host["ssh"]["private_address"], host["ssh"].get("private_port", 22), args.known_hosts)))
        result = private_access.run_preflight(inventory, host["name"])
        if result:
            print("P2-A preflight failed; P2-C did not change the host.", file=sys.stderr)
            return result

        # P2-C assumes the separate P2-B access hardening has completed and
        # checks its state without invoking any of its configure/disarm paths.
        result = private_access.run(["ansible-playbook", "-i", str(inventory), "private-access-verify.yml"])
        if result:
            print("P2-B private SSH verification failed; P2-C did not change the host.", file=sys.stderr)
            return result
        if not private_access.nonprivate_ssh_denied(host):
            print("P2-B bootstrap SSH denial was not verified; P2-C did not change the host.", file=sys.stderr)
            return 1

        playbook = ("development-toolchain-configure.yml" if args.action == "configure"
                    else "development-toolchain-verify.yml")
        return private_access.run(["ansible-playbook", "-i", str(inventory), playbook])


if __name__ == "__main__":
    raise SystemExit(main())
