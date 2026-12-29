"""Read-only, bounded diagnostics for a Software Factory checkout."""
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
from urllib.parse import urlparse

import skills
from skill_target import tree

TIMEOUT = 3
MAX_VERSION = 80
STATUSES = {"PASS", "FAIL", "WARN", "OPTIONAL", "SKIP"}


class Check:
    def __init__(self, category, name, status, detail, remedy=""):
        if status not in STATUSES:
            raise ValueError("Invalid status")
        self.category, self.name, self.status = category, name, status
        self.detail, self.remedy = detail, remedy


def probe(args, timeout=TIMEOUT, cwd=None):
    """Return success and a small stdout sample; never expose stderr or errors."""
    try:
        result = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, timeout=timeout, check=False,
                                env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        return result.returncode == 0, result.stdout[:4096]
    except (OSError, subprocess.TimeoutExpired):
        return False, ""


def version(text):
    # CLI output is untrusted. Keep only a short version-like token.
    match = re.search(r"(?<![\w])v?\d+\.\d+(?:\.\d+)?(?:[-+][A-Za-z0-9.]+)?", text)
    return match.group(0)[:MAX_VERSION] if match else "Installed"


def add_tool(checks, name, command, category="System", version_args=("--version",), required=True):
    path = shutil.which(command[0])
    if not path:
        checks.append(Check(category, name, "FAIL" if required else "OPTIONAL",
                            "Executable missing", f"Install {name} using the host's approved setup."))
        return False
    ok, output = probe([path, *command[1:], *version_args])
    if ok:
        checks.append(Check(category, name, "PASS", version(output)))
    else:
        checks.append(Check(category, name, "WARN", "Installed; version probe unavailable"))
    return True


def local_repo():
    ok, out = probe(["git", "rev-parse", "--show-toplevel"])
    return Path(out.strip()) if ok and out.strip() else None


def remote_repo(root):
    ok, out = probe(["git", "remote", "get-url", "origin"], cwd=root)
    if not ok:
        return None
    value = out.strip()
    match = re.fullmatch(r"(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:)([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?", value)
    if not match:
        return None
    return f"{match.group(1)}/{match.group(2)}"


def repository_checks(checks, root):
    category = "GitHub"
    checks.append(Check(category, "Repository", "PASS", "Git checkout detected")
                  if root else Check(category, "Repository", "FAIL", "Not inside a Git checkout",
                                     "Run doctor from a repository checkout."))
    if root is None:
        checks.append(Check(category, "Remote", "SKIP", "No repository to inspect"))
        checks.append(Check(category, "Repository access", "SKIP", "No repository to inspect"))
        return
    repo = remote_repo(root)
    checks.append(Check(category, "Remote", "PASS", "GitHub remote configured") if repo else
                  Check(category, "Remote", "FAIL", "No supported GitHub origin",
                        "Configure origin with the repository's GitHub URL."))
    if not repo:
        checks.append(Check(category, "Repository access", "SKIP", "No GitHub repository identified"))
        return
    # The body is discarded. Only the exit code is used, preserving scoped auth.
    ok, _ = probe(["factory-app", "gh", "api", f"repos/{repo}"], timeout=TIMEOUT, cwd=root)
    checks.append(Check(category, "Repository access", "PASS", "Read-only metadata request succeeded") if ok else
                  Check(category, "Repository access", "FAIL", "GitHub metadata request failed",
                        "Check repository access with the configured factory-app authentication."))


def repository_health(checks, root):
    if not root:
        checks.extend([Check("Repository", "Branch", "SKIP", "No repository"),
                       Check("Repository", "Working tree", "SKIP", "No repository"),
                       Check("Repository", "Upstream", "SKIP", "No repository")])
        return
    ok, branch = probe(["git", "branch", "--show-current"], cwd=root)
    branch = branch.strip()
    safe_branch = branch if re.fullmatch(r"[A-Za-z0-9._/-]{1,80}", branch) else "Branch detected"
    checks.append(Check("Repository", "Branch", "PASS", safe_branch) if ok else
                  Check("Repository", "Branch", "WARN", "Branch unavailable"))
    ok, changes = probe(["git", "status", "--porcelain"], cwd=root)
    if not ok:
        checks.append(Check("Repository", "Working tree", "WARN", "Status unavailable"))
    elif changes.strip():
        checks.append(Check("Repository", "Working tree", "WARN", "Uncommitted changes present"))
    else:
        checks.append(Check("Repository", "Working tree", "PASS", "Clean"))
    ok, upstream = probe(["git", "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"], cwd=root)
    checks.append(Check("Repository", "Upstream", "PASS", "Tracking configured") if ok else
                  Check("Repository", "Upstream", "OPTIONAL", "No upstream configured"))


def skills_checks(checks, root, home=None):
    category = "Skills"
    home = home or Path.home()
    if root is None:
        checks.append(Check(category, "Lockfile", "SKIP", "No repository"))
        checks.append(Check(category, "Managed skills", "SKIP", "No repository"))
        return
    try:
        entries, custom = skills.collect(resolve=False)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        checks.append(Check(category, "Lockfile", "FAIL", "Invalid or unavailable skills lock",
                            "Run the skill validation workflow and repair the lockfile."))
        checks.append(Check(category, "Managed skills", "FAIL", "Managed skill missing or changed",
                            "Review the managed skill installation; run the authorized skills sync if needed."))
        return
    checks.append(Check(category, "Lockfile", "PASS", "Valid pinned lock"))
    try:
        installed = home / ".agents" / "skills"
        for entry in entries.values():
            path = installed / skills.pinned_path(entry)
            if path.is_symlink() or not path.is_dir():
                raise ValueError
            skills.validate(entry, tree(path))
        for name, files in custom.items():
            path = installed / name
            if path.is_symlink() or not path.is_dir() or tree(path) != files:
                raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        checks.append(Check(category, "Managed skills", "FAIL", "Managed skill missing or changed",
                            "Review the managed skill installation; run the authorized skills sync if needed."))
    else:
        count = len(entries) + len(custom)
        checks.append(Check(category, "Managed skills", "PASS", f"{count}/{count} verified"))


def add_auth_check(checks, label, executable, args, optional=True):
    path = shutil.which(executable)
    if not path:
        checks.append(Check("AI providers", label, "OPTIONAL" if optional else "FAIL",
                            "CLI unavailable", f"Install {label} only if this provider is required."))
        return False
    ok, _ = probe([path, *args])
    checks.append(Check("AI providers", label, "PASS", "Authentication available") if ok else
                  Check("AI providers", label, "OPTIONAL" if optional else "FAIL",
                        "Authentication unavailable", f"Sign in to {label} if you plan to use it."))
    return True


def run_checks(root=None, home=None):
    checks = []
    for name, command, args in (
        ("Git", ["git"], ("--version",)), ("mise", ["mise"], ("--version",)),
        ("Just", ["just"], ("--version",)), ("Ansible", ["ansible"], ("--version",)),
        ("Docker", ["docker"], ("--version",)),
        ("Docker Compose", ["docker", "compose"], ("version", "--short")),
    ):
        if name == "Docker Compose":
            available = shutil.which("docker") is not None
            if not available:
                checks.append(Check("System", name, "SKIP", "Docker executable missing"))
                continue
            ok, out = probe([shutil.which("docker"), "compose", "version", "--short"])
            checks.append(Check("System", name, "PASS", version(out)) if ok else
                          Check("System", name, "FAIL", "Compose plugin unavailable",
                                "Install the Docker Compose plugin using the host's approved setup."))
        else:
            add_tool(checks, name, command, version_args=args)
    ok, _ = probe(["docker", "info"])
    checks.append(Check("System", "Docker service", "PASS", "Available") if ok else
                  Check("System", "Docker service", "WARN", "Installed; daemon unavailable",
                        "Start Docker using the host's normal service controls."))

    t3 = add_tool(checks, "T3", ["t3"], "Development sessions", version_args=("--version",))
    server = os.getenv("T3_SERVER_URL", "http://127.0.0.1:3773")
    parsed = urlparse(server)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
        checks.append(Check("Development sessions", "T3 server", "SKIP", "No safe local endpoint configured"))
    else:
        try:
            with socket.create_connection((parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)),
                                          timeout=TIMEOUT):
                reachable = True
        except OSError:
            reachable = False
        checks.append(Check("Development sessions", "T3 server", "PASS", "Reachable") if reachable else
                      Check("Development sessions", "T3 server", "WARN", "Unavailable",
                            "Start or connect to the local T3 server."))
    checks.append(Check("Development sessions", "Agent sessions", "PASS", "T3 CLI available") if t3 else
                  Check("Development sessions", "Agent sessions", "FAIL", "T3 CLI unavailable",
                        "Install T3 using the host's approved setup."))

    add_auth_check(checks, "Codex", "codex", ["login", "status"])
    add_auth_check(checks, "OpenCode", "opencode", ["auth", "list"])
    add_auth_check(checks, "Claude Code", "claude", ["auth", "status"])

    root = root if root is not None else local_repo()
    repository_checks(checks, root)
    skills_checks(checks, root, home)
    repository_health(checks, root)
    return checks


def render(checks):
    categories = []
    for check in checks:
        if check.category not in categories:
            categories.append(check.category)
    lines = ["Software Factory — Environment Diagnostics", ""]
    for category in categories:
        lines.append(category)
        for check in (item for item in checks if item.category == category):
            lines.append(f"[{check.status}] {check.name:<20} {check.detail}")
            if check.remedy and check.status in ("FAIL", "WARN", "OPTIONAL"):
                lines.append(f"        Remedy: {check.remedy}")
        lines.append("")
    counts = {status: sum(check.status == status for check in checks) for status in STATUSES}
    lines.extend(["Summary", " | ".join(f"{counts[s]} {s.lower()}" for s in
                                          ("PASS", "FAIL", "WARN", "OPTIONAL", "SKIP"))])
    failed = counts["FAIL"] > 0
    lines.append("Environment needs attention." if failed else "Environment checks complete.")
    return "\n".join(lines) + "\n", failed


def main():
    checks = run_checks()
    output, failed = render(checks)
    sys.stdout.write(output)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
