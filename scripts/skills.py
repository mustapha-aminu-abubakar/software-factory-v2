"""Manage the project-local skills.sh snapshot and distribute it with Ansible."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from skill_target import name_ok, tree

VENDOR = Path(".agents/skills")
CUSTOM = Path("agents/skills")
LOCK = Path("skills-lock.json")


def source_ok(source):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9._-]*", source):
        raise ValueError("Use an explicit GitHub owner/repository")
    return source


def validate(entry, files):
    source_ok(entry["source"])
    if entry["sourceType"] != "github" or not re.fullmatch("[a-f0-9]{40}", entry["commit"]):
        raise ValueError("Expected a pinned GitHub commit")
    # skills.sh v2 folder hash: sorted paths and length-prefixed content.
    checksum = hashlib.sha256()
    for path, (encoded, _) in sorted(files.items()):
        data = base64.b64decode(encoded)
        if b"\0" not in data:
            data = data.replace(b"\r\n", b"\n")
        checksum.update(path.encode() + b"\0" + str(len(data)).encode() + b"\0" + data)
    if checksum.hexdigest() != entry["computedHash"]:
        raise ValueError(f"Snapshot differs from lock for {entry['source']}")


def collect():
    if LOCK.is_symlink():
        raise ValueError("Refusing a linked skills lock")
    lock = json.loads(LOCK.read_text())
    if lock["version"] != 2:
        raise ValueError("Unsupported skills lock format")
    entries = lock["skills"]
    skills = {}
    for root in (CUSTOM, VENDOR):
        if root.parent.is_symlink() or root.is_symlink():
            raise ValueError(f"Unsafe source {root}")
        folders = list(root.iterdir()) if root.exists() else []
        if root == VENDOR and {p.name for p in folders} != set(entries):
            raise ValueError("Project skills and lock names differ")
        for folder in folders:
            name = name_ok(folder.name)
            files = tree(folder)
            if name in skills or "SKILL.md" not in files:
                raise ValueError(f"Duplicate or incomplete skill: {name}")
            if root == VENDOR:
                validate(entries[name], files)
            skills[name] = files
    return entries, skills


def fetch(stage, source, name):
    stage.mkdir()
    subprocess.run(["npx", "--yes", "--prefer-offline", "skills@1.12.2", "add", source_ok(source),
                    "--skill", name_ok(name), "--agent", "codex", "--copy", "-y"],
                   cwd=stage, env=dict(os.environ, DISABLE_TELEMETRY="1"), check=True)
    lock = json.loads((stage / LOCK).read_text())
    if lock["version"] != 2 or set(lock["skills"]) != {name}:
        raise ValueError(f"Expected only {name}")
    entry = lock["skills"][name]
    folder = stage / VENDOR / name
    files = tree(folder)
    if entry["source"].lower() != source.lower() or "SKILL.md" not in files:
        raise ValueError("Unexpected source or skill")
    validate(entry, files)
    return entry, folder


def edit(action, entries, skills, name=None, source=None):
    requests = {}
    if action == "add":
        if name_ok(name) in skills:
            raise ValueError("Skill already exists")
        requests[name] = source_ok(source)
    elif action == "remove":
        if name_ok(name) not in entries:
            raise ValueError("Only locked dependencies can be removed")
        del entries[name]
    else:
        requests = {key: value["source"] for key, value in entries.items()}
    with tempfile.TemporaryDirectory(dir=".") as tmp:
        staged = {}
        for key, repo in requests.items():
            entries[key], staged[key] = fetch(Path(tmp) / key, repo, key)
        # Complete and validate every download before replacing project files.
        if staged:
            VENDOR.mkdir(parents=True, exist_ok=True)
        for key in ([name] if action == "remove" else staged):
            dest = VENDOR / key
            if dest.exists():
                shutil.rmtree(dest)
            if key in staged:
                staged[key].rename(dest)
        new = Path(tmp) / LOCK
        new.write_text(json.dumps({"version": 2, "skills": entries}, indent=2, sort_keys=True) + "\n")
        new.replace(LOCK)
    collect()


def sync(target, skills):
    inventory = "hosts.ini"
    if target != "laptop" and not Path(inventory).is_file():
        raise ValueError("Configure hosts.ini with one sessions host")
    limit = {"laptop": "localhost", "factory": "sessions", "both": "localhost:sessions"}[target]
    script = Path(__file__).with_name("skill_target.py").read_text()
    with tempfile.TemporaryDirectory() as tmp:
        program = Path(tmp).resolve() / "run.py"
        program.write_text(script + "\nimport sys\ndesired = " + repr(skills) + """
home = Path.home()
plan = json.dumps(reconcile(home, desired), sort_keys=True)
if sys.argv[1] == "apply":
    if sys.argv[2] != plan:
        raise ValueError("Plan changed since preview")
    reconcile(home, desired, apply=True)
print(plan)
""")
        extra = {"skill_program": str(program), "expected_hosts": 2 if target == "both" else 1}
        local = Path(tmp) / "local.ini"
        local.write_text("localhost ansible_connection=local ansible_python_interpreter=/usr/bin/python3\n[sessions]\n")
        inputs = [] if target == "laptop" else ["-i", inventory]
        subprocess.run(["ansible-playbook", *inputs, "-i", str(local), "skills.yml", "--limit",
                        limit, "-e", json.dumps(extra)], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="action", required=True)
    add = commands.add_parser("add")
    add.add_argument("source")
    add.add_argument("name")
    commands.add_parser("remove").add_argument("name")
    commands.add_parser("update")
    commands.add_parser("sync").add_argument("target", choices=["both", "factory", "laptop"])
    args = vars(parser.parse_args())
    entries, skills = collect()
    if args["action"] == "sync":
        sync(args["target"], skills)
    else:
        edit(entries=entries, skills=skills, **args)
