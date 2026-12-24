import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import skills
from skill_target import reconcile, tree


class Skills(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "account"
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        self.root = self.home / ".agents/skills"
        self.source = Path("agents/skills/example")
        self.source.mkdir(parents=True)
        (self.source / "SKILL.md").write_text("first")
        self.desired = {"example": tree(self.source)}
        skills.LOCK.write_text('{"version":2,"skills":{}}')

    def test_lifecycle(self):
        self.assertEqual(reconcile(self.home, self.desired), {"example": "install"})
        self.assertFalse(self.root.exists())
        reconcile(self.home, self.desired, True)
        path = self.root / "example/SKILL.md"
        stamp = path.stat().st_mtime_ns
        self.assertEqual(reconcile(self.home, self.desired, True), {})
        self.assertEqual(path.stat().st_mtime_ns, stamp)
        (self.source / "SKILL.md").write_text("second")
        reconcile(self.home, skills.collect()[1], True)
        self.assertEqual(path.read_text(), "second")
        reconcile(self.home, {}, True)
        self.assertFalse(path.parent.exists())

    def test_personal(self):
        shutil.copytree(self.source, self.root / "example")
        reconcile(self.home, self.desired, True)
        reconcile(self.home, {}, True)
        path = self.root / "example/SKILL.md"
        self.assertTrue(path.exists())
        path.write_text("mine")
        with self.assertRaisesRegex(ValueError, "collision"):
            reconcile(self.home, {"aaa": tree(self.source), **self.desired}, True)
        self.assertFalse((self.root / "aaa").exists())
        self.assertEqual(path.read_text(), "mine")

    def test_drift_and_links(self):
        reconcile(self.home, self.desired, True)
        path = self.root / "example"
        (path / "notes").write_text("mine")
        for desired in ({}, self.desired):
            with self.assertRaisesRegex(ValueError, "modified"):
                reconcile(self.home, desired, True)
        (path / "link").symlink_to(self.home)
        with self.assertRaises(ValueError):
            reconcile(self.home, {}, True)

    def test_dependencies(self):
        self.assertEqual(skills.collect()[1], self.desired)
        for value in ("../outside", "--all", "", "."):
            with self.assertRaises(ValueError):
                skills.name_ok(value)
        with self.assertRaises(ValueError):
            skills.edit("remove", {}, self.desired, "example")
        with self.assertRaises(ValueError):
            skills.edit("add", {}, self.desired, "example", "foo/bar")
        entry = dict(source="foo/bar", sourceType="github", commit="a"*40, computedHash="bad")
        with self.assertRaisesRegex(ValueError, "differs"):
            skills.validate(entry, tree(self.source))
        entry["commit"] = "main"
        with self.assertRaisesRegex(ValueError, "pinned"):
            skills.validate(entry, tree(self.source))

    def test_failed_update_preserves_snapshot(self):
        entries = {"first": {"source": "team/a"}, "second": {"source": "team/b"}}
        path = skills.VENDOR / "first"
        shutil.copytree(self.source, path)
        before = skills.LOCK.read_bytes()
        with patch("skills.fetch", side_effect=[({}, self.source), ValueError("bad source")]):
            with self.assertRaisesRegex(ValueError, "bad source"):
                skills.edit("update", entries, {})
        self.assertEqual(tree(path), tree(self.source))
        self.assertEqual(skills.LOCK.read_bytes(), before)

    def test_limits(self):
        Path("hosts.ini").touch()
        for target, limit in (("laptop", "localhost"), ("factory", "sessions"),
                              ("both", "localhost:sessions")):
            with patch("skills.subprocess.run") as run:
                skills.sync(target, self.desired)
                cmd = run.call_args.args[0]
                self.assertEqual(cmd[cmd.index("--limit")+1], limit)
                self.assertEqual("hosts.ini" in cmd, target != "laptop")

    @unittest.skipUnless(shutil.which("ansible-playbook"), "requires Ansible")
    def test_two_target_preview(self):
        shutil.copy(ROOT / "skills.yml", ".")
        remote = Path.cwd() / "remote"
        personal = remote / ".agents/skills/example"
        personal.mkdir(parents=True)
        (personal / "SKILL.md").write_text("mine")
        Path("hosts.ini").write_text(
            "[sessions]\ncloud ansible_connection=local\n[apps]\nexcluded.invalid\n")
        # Replace sudo in the test playbook so this can never elevate privileges.
        play = Path("skills.yml")
        play.write_text(play.read_text().replace(
            "'sudo', '-n', '-H', '-u', 't3'", f"'env', 'HOME={remote}'"))
        with patch.dict(os.environ, HOME=str(self.home),
                        ANSIBLE_REMOTE_TEMP=str(Path.cwd() / "tmp")):
            def run(*target):
                return subprocess.run(
                    [sys.executable, str(ROOT / "scripts/skills.py"), "sync", *target],
                    capture_output=True, text=True)
            conflict = run("both")
            self.assertIn("Personal skill collision", conflict.stdout)
            self.assertNotEqual(conflict.returncode, 0)
            self.assertFalse(self.root.exists())
            personal.rename(remote / "saved")
            result = run("factory")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse(self.root.exists())
            self.assertEqual(tree(personal), tree(self.source))
            result = run("both")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(tree(self.root / "example"), tree(self.source))
            result = run("laptop")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("changed=0", result.stdout)
