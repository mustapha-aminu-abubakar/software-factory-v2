#!/usr/bin/python3
"""Count installed packages with newer versions from Ubuntu security pocket."""
from __future__ import annotations

import argparse
import sys

import apt
import apt_pkg


def package_has_pending_security_update(package, codename):
    installed = package.installed
    if installed is None:
        return False

    security_archive = f"{codename}-security"
    for version in package.versions:
        if apt_pkg.version_compare(version.version, installed.version) <= 0:
            continue
        if any(origin.origin == "Ubuntu" and origin.archive == security_archive for origin in version.origins):
            return True
    return False


def count_pending_security_updates(cache, codename):
    return sum(package_has_pending_security_update(package, codename) for package in cache)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codename", required=True)
    args = parser.parse_args(argv)
    try:
        cache = apt.Cache(memonly=True)
        print(count_pending_security_updates(cache, args.codename))
    except Exception:
        print("Security update query failed.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
