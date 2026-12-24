"""Standalone target code sent by Ansible. Only the ledger grants ownership."""
import base64
import hashlib
import json
from pathlib import Path
import re
import tempfile


def name_ok(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", name):
        raise ValueError(f"Invalid skill name {name!r}")
    return name


def tree(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"Unsafe skill directory {root}")
    files = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError(f"Unsupported file {path}")
        if path.is_file():
            files[path.relative_to(root).as_posix()] = [
                base64.b64encode(path.read_bytes()).decode(), bool(path.stat().st_mode & 0o111)]
    return files


def digest(files):
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def directory(path):
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f"Unsafe path {path}")


def reconcile(home, desired, apply=False):
    parent = home / ".agents"
    root = parent / "skills"
    state = parent / ".software-factory-v2"
    for path in (parent, root, state):
        directory(path)
    ledger = state / "managed.json"
    if ledger.is_symlink():
        raise ValueError("Unsafe ledger")
    owned = json.loads(ledger.read_text()) if ledger.exists() else {}
    plan = {}
    for name in sorted(set(owned) | set(desired)):
        dest = root / name_ok(name)
        directory(dest)
        current = digest(tree(dest)) if dest.exists() else None
        if name in owned and current and current != owned[name]:
            raise ValueError(f"Locally modified skill: {name}")
        if name not in desired:
            plan[name] = "retire"
        elif current == digest(desired[name]):
            # Identical personal copies remain personal, even on future removal.
            continue
        elif current and name not in owned:
            raise ValueError(f"Personal skill collision: {name}")
        else:
            plan[name] = "replace" if current else "install"

    if not apply or not plan:
        return plan

    root.mkdir(parents=True, exist_ok=True)
    state.mkdir(mode=0o700, exist_ok=True)
    for name, action in plan.items():
        dest = root / name
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            staged = Path(tmp) / name
            if action != "retire":
                for key, (content, executable) in desired[name].items():
                    path = staged / key
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(base64.b64decode(content))
                    path.chmod(0o755 if executable else 0o644)
                if tree(staged) != desired[name]:
                    raise ValueError(f"Staging failed: {name}")
            if dest.exists() or dest.is_symlink():
                if digest(tree(dest)) != owned.get(name):
                    raise ValueError(f"Concurrent change: {name}")
                backup = Path(tempfile.mkdtemp(dir=state, prefix="previous-")) / name
                dest.rename(backup)
            if action == "retire":
                owned.pop(name)
            else:
                staged.rename(dest)
                owned[name] = digest(desired[name])
            with tempfile.NamedTemporaryFile(mode="w", dir=state, delete=False) as out:
                json.dump(owned, out, sort_keys=True)
            Path(out.name).replace(ledger)
    if reconcile(home, desired):
        raise ValueError("Verification failed")
    return plan
