#!/usr/bin/env python3
"""Run explicitly selected P2-B private SSH access workflows."""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import shlex
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import factory

ROOT = Path(__file__).resolve().parents[1]
SSH_OPTIONS = (
    "-o HostKeyAlias={alias} -o StrictHostKeyChecking=yes "
    "-o ControlMaster=no -o ControlPath=none -o ControlPersist=no "
    "-o PreferredAuthentications=publickey -o PasswordAuthentication=no "
    "-o KbdInteractiveAuthentication=no -o BatchMode=yes "
    "-o ProxyCommand=none -o ProxyJump=none"
)


def selected(config: Path, name: str, require_private: bool = True):
    hosts = factory.load_config(config)
    matches = [host for host in hosts if host["name"] == name and host["role"] == "development"]
    if len(matches) != 1:
        raise factory.ConfigError("private access requires exactly one selected development host")
    host = matches[0]
    ssh = host["ssh"]
    if not ssh.get("bootstrap_address"):
        raise factory.ConfigError("private access requires ssh.bootstrap_address")
    if require_private and not ssh.get("private_address"):
        raise factory.ConfigError("configure and verify require ssh.private_address")
    if not ssh.get("user") or ssh["user"] == "root":
        raise factory.ConfigError("private access requires an explicit non-root ssh.user")
    if ssh.get("private_port", ssh.get("port", 22)) != 22:
        raise factory.ConfigError("private access requires the Tailscale SSH port to be TCP 22")
    try:
        private_ip = ipaddress.ip_address(ssh["private_address"]) if ssh.get("private_address") else None
        bootstrap_ip = ipaddress.ip_address(ssh["bootstrap_address"])
    except ValueError as exc:
        raise factory.ConfigError("private access addresses must be literal IP addresses") from exc
    if private_ip is not None and private_ip not in ipaddress.ip_network("100.64.0.0/10"):
        raise factory.ConfigError("ssh.private_address must be a Tailscale IPv4 address in 100.64.0.0/10")
    if bootstrap_ip in ipaddress.ip_network("100.64.0.0/10"):
        raise factory.ConfigError("ssh.bootstrap_address must use the non-Tailscale recovery route")
    if bootstrap_ip.version != 4:
        raise factory.ConfigError("ssh.bootstrap_address must be an IPv4 non-Tailscale address")
    if ssh.get("bootstrap_ipv6_address"):
        try:
            bootstrap_ipv6 = ipaddress.ip_address(ssh["bootstrap_ipv6_address"])
        except ValueError as exc:
            raise factory.ConfigError("ssh.bootstrap_ipv6_address must be a literal IPv6 address") from exc
        if bootstrap_ipv6.version != 6 or not bootstrap_ipv6.is_global:
            raise factory.ConfigError("ssh.bootstrap_ipv6_address must be a global IPv6 recovery address")
    return host


def verify_pin(alias: str, known_hosts: Path) -> bool:
    try:
        result = subprocess.run(["ssh-keygen", "-F", alias, "-f", str(known_hosts.expanduser())],
                                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and any(line and not line.startswith("#") for line in result.stdout.splitlines())


def render_inventory(host, address, port, known_hosts):
    vars_ = factory.host_vars(host)
    vars_["ansible_host"] = address
    vars_["ansible_port"] = port
    inventory_name = host["name"]
    alias = host["ssh"]["host"]
    connection_args = (
        SSH_OPTIONS.format(alias=alias)
        + " -o UserKnownHostsFile=" + shlex.quote(str(known_hosts.expanduser()))
    )
    vars_["ansible_ssh_args"] = connection_args
    vars_["ansible_ssh_common_args"] = connection_args
    vars_["ansible_ssh_multiplexing"] = False
    return {"all": {"children": {"sessions": {"hosts": {inventory_name: vars_}}}}}


def run(command):
    environment = dict(os.environ)
    environment["ANSIBLE_NOCOLOR"] = "1"
    environment["ANSIBLE_SSH_ARGS"] = "-o ControlMaster=no -o ControlPath=none -o ControlPersist=no"
    with tempfile.TemporaryDirectory(prefix="factory-ansible-") as directory:
        environment["ANSIBLE_LOCAL_TEMP"] = directory
        return subprocess.run(command, cwd=ROOT, env=environment, check=False).returncode


def run_preflight(inventory, alias):
    return run([
        "python3", "scripts/preflight_runner.py", "--inventory", str(inventory),
        "--playbook", "os-preflight.yml", "--select", alias,
    ])


def has_ssh_banner(address: str, port: int) -> bool:
    try:
        with socket.create_connection((address, port), timeout=5) as connection:
            connection.settimeout(5)
            return connection.recv(255).startswith(b"SSH-")
    except (OSError, TimeoutError):
        return False


def nonprivate_ssh_denied(host) -> bool:
    addresses = [host["ssh"]["bootstrap_address"]]
    if host["ssh"].get("bootstrap_ipv6_address"):
        addresses.append(host["ssh"]["bootstrap_ipv6_address"])
    port = host["ssh"].get("bootstrap_port", host["ssh"].get("port", 22))
    for address in addresses:
        # A silent or stalled connection is not proof of a firewall rejection.
        # Only classify refusal during connect, never a later read or close.
        try:
            connection = socket.create_connection((address, port), timeout=5)
        except ConnectionRefusedError:
            continue
        except OSError:
            print("Bootstrap denial inconclusive: connection probe failed.", file=sys.stderr)
            return False
        with connection:
            print("Bootstrap TCP connection accepted; denial is unconfirmed.", file=sys.stderr)
            return False
    return True


def nonprivate_ssh_reachable(host) -> bool:
    addresses = [host["ssh"]["bootstrap_address"]]
    if host["ssh"].get("bootstrap_ipv6_address"):
        addresses.append(host["ssh"]["bootstrap_ipv6_address"])
    port = host["ssh"].get("bootstrap_port", host["ssh"].get("port", 22))
    for address in addresses:
        if not has_ssh_banner(address, port):
            return False
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "configure", "verify"))
    parser.add_argument("host", help="one development host alias")
    parser.add_argument("--config", type=Path, default=ROOT / "factory.yml")
    parser.add_argument("--known-hosts", type=Path, default=Path.home() / ".ssh/known_hosts")
    args = parser.parse_args(argv)
    try:
        host = selected(args.config, args.host, require_private=args.action != "prepare")
    except factory.ConfigError as exc:
        print(f"private access: error: {exc}", file=sys.stderr)
        return 2
    if not verify_pin(host["ssh"]["host"], args.known_hosts):
        print("private access: a verified SSH host key for this alias is required in known_hosts", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="factory-private-") as directory:
        os.chmod(directory, 0o700)
        bootstrap = Path(directory) / "bootstrap.yml"
        private = Path(directory) / "private.yml"
        ssh = host["ssh"]
        factory.write_private(bootstrap, json.dumps(render_inventory(
            host, ssh["bootstrap_address"], ssh.get("bootstrap_port", ssh.get("port", 22)), args.known_hosts)))
        if args.action != "prepare":
            factory.write_private(private, json.dumps(render_inventory(
                host, ssh["private_address"], ssh.get("private_port", ssh.get("port", 22)), args.known_hosts)))
        selected_inventory = bootstrap if args.action == "prepare" else private
        result = run_preflight(selected_inventory, host["name"])
        if result:
            print("P2-A preflight failed; no private access settings were changed.", file=sys.stderr)
            return result
        if args.action == "prepare":
            return run(["ansible-playbook", "-i", str(bootstrap), "private-access-prepare.yml"])

        if args.action == "verify":
            result = run(["ansible-playbook", "-i", str(private), "private-access-verify.yml"])
            if result:
                return result
            if not nonprivate_ssh_denied(host):
                print("Bootstrap SSH denial was not verified.", file=sys.stderr)
                return 1
            print("Private SSH verified; non-Tailscale SSH denied.")
            return 0

        # A verified private route, hardened sshd policy, exact live firewall
        # rule, and denied bootstrap routes prove an already completed cutover.
        already_compliant = run(["ansible-playbook", "-i", str(private), "private-access-verify.yml"]) == 0
        if already_compliant:
            if not nonprivate_ssh_denied(host):
                print("Bootstrap SSH denial was not verified; refusing to disarm rollback.", file=sys.stderr)
                return 1
            result = run(["ansible-playbook", "-i", str(private), "private-access-disarm.yml"])
            if result:
                return result
            print("Private SSH is already verified; skipped bootstrap access and hardening.")
            return 0

        if not nonprivate_ssh_reachable(host):
            print("Every configured bootstrap route must present an SSH banner before private access changes.", file=sys.stderr)
            return 1

        result = run(["ansible-playbook", "-i", str(private), "private-access-configure.yml"])
        if result:
            print("Private access configure failed; the server-side rollback remains armed.", file=sys.stderr)
            return result
        result = run(["ansible-playbook", "-i", str(private), "private-access-verify.yml",
                      "-e", "factory_require_rollback_timer=true"])
        if result:
            print("Fresh private access verification failed; the server-side rollback remains armed.", file=sys.stderr)
            return result
        if not nonprivate_ssh_denied(host):
            print("Bootstrap SSH denial was not verified; the server-side rollback remains armed.", file=sys.stderr)
            return 1
        result = run(["ansible-playbook", "-i", str(private), "private-access-disarm.yml"])
        if result:
            print("Verification passed, but rollback disarm failed; inspect console recovery.", file=sys.stderr)
            return result
        print("Private SSH verified; non-Tailscale SSH denied; automatic rollback disarmed.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
