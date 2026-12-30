"""Display the installed development tool versions without changing the host."""
import shutil
import sys

from doctor import probe, version


TOOLS = (
    ("Git", ("git",), ("--version",)),
    ("mise", ("mise",), ("--version",)),
    ("Just", ("just",), ("--version",)),
    ("Docker", ("docker",), ("--version",)),
    ("Docker Compose", ("docker", "compose"), ("version", "--short")),
    ("Node.js", ("node",), ("--version",)),
    ("Codex", ("codex",), ("--version",)),
    ("Claude Code", ("claude",), ("--version",)),
    ("OpenCode", ("opencode",), ("--version",)),
)


def installed_version(command, args):
    executable = shutil.which(command[0])
    if not executable:
        return "Not installed"
    ok, output = probe([executable, *command[1:], *args])
    return version(output) if ok else "Unavailable"


def render():
    lines = ["Software Factory — Tool Versions", ""]
    for name, command, args in TOOLS:
        lines.append(f"{name:<16} {installed_version(command, args)}")
    return "\n".join(lines) + "\n"


def main():
    sys.stdout.write(render())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
