"""No sockets are opened. Exercise the controller's disarm decision."""
import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import private_access as access


def target():
    return {"name": "dev-a", "role": "development", "environment": None,
            "repositories": [], "providers": [], "tools": {},
            "ssh": {"host": "fixture", "user": "ubuntu",
                    "bootstrap_address": "192.0.2.1", "private_address": "100.64.0.2"}}


class DenialTests(unittest.TestCase):
    def test_only_explicit_connect_refusal_confirms_denial(self):
        for error in (TimeoutError(), ConnectionResetError(), PermissionError(),
                      OSError("network unavailable"), ConnectionAbortedError()):
            with self.subTest(error=error), patch.object(access.socket, "create_connection", side_effect=error):
                self.assertFalse(access.nonprivate_ssh_denied(target()))
        with patch.object(access.socket, "create_connection", side_effect=ConnectionRefusedError()):
            self.assertTrue(access.nonprivate_ssh_denied(target()))

    def test_accepted_socket_never_proves_denial(self):
        for response in (b"", b"S", b"HTTP/1.1", b"SSH-2.0-example", TimeoutError(),
                         ConnectionResetError(), ConnectionRefusedError()):
            with self.subTest(response=response), patch.object(access.socket, "create_connection") as connect:
                stream = connect.return_value.__enter__.return_value
                stream.recv.side_effect = [response]
                self.assertFalse(access.nonprivate_ssh_denied(target()))

    def test_dual_stack_requires_two_refusals(self):
        host = target()
        host["ssh"]["bootstrap_ipv6_address"] = "2001:db8::1"
        for second, expected in [(TimeoutError(), False), (ConnectionRefusedError(), True)]:
            with patch.object(access.socket, "create_connection",
                              side_effect=[ConnectionRefusedError(), second]) as connect:
                self.assertEqual(access.nonprivate_ssh_denied(host), expected)
                self.assertEqual(connect.call_count, 2)

    def test_inconclusive_probe_blocks_verify_first_and_repeat_disarm(self):
        for action, initial in [("verify", False), ("configure", False), ("configure", True)]:
            calls = []
            def run(command):
                calls.append(command)
                return int(initial and len(calls) == 2)

            errors = io.StringIO()
            with self.subTest(action=action, initial=initial), contextlib.redirect_stderr(errors), \
                    patch.object(access, "selected", return_value=target()), \
                    patch.object(access, "verify_pin", return_value=True), \
                    patch.object(access, "run", side_effect=run), \
                    patch.object(access, "nonprivate_ssh_reachable", return_value=True), \
                    patch.object(access.socket, "create_connection", side_effect=TimeoutError("private detail")):
                self.assertEqual(access.main([action, "dev-a"]), 1)
                self.assertEqual(len(calls), 4 if initial else 2)
                self.assertFalse(any("private-access-disarm.yml" in cmd for cmd in calls))
                self.assertIn("inconclusive", errors.getvalue())
                self.assertNotIn("private detail", errors.getvalue())
