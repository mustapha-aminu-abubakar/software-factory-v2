import hashlib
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
        self.cache = Path(tmp.name) / "cache"
        env = patch.dict(os.environ, XDG_CACHE_HOME=str(self.cache))
        env.start()
        self.addCleanup(env.stop)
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
        entry = dict(self.dependency(), computedHash="0"*64)
        with self.assertRaisesRegex(ValueError, "differs"):
            skills.validate(entry, tree(self.source))
        entry["commit"] = "main"
        with self.assertRaisesRegex(ValueError, "pinned"):
            skills.validate(entry, tree(self.source))

    def dependency(self):
        return dict(source="team/repo", sourceType="github", commit="a"*40,
                    skillPath="tools/demo/SKILL.md",
                    computedHash=hashlib.sha256(b"SKILL.md\x005\x00first").hexdigest())

    def test_cache_cold_warm_and_modified(self):
        entry = self.dependency()

        def checkout(pin, tmp):
            self.assertEqual(pin, entry)
            return shutil.copytree(self.source, tmp / "download")
        with patch("skills.download", side_effect=checkout) as download:
            self.assertEqual(skills.cached(entry), tree(self.source))
            self.assertEqual(skills.cached(entry), tree(self.source))
            next(self.cache.rglob("SKILL.md")).write_text("tampered")
            with self.assertRaisesRegex(ValueError, "differs"):
                skills.cached(entry)
            download.assert_called_once()

    def test_download_uses_pinned_commit(self):
        repo = Path.cwd() / "upstream"
        repo.mkdir()

        def git(*args):
            return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

        git("init", "-q")
        git("config", "user.name", "Test")
        git("config", "user.email", "test@example.invalid")
        skill = repo / "tools/demo"
        shutil.copytree(self.source, skill)
        git("add", ".")
        git("commit", "-qm", "locked")
        entry = dict(self.dependency(), commit=git("rev-parse", "HEAD"))
        (skill / "SKILL.md").write_text("new upstream content")
        git("commit", "-qam", "newer")
        with patch.dict(os.environ, GIT_ALLOW_PROTOCOL="file", GIT_CONFIG_COUNT="1",
                        GIT_CONFIG_KEY_0=f"url.{repo.as_uri()}.insteadOf",
                        GIT_CONFIG_VALUE_0="https://github.com/team/repo.git"):
            self.assertEqual(skills.cached(entry), tree(self.source))

    def test_bad_download_never_enters_cache(self):
        entry = self.dependency()
        with patch("skills.download", return_value=self.source):
            with self.assertRaisesRegex(ValueError, "differs"):
                skills.cached(dict(entry, computedHash="0"*64))
        self.assertFalse(list(self.cache.rglob("SKILL.md")))
        for path in ("../SKILL.md", "/root/SKILL.md", ".git/SKILL.md"):
            with self.assertRaises(ValueError):
                skills.cached(dict(entry, skillPath=path))

    def test_lock_only_lifecycle(self):
        with patch("skills.fetch", return_value=(self.dependency(), self.source)):
            skills.edit("add", {}, {}, "demo", "team/repo")
        with patch("skills.download", side_effect=AssertionError("offline")):
            entries, desired = skills.collect()
            self.assertEqual(desired["demo"], tree(self.source))
            self.assertFalse(skills.VENDOR.exists())
            skills.edit("remove", entries, desired, "demo")
            self.assertNotIn("demo", skills.collect()[1])

    def test_failed_update_preserves_lock(self):
        entries = {"first": {"source": "team/a"}, "second": {"source": "team/b"}}
        path = skills.VENDOR / "first"
        shutil.copytree(self.source, path)
        before = skills.LOCK.read_bytes()
        with patch("skills.fetch", side_effect=[(self.dependency(), self.source), ValueError("bad source")]):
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
