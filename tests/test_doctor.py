import base64
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import doctor


class Doctor(unittest.TestCase):
    def test_probe_is_bounded_and_discards_errors(self):
        with patch("doctor.subprocess.run", side_effect=doctor.subprocess.TimeoutExpired("x", 3)) as run:
            self.assertEqual(doctor.probe(["slow"]), (False, ""))
            self.assertEqual(run.call_args.kwargs["timeout"], doctor.TIMEOUT)
        with patch("doctor.subprocess.run", return_value=type("Result", (), {
                "returncode": 9, "stdout": "password=synthetic"})()):
            self.assertEqual(doctor.probe(["fake"]), (False, "password=synthetic"))

    def test_version_sanitizes_untrusted_output(self):
        self.assertEqual(doctor.version("codex 1.2.3 token=secret"), "1.2.3")
        self.assertEqual(doctor.version("unexpected output without version"), "Installed")

    def test_optional_authentication_and_unavailable_provider_are_independent(self):
        checks = []
        with patch("doctor.shutil.which", return_value="/fake/opencode"), \
                patch("doctor.probe", return_value=(False, "token=synthetic")):
            doctor.add_auth_check(checks, "OpenCode", "opencode", ["auth", "list"])
        with patch("doctor.shutil.which", return_value=None):
            doctor.add_auth_check(checks, "Claude Code", "claude", ["auth", "status"])
        self.assertEqual([c.status for c in checks], ["OPTIONAL", "OPTIONAL"])
        self.assertNotIn("synthetic", doctor.render(checks)[0])

    def test_repository_api_uses_scoped_metadata_and_hides_output(self):
        checks = []
        root = Path("/synthetic/repository")
        with patch("doctor.remote_repo", return_value="example/project"), \
                patch("doctor.probe", return_value=(True, "private metadata")) as probe:
            doctor.repository_checks(checks, root)
        self.assertIn(["factory-app", "gh", "api", "repos/example/project"],
                      [call.args[0] for call in probe.call_args_list])
        self.assertNotIn("private metadata", doctor.render(checks)[0])

    def test_lock_validation_and_installed_skill_integrity(self):
        encoded = base64.b64encode(b"safe").decode()
        files = {"SKILL.md": [encoded, False]}
        entry = {"source": "team/demo", "sourceType": "github", "commit": "a" * 40,
                 "skillPath": "SKILL.md", "computedHash": hashlib.sha256(
                     b"SKILL.md\0" + str(4).encode() + b"\0safe").hexdigest()}
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = home / "checkout"
            root.mkdir()
            installed = home / ".agents/skills/demo"
            installed.mkdir(parents=True)
            (installed / "SKILL.md").write_bytes(b"safe")
            checks = []
            with patch("doctor.skills.collect", return_value=({"demo": entry}, {})), \
                    patch("doctor.skills.pinned_path", return_value=Path("demo")), \
                    patch("doctor.skills.validate") as validate, \
                    patch("doctor.tree", return_value=files):
                doctor.skills_checks(checks, root, home)
            self.assertEqual([c.status for c in checks], ["PASS", "PASS"])
            validate.assert_called_once_with(entry, files)

            checks = []
            (installed / "SKILL.md").unlink()
            with patch("doctor.skills.collect", return_value=({"demo": entry}, {})), \
                    patch("doctor.skills.pinned_path", return_value=Path("demo")):
                doctor.skills_checks(checks, root, home)
            self.assertEqual([c.status for c in checks], ["PASS", "FAIL"])

    def test_missing_lock_is_actionable(self):
        checks = []
        with patch("doctor.skills.collect", side_effect=ValueError("private path")):
            doctor.skills_checks(checks, Path("/synthetic"), Path("/synthetic-home"))
        output, failed = doctor.render(checks)
        self.assertTrue(failed)
        self.assertIn("Invalid or unavailable skills lock", output)
        self.assertNotIn("private path", output)

    def test_summary_exit_rule_ignores_warning_optional_and_skip(self):
        _, failed = doctor.render([
            doctor.Check("x", "warning", "WARN", "details"),
            doctor.Check("x", "optional", "OPTIONAL", "details"),
            doctor.Check("x", "skip", "SKIP", "details"),
        ])
        self.assertFalse(failed)
        output, failed = doctor.render([doctor.Check("x", "required", "FAIL", "details"),
                                        doctor.Check("x", "dependency", "SKIP", "details")])
        self.assertTrue(failed)
        self.assertIn("1 fail", output)
        self.assertIn("1 skip", output)

    def test_repo_remote_rejects_embedded_credentials_and_non_github_hosts(self):
        for remote in ("https://user:secret@github.com/a/b.git", "https://example.com/a/b.git"):
            with patch("doctor.probe", return_value=(True, remote)):
                self.assertIsNone(doctor.remote_repo(Path("/synthetic")))


if __name__ == "__main__":
    unittest.main()
