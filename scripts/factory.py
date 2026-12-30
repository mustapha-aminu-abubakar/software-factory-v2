#!/usr/bin/env python3
"""Validate factory.yml and render a private, deterministic Ansible inventory."""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from pathlib import Path

import yaml


TOP_KEYS = {"version", "defaults", "development", "applications"}
HOST_KEYS = {"name", "ssh", "repositories", "providers", "tools", "environment"}
SSH_KEYS = {"host", "user", "port", "private_key", "bootstrap_address", "private_address"}
DEFAULT_KEYS = {"ssh", "repositories", "providers", "tools"}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$")
SSH_HOST = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,252}$")
SSH_USER = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,31}$")


class StrictLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        self.flatten_mapping(node)
        mapping = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            try:
                duplicate = key in mapping
            except TypeError as exc:
                raise yaml.constructor.ConstructorError("while constructing a mapping", node.start_mark,
                                                        "found an unhashable key", key_node.start_mark) from exc
            if duplicate:
                raise yaml.constructor.ConstructorError("while constructing a mapping", node.start_mark,
                                                        f"duplicate key {key!r}", key_node.start_mark)
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
                             StrictLoader.construct_mapping)


class ConfigError(Exception):
    pass


def require_map(value, where):
    if not isinstance(value, dict) or any(not isinstance(k, str) for k in value):
        raise ConfigError(f"{where} must be a mapping")
    return value


def unknown(mapping, allowed, where):
    extra = sorted(set(mapping) - allowed)
    if extra:
        raise ConfigError(f"{where}: unknown field(s): {', '.join(extra)}")


def nonempty_string(value, where):
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where} must be a non-empty string")
    return value.strip()


def merge_map(base, override, where):
    merged = dict(base or {})
    merged.update(override or {})
    return merged


def normalize_ssh(value, defaults, where):
    inherited = defaults.get("ssh", {})
    if isinstance(inherited, str):
        inherited = {"host": inherited}
    if isinstance(value, str):
        value = {"host": value}
    current = require_map(value, f"{where}.ssh")
    unknown(current, SSH_KEYS, f"{where}.ssh")
    settings = merge_map(inherited, current, f"{where}.ssh")
    if not settings.get("host"):
        raise ConfigError(f"{where}.ssh.host (or ssh alias) is required")
    settings["host"] = nonempty_string(settings["host"], f"{where}.ssh.host")
    if not SSH_HOST.fullmatch(settings["host"]):
        raise ConfigError(f"{where}.ssh.host must be an SSH alias, hostname or IP address")
    if "user" in settings:
        settings["user"] = nonempty_string(settings["user"], f"{where}.ssh.user")
        if not SSH_USER.fullmatch(settings["user"]):
            raise ConfigError(f"{where}.ssh.user must be a simple SSH account name")
    if "port" in settings and (type(settings["port"]) is not int or not 1 <= settings["port"] <= 65535):
        raise ConfigError(f"{where}.ssh.port must be an integer from 1 to 65535")
    for key in ("private_key", "bootstrap_address", "private_address"):
        if key in settings:
            settings[key] = nonempty_string(settings[key], f"{where}.ssh.{key}")
    return settings


def normalize_list(value, where):
    if value is None:
        return []
    if not isinstance(value, list):
        raise ConfigError(f"{where} must be a list")
    result = []
    for i, item in enumerate(value):
        result.append(nonempty_string(item, f"{where}[{i}]"))
    if len(result) != len(set(result)):
        raise ConfigError(f"{where} contains duplicate values")
    return result


def load_config(path):
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=StrictLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ConfigError(f"cannot read YAML configuration: {exc}") from exc
    data = require_map(data, "configuration")
    unknown(data, TOP_KEYS, "configuration")
    if data.get("version") != 1:
        raise ConfigError("version must be 1")
    defaults = require_map(data.get("defaults", {}), "defaults")
    unknown(defaults, DEFAULT_KEYS, "defaults")
    if "ssh" in defaults:
        ssh = defaults["ssh"]
        if isinstance(ssh, str):
            defaults["ssh"] = {"host": nonempty_string(ssh, "defaults.ssh")}
        else:
            ssh = require_map(ssh, "defaults.ssh")
            unknown(ssh, SSH_KEYS, "defaults.ssh")
            defaults["ssh"] = ssh
    hosts = []
    for role, section in (("development", "development"), ("applications", "applications")):
        group = require_map(data.get(section, {}) or {}, section)
        unknown(group, {"servers"}, section)
        servers = group.get("servers", [])
        if not isinstance(servers, list):
            raise ConfigError(f"{section}.servers must be a list")
        for i, raw in enumerate(servers):
            where = f"{section}.servers[{i}]"
            host = require_map(raw, where)
            unknown(host, HOST_KEYS, where)
            name = nonempty_string(host.get("name"), f"{where}.name")
            if not NAME.fullmatch(name):
                raise ConfigError(f"{where}.name must be a safe inventory alias (letters, digits, dot, underscore, hyphen)")
            if "environment" in host:
                env = nonempty_string(host["environment"], f"{where}.environment")
                if not NAME.fullmatch(env):
                    raise ConfigError(f"{where}.environment must be a safe T3 environment name")
            merged = {key: host.get(key, defaults.get(key)) for key in ("repositories", "providers")}
            repositories = normalize_list(merged["repositories"], f"{where}.repositories")
            providers = normalize_list(merged["providers"], f"{where}.providers")
            tools = require_map(defaults.get("tools", {}) or {}, "defaults.tools")
            tools = {**tools, **require_map(host.get("tools", {}) or {}, f"{where}.tools")}
            unknown(tools, {"node", "python", "just", "mise", "codex", "claude", "opencode"}, f"{where}.tools")
            tools = {nonempty_string(k, f"{where}.tools key"): nonempty_string(v, f"{where}.tools.{k}") for k, v in tools.items()}
            hosts.append({"name": name, "role": role, "ssh": normalize_ssh(host.get("ssh"), defaults, where),
                          "repositories": repositories, "providers": providers, "tools": tools,
                          "environment": host.get("environment")})
    names = [h["name"] for h in hosts]
    if len(names) != len(set(names)):
        raise ConfigError("server names must be unique across development and applications")
    envs = [h["environment"] for h in hosts if h["environment"]]
    if len(envs) != len(set(envs)):
        raise ConfigError("T3 environment names must be unique")
    if not hosts:
        raise ConfigError("configure at least one development or application server")
    return hosts


def select_hosts(hosts, selection):
    sessions = [h["name"] for h in hosts if h["role"] == "development"]
    if selection is None:
        if len(sessions) > 1:
            raise ConfigError("multiple development servers found; pass --select NAME[,NAME] or --select all")
        return hosts
    if not selection.strip():
        raise ConfigError("selection is empty")
    if selection == "all":
        return hosts
    requested = selection.split(",")
    if any(not item.strip() for item in requested):
        raise ConfigError("selection contains an empty name")
    requested = [item.strip() for item in requested]
    if len(requested) != len(set(requested)):
        raise ConfigError("selection contains duplicate names")
    known = {h["name"]: h for h in hosts}
    unknown_names = [name for name in requested if name not in known]
    if unknown_names:
        raise ConfigError(f"unknown server selection: {', '.join(unknown_names)}")
    if any(known[name]["role"] != "development" for name in requested):
        raise ConfigError("only development servers may be selected with --select")
    return [h for h in hosts if h["name"] in requested]


def inventory(hosts):
    lines = ["[sessions]"]
    lines += [host_line(h) for h in hosts if h["role"] == "development"]
    lines += ["", "[apps]"]
    lines += [host_line(h) for h in hosts if h["role"] == "applications"]
    return "\n".join(lines) + "\n"


def host_line(host):
    ssh = host["ssh"]
    vars_ = {"ansible_host": ssh.get("private_address") or ssh.get("bootstrap_address") or ssh.get("host")}
    for key, target in (("user", "ansible_user"), ("port", "ansible_port"), ("private_key", "ansible_ssh_private_key_file")):
        if key in ssh:
            vars_[target] = ssh[key]
    vars_["factory_ssh_alias"] = ssh["host"]
    vars_["factory_role"] = host["role"]
    vars_["factory_repositories"] = host["repositories"]
    vars_["factory_providers"] = host["providers"]
    vars_["factory_tools"] = host["tools"]
    return host["name"] + " " + " ".join(
        f"{key}={shlex.quote(json.dumps(value, separators=(',', ':'), ensure_ascii=False))}"
        for key, value in vars_.items()
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("factory.yml"))
    parser.add_argument("--select", help="explicit development targets: NAME[,NAME] or all")
    parser.add_argument("--inventory", type=Path, default=Path("inventory.generated.ini"))
    parser.add_argument("--write", action="store_true", help="write private inventory (default: validate and preview only)")
    args = parser.parse_args(argv)
    try:
        hosts = select_hosts(load_config(args.config), args.select)
        print("Resolved targets:")
        for host in hosts:
            print(f"- {host['name']} ({host['role']}) via SSH alias {host['ssh']['host']}")
        if args.write:
            args.inventory.parent.mkdir(parents=True, exist_ok=True)
            flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(args.inventory, flags, 0o600)
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(inventory(hosts))
            print(f"Wrote private inventory: {args.inventory}")
    except ConfigError as exc:
        print(f"factory: error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
