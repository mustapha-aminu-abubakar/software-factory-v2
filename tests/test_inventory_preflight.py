"""Controller-only inventory checks. No SSH connections or guest required."""
import contextlib
import io
import json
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
import preflight_runner
import private_access


class InventoryPreflightTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ansible-inventory") and shutil.which("ansible-playbook"),
                         "Ansible is not installed")
    def test_repeated_private_preflight_with_verbose_output_and_unusable_default_tmp(self):
        host = {
            "name": "p2-test", "role": "development", "repositories": [], "providers": [],
            "tools": {}, "environment": None, "ssh": {"host": "fixture", "user": "ubuntu"},
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            play = root / "local.yml"
            play.write_text("""- hosts: sessions
  gather_facts: false
  connection: local
  tasks:
    - ansible.builtin.assert:
        that: inventory_hostname == factory_selected
""")
            for verbosity in ("0", "2"):
                with self.subTest(verbosity=verbosity), tempfile.TemporaryDirectory() as run_dir:
                    inventory = Path(run_dir) / "private.yml"
                    data = private_access.render_inventory(host, "100.64.0.20", 22, root / "pins")
                    private_access.factory.write_private(inventory, json.dumps(data))
                    with patch.dict(os.environ, ANSIBLE_VERBOSITY=verbosity,
                                    ANSIBLE_LOCAL_TEMP=str(play / "invalid")):
                        self.assertEqual(private_access.run([
                            sys.executable, "scripts/preflight_runner.py", "--inventory", str(inventory),
                            "--playbook", str(play), "--select", "p2-test",
                        ]), 0)

    def test_inventory_errors_are_distinct_redacted_and_stop_before_playbook(self):
        cases = [
            (subprocess.TimeoutExpired("secret", 30), "timed out", 1),
            (subprocess.CalledProcessError(3, "secret", stderr=b"secret"), "status 3", 1),
            (OSError("secret"), "cannot run", 1),
            (b"secret", "invalid inventory JSON", 1),
            (b'{"sessions":{"hosts":"secret"}}', "invalid development inventory", 1),
            (b'{"sessions":{"hosts":["secret"]}}', "unknown", 2),
        ]
        for result, message, expected in cases:
            def inventory_only(command, **kwargs):
                self.assertEqual(command[0], "ansible-inventory")
                output = Path(command[command.index("--output") + 1])
                self.assertEqual(output.parent.stat().st_mode & 0o777, 0o700)
                if isinstance(result, Exception):
                    raise result
                output.write_bytes(result)

            errors = io.StringIO()
            with self.subTest(message=message), contextlib.redirect_stderr(errors), \
                    patch.object(subprocess, "run", side_effect=inventory_only) as run:
                self.assertEqual(preflight_runner.main(["--inventory", "secret", "--select", "p2-test"]),
                                 expected)
                self.assertEqual(run.call_count, 1)
                self.assertIn(message, errors.getvalue())
                self.assertNotIn("secret", errors.getvalue())
                self.assertFalse(Path(run.call_args.kwargs["env"]["ANSIBLE_LOCAL_TEMP"]).exists())
