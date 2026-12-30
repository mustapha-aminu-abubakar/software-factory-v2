import importlib.util
import contextlib
import io
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("factory", ROOT / "scripts/factory.py")
factory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(factory)


class FactoryTests(unittest.TestCase):
    def write_config(self, directory, content):
        path = Path(directory) / "factory.yml"
        path.write_text(content, encoding="utf-8")
        return path

    def test_minimal_example_resolves_and_renders_deterministically(self):
        hosts = factory.load_config(ROOT / "factory.example.yml")
        self.assertEqual([host["name"] for host in hosts], ["dev-a"])
        self.assertEqual(factory.inventory(hosts), factory.inventory(hosts))
        self.assertIn("[sessions]\ndev-a", factory.inventory(hosts))
        self.assertIn("[apps]\n", factory.inventory(hosts))

    def test_same_and_mixed_providers_and_host_overrides(self):
        content = """version: 1
defaults:
  ssh: {user: ubuntu, port: 22}
  providers: [codex, opencode]
development:
  servers:
    - {name: dev-a, ssh: azure-a, repositories: [example/a]}
    - {name: dev-c, ssh: azure-c, repositories: [example/c]}
    - name: dev-b
      ssh: {host: hetzner-b, port: 2222, private_address: 100.64.0.2}
      providers: [claude]
      repositories: [example/b]
"""
        with tempfile.TemporaryDirectory() as directory:
            hosts = factory.load_config(self.write_config(directory, content))
        self.assertEqual(hosts[0]["providers"], ["codex", "opencode"])
        self.assertEqual(hosts[1]["providers"], ["codex", "opencode"])
        self.assertEqual(hosts[2]["providers"], ["claude"])
        self.assertEqual(hosts[2]["ssh"]["user"], "ubuntu")
        self.assertEqual(hosts[2]["ssh"]["port"], 2222)
        self.assertEqual(hosts[2]["ssh"]["private_address"], "100.64.0.2")
        rendered = factory.inventory(hosts)
        self.assertIn('ansible_host=\'"100.64.0.2"\'', rendered)
        self.assertIn("factory_providers", rendered)

    def test_apps_only_and_separate_roles(self):
        content = """version: 1
applications:
  servers: [{name: app-a, ssh: app-a}]
"""
        with tempfile.TemporaryDirectory() as directory:
            hosts = factory.load_config(self.write_config(directory, content))
        self.assertEqual(factory.select_hosts(hosts, None), hosts)
        self.assertIn("[apps]\napp-a", factory.inventory(hosts))

    def test_selection_requires_explicit_multiple_and_rejects_invalid_choices(self):
        content = """version: 1
development:
  servers:
    - {name: dev-a, ssh: dev-a}
    - {name: dev-b, ssh: dev-b}
applications:
  servers: [{name: app-a, ssh: app-a}]
"""
        with tempfile.TemporaryDirectory() as directory:
            hosts = factory.load_config(self.write_config(directory, content))
        with self.assertRaisesRegex(factory.ConfigError, "multiple development"):
            factory.select_hosts(hosts, None)
        self.assertEqual([h["name"] for h in factory.select_hosts(hosts, "dev-b")], ["dev-b"])
        self.assertEqual([h["name"] for h in factory.select_hosts(hosts, "all")], ["dev-a", "dev-b", "app-a"])
        for selection, message in (("", "empty"), ("dev-a,", "empty"), ("dev-a,dev-a", "duplicate"), ("missing", "unknown"), ("app-a", "only development")):
            with self.subTest(selection=selection), self.assertRaisesRegex(factory.ConfigError, message):
                factory.select_hosts(hosts, selection)

    def test_rejects_unknown_fields_duplicate_names_and_bad_ports(self):
        cases = [
            ("version: 1\nnope: true\n", "unknown field"),
            ("version: 1\ndevelopment:\n  servers: [{name: dev, ssh: a}, {name: dev, ssh: b}]\n", "unique"),
            ("version: 1\ndevelopment:\n  servers: [{name: dev, ssh: {host: a, port: 70000}}]\n", "port"),
            ("version: 1\ndevelopment:\n  servers: [{name: dev, ssh: a, secret: x}]\n", "unknown field"),
            ("version: 1\nversion: 1\ndevelopment:\n  servers: [{name: dev, ssh: a}]\n", "duplicate key"),
            ("version: 1\ndevelopment:\n  servers: [{name: dev, ssh: '-o ProxyCommand=bad'}]\n", "SSH alias"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            for content, message in cases:
                with self.subTest(message=message):
                    path = self.write_config(directory, content)
                    with self.assertRaisesRegex(factory.ConfigError, message):
                        factory.load_config(path)

    def test_generated_inventory_is_private(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "inventory.ini"
            with contextlib.redirect_stdout(io.StringIO()):
                result = factory.main(["--config", str(ROOT / "factory.example.yml"), "--inventory", str(path), "--write"])
            self.assertEqual(result, 0)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIn("dev-a", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
