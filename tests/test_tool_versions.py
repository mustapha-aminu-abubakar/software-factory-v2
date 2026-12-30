import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import tool_versions


class ToolVersions(unittest.TestCase):
    def test_reports_versions_for_all_tools(self):
        def probe(args):
            return True, "tool 1.2.3\n"

        with patch("tool_versions.shutil.which", side_effect=lambda name: f"/bin/{name}"), \
                patch("tool_versions.probe", side_effect=probe) as run:
            output = tool_versions.render()

        self.assertEqual(run.call_count, 9)
        self.assertIn("Software Factory — Tool Versions", output)
        for name in ("Git", "mise", "Just", "Docker", "Docker Compose", "Node.js",
                     "Codex", "Claude Code", "OpenCode"):
            self.assertIn(f"{name:<16} 1.2.3\n", output)

    def test_missing_and_unavailable_tools_do_not_stop_later_checks(self):
        def which(name):
            return None if name == "mise" else f"/bin/{name}"

        def probe(args):
            if args[0] == "/bin/docker":
                return False, "private-token=secret"
            return True, f"{args[0]} 5.6.7"

        with patch("tool_versions.shutil.which", side_effect=which), \
                patch("tool_versions.probe", side_effect=probe):
            output = tool_versions.render()

        self.assertIn("mise             Not installed", output)
        self.assertIn("Docker           Unavailable", output)
        self.assertIn("Node.js          5.6.7", output)
        self.assertIn("OpenCode         5.6.7", output)
        self.assertNotIn("private-token", output)
        self.assertNotIn("secret", output)

    def test_command_returns_success_when_tools_are_missing(self):
        output = io.StringIO()
        with patch("tool_versions.shutil.which", return_value=None), \
                contextlib.redirect_stdout(output):
            result = tool_versions.main()
        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue().count("Not installed"), 9)


if __name__ == "__main__":
    unittest.main()
