import contextlib
import importlib.util
import io
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

try:
    import apt
except ModuleNotFoundError as exc:
    if exc.name != "apt":
        raise
    raise unittest.SkipTest("python-apt module is not installed") from exc

try:
    import apt_pkg
except ModuleNotFoundError as exc:
    if exc.name != "apt_pkg":
        raise
    raise unittest.SkipTest("apt_pkg module is not installed") from exc


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("security_updates", ROOT / "scripts/security_updates.py")
security_updates = importlib.util.module_from_spec(spec)
spec.loader.exec_module(security_updates)


def version(value, archive="noble-security", origin="Ubuntu"):
    return SimpleNamespace(
        version=value,
        origins=[SimpleNamespace(origin=origin, archive=archive)],
    )


def package(installed, versions):
    return SimpleNamespace(installed=version(installed) if installed else None, versions=versions)


class SecurityUpdateQueryTests(unittest.TestCase):
    def test_includes_newer_security_version_even_when_it_is_not_candidate(self):
        installed = version("1.0-1", archive="noble")
        non_security_candidate = version("1.2-1", archive="noble-updates")
        non_candidate_security = version("1.1-1")
        pkg = SimpleNamespace(installed=installed, candidate=non_security_candidate,
                              versions=[installed, non_security_candidate, non_candidate_security])
        self.assertTrue(security_updates.package_has_pending_security_update(pkg, "noble"))

    def test_uses_debian_version_ordering(self):
        self.assertTrue(security_updates.package_has_pending_security_update(
            package("1.0~rc1-1", [version("1.0~rc1-1", archive="noble"), version("1.0-1")]), "noble"))
        self.assertFalse(security_updates.package_has_pending_security_update(
            package("1:2.0-3", [version("1:2.0-3"), version("1:2.0-2")]), "noble"))

    def test_ignores_non_security_versions_and_uninstalled_packages(self):
        pkgs = [
            package("1.0-1", [version("1.0-1"), version("9.0-1", archive="noble-updates")]),
            package(None, [version("9.0-1")]),
        ]
        self.assertEqual(security_updates.count_pending_security_updates(pkgs, "noble"), 0)

    def test_counts_packages_once_without_printing_package_names(self):
        pkgs = [package("1.0-1", [version("1.0-1"), version("1.1-1"), version("1.2-1")])]
        self.assertEqual(security_updates.count_pending_security_updates(pkgs, "noble"), 1)

    def test_cli_opens_memory_only_cache_and_prints_only_count(self):
        cache = [package("1.0-1", [version("1.0-1"), version("1.1-1")])]
        output = io.StringIO()
        with patch.object(apt, "Cache", return_value=cache) as open_cache, contextlib.redirect_stdout(output):
            self.assertEqual(security_updates.main(["--codename", "noble"]), 0)
        open_cache.assert_called_once_with(memonly=True)
        self.assertEqual(output.getvalue(), "1\n")

    def test_version_comparison_uses_apt_pkg(self):
        self.assertGreater(apt_pkg.version_compare("1.0-2", "1.0-1"), 0)


if __name__ == "__main__":
    unittest.main()
