import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import doctor


class Doctor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "repo"
        self.root.mkdir()
        self.home = self.base / "home"
        self.home.mkdir()
        (self.root / "skills-lock.json").write_text('{"version":2,"skills":{}}')
        self.old_cwd = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, self.old_cwd)

    def add_custom_skill(self, name="sample", content=b"safe skill\n"):
        source = self.root / "agents/skills" / name
        source.mkdir(parents=True, exist_ok=True)
        (source / "SKILL.md").write_bytes(content)
        installed = self.home / ".agents/skills" / name
        installed.mkdir(parents=True, exist_ok=True)
        (installed / "SKILL.md").write_bytes(content)
        return installed / "SKILL.md"

    def test_probe_is_noninteractive_bounded_and_suppresses_stderr(self):
        with patch("doctor.subprocess.run", side_effect=doctor.subprocess.TimeoutExpired("x", 3)) as run:
            self.assertEqual(doctor.probe(["slow"]), (False, ""))
            self.assertEqual(run.call_args.kwargs["timeout"], doctor.TIMEOUT)
            env = run.call_args.kwargs["env"]
            self.assertEqual(env["GIT_OPTIONAL_LOCKS"], "0")
            self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
            self.assertEqual(env["GH_PROMPT_DISABLED"], "1")
            self.assertEqual(run.call_args.kwargs["stdin"], doctor.subprocess.DEVNULL)
            self.assertEqual(run.call_args.kwargs["stderr"], doctor.subprocess.DEVNULL)

    def test_probe_replaces_invalid_output_bytes(self):
        ok, output = doctor.probe([sys.executable, "-c",
                                   "import sys; sys.stdout.buffer.write(b'\\xff')"])
        self.assertTrue(ok)
        self.assertEqual(output, "\ufffd")

    def test_versions_and_branch_values_are_sanitized(self):
        self.assertEqual(doctor.version("tool 1.2.3 token=secret"), "1.2.3")
        self.assertEqual(doctor.version("unexpected output without version"), "Installed")
        checks = []
        with patch("doctor.probe", side_effect=[(True, "bad branch\n"), (False, ""), (False, "")]):
            doctor.repository_health(checks, self.root)
        self.assertEqual(checks[0].detail, "Branch detected")
        self.assertNotIn("bad branch", doctor.render(checks)[0])
        checks = []
        with patch("doctor.probe", side_effect=[(True, "HEAD\n"), (True, "a1b2c3d\n"),
                                                  (True, ""), (False, "")]):
            doctor.repository_health(checks, self.root)
        self.assertEqual(checks[0].detail, "Detached at a1b2c3d")

    def test_opencode_empty_or_no_credentials_is_not_authenticated(self):
        checks = []
        with patch("doctor.shutil.which", return_value="/fake/opencode"), \
                patch("doctor.probe", return_value=(True, "")):
            doctor.add_auth_check(checks, "OpenCode", "opencode", ["auth", "list"])
        self.assertEqual(checks[0].status, "OPTIONAL")
        self.assertEqual(checks[0].detail, "Available without authentication")
        for listing in ("No credentials found", "[]", "0 credentials"):
            with patch("doctor.shutil.which", return_value="/fake/opencode"), \
                    patch("doctor.probe", return_value=(True, listing)):
                doctor.add_auth_check(checks, "OpenCode", "opencode", ["auth", "list"])
            self.assertEqual(checks[-1].status, "OPTIONAL")
        with patch("doctor.shutil.which", return_value=None):
            doctor.add_auth_check(checks, "Claude Code", "claude", ["auth", "status"])
        self.assertEqual(checks[-1].status, "OPTIONAL")

    def test_github_uses_personal_gh_only_when_factory_app_absent(self):
        checks = []
        with patch("doctor.shutil.which", side_effect=lambda name: None if name == "factory-app" else "/gh"), \
                patch("doctor.probe", side_effect=[(True, "https://github.com/org/repo.git"),
                                                    (True, "private metadata")]) as run:
            doctor.repository_checks(checks, self.root)
        self.assertEqual(run.call_args_list[-1].args[0], ["gh", "api", "repos/org/repo"])
        self.assertEqual(checks[-1].status, "PASS")
        self.assertNotIn("private metadata", doctor.render(checks)[0])

    def test_missing_github_client_skips_network(self):
        checks = []
        with patch("doctor.remote_repo", return_value="org/repo"), \
                patch("doctor.shutil.which", return_value=None), patch("doctor.probe") as probe:
            doctor.repository_checks(checks, self.root)
        probe.assert_not_called()
        self.assertEqual(checks[-1].status, "FAIL")
        self.assertIn("Install", checks[-1].remedy)

    def test_failed_factory_app_never_falls_back_to_personal_gh(self):
        checks = []
        with patch("doctor.shutil.which", return_value="/factory-app"), \
                patch("doctor.probe", side_effect=[(True, "git@github.com:org/repo.git"),
                                                    (False, "private failure")]) as run:
            doctor.repository_checks(checks, self.root)
        self.assertEqual(run.call_args_list[-1].args[0],
                         ["factory-app", "gh", "api", "repos/org/repo"])
        self.assertEqual(len(run.call_args_list), 2)
        self.assertEqual(checks[-1].status, "FAIL")
        self.assertNotIn("private failure", doctor.render(checks)[0])

    def test_real_custom_skill_detects_modified_and_missing_installations(self):
        path = self.add_custom_skill()
        checks = []
        doctor.skills_checks(checks, self.root, self.home)
        self.assertEqual([item.status for item in checks], ["PASS", "PASS"])
        path.write_text("modified\n")
        checks = []
        doctor.skills_checks(checks, self.root, self.home)
        self.assertEqual([item.status for item in checks], ["PASS", "FAIL"])
        path.unlink()
        checks = []
        doctor.skills_checks(checks, self.root, self.home)
        self.assertEqual([item.status for item in checks], ["PASS", "FAIL"])

    def test_locked_skill_uses_installed_name_not_source_folder(self):
        content = b"locked skill\n"
        checksum = hashlib.sha256()
        checksum.update(b"SKILL.md\0" + str(len(content)).encode() + b"\0" + content)
        entry = {"source": "team/repo", "sourceType": "github", "commit": "a" * 40,
                 "skillPath": "tools/upstream/SKILL.md", "computedHash": checksum.hexdigest(),
                 "installMode": "copy"}
        lock = {"version": 2, "skills": {"sample": entry}}
        (self.root / "skills-lock.json").write_text(json.dumps(lock))
        installed = self.home / ".agents/skills/sample"
        installed.mkdir(parents=True)
        (installed / "SKILL.md").write_bytes(content)
        checks = []
        doctor.skills_checks(checks, self.root, self.home)
        self.assertEqual([item.status for item in checks], ["PASS", "PASS"])

    def test_invalid_lock_types_are_reported_without_crashing(self):
        for invalid in ("[]", '{"version":2,"skills":[]}', '{"version":2,"skills":{"x":[]}}'):
            (self.root / "skills-lock.json").write_text(invalid)
            checks = []
            doctor.skills_checks(checks, self.root, self.home)
            self.assertEqual(checks[0].status, "FAIL", invalid)

    def test_invalid_server_url_and_missing_docker_do_not_crash(self):
        def which(name):
            return None if name in ("docker", "factory-app", "gh", "codex", "opencode", "claude") else f"/fake/{name}"

        with patch.dict(os.environ, T3_SERVER_URL="http://[invalid"), \
                patch("doctor.shutil.which", side_effect=which), \
                patch("doctor.probe", return_value=(False, "")), \
                patch("doctor.local_repo", return_value=self.root):
            checks = doctor.run_checks(home=self.home)
        service = next(c for c in checks if c.name == "Docker service")
        server = next(c for c in checks if c.name == "T3 server")
        self.assertEqual(service.status, "SKIP")
        self.assertEqual(server.status, "SKIP")
        self.assertEqual(next(c for c in checks if c.name == "Agent sessions").status, "FAIL")
        self.assertTrue(doctor.render(checks)[1])

    def test_unrelated_server_and_timeout(self):
        with patch("doctor.http.client.HTTPConnection") as client:
            response = client.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b"<title>Other</title>"
            self.assertFalse(doctor.t3_available("http", "localhost", 3773))
            response.read.return_value = b" " * 23000 + b"<title>T3 Code (Beta)</title>"
            self.assertTrue(doctor.t3_available("http", "localhost", 3773))
            self.assertGreater(response.read.call_args.args[0], 23000)
            response.read.side_effect = TimeoutError()
            self.assertFalse(doctor.t3_available("http", "localhost", 3773))

    def test_full_command_healthy_and_failing_summaries(self):
        def which(name):
            return None if name == "factory-app" else f"/fake/{name}"

        def synthetic_probe(args, **kwargs):
            cmd = list(args)
            if cmd[:3] == ["gh", "api", "repos/org/repo"]:
                return self.api_ok, "sensitive response"
            if "remote" in cmd and "get-url" in cmd:
                return True, "https://github.com/org/repo.git"
            if "--abbrev-ref" in cmd and "HEAD" in cmd:
                return True, "main\n"
            if "--symbolic-full-name" in cmd:
                return False, ""
            if "status" in cmd and "--porcelain" in cmd:
                return True, ""
            if cmd[1:3] == ["auth", "list"]:
                return True, ""
            if cmd[1:3] == ["auth", "status"] and cmd[0].endswith("claude"):
                return False, ""
            if cmd[1:3] == ["login", "status"]:
                return True, "logged in"
            return True, "tool 1.2.3\n"

        for self.api_ok, expected_exit in ((True, 0), (False, 1)):
            output = io.StringIO()
            with patch("doctor.shutil.which", side_effect=which), \
                    patch("doctor.probe", side_effect=synthetic_probe), \
                    patch("doctor.local_repo", return_value=self.root), \
                    patch("doctor.t3_available", return_value=True), \
                    contextlib.redirect_stdout(output):
                result = doctor.main()
            rendered = output.getvalue()
            self.assertEqual(result, expected_exit, rendered)
            self.assertIn("Summary", rendered)
            self.assertIn("OPTIONAL", rendered)
            self.assertNotIn("sensitive response", rendered)
            if self.api_ok:
                self.assertIn("Environment checks complete.", rendered)
                self.assertIn("0 skip", rendered)
            else:
                self.assertIn("Environment needs attention.", rendered)
                self.assertIn("1 fail", rendered)


if __name__ == "__main__":
    unittest.main()
