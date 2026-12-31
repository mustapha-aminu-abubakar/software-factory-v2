import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import call, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("os_factory", ROOT / "scripts/os_factory.py")
os_factory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(os_factory)


class OSFactoryTests(unittest.TestCase):
    def setUp(self):
        self.load_config = patch.object(
            os_factory.factory, "load_config", return_value=[{"name": "dev-a", "role": "development"}]
        )
        self.load_config.start()
        self.addCleanup(self.load_config.stop)

    def test_configure_runs_preflight_before_os_playbook(self):
        with patch.object(os_factory.factory, "main", return_value=0) as generate, \
             patch.object(os_factory, "run", return_value=0) as run:
            self.assertEqual(os_factory.main(["configure", "dev-a"]), 0)
        generate.assert_called_once_with(["--write", "--inventory", "inventory.factory.yml", "--select", "dev-a"])
        self.assertEqual(run.call_args_list, [
            call(["python3", "scripts/preflight_runner.py", "--inventory", "inventory.factory.yml",
                  "--playbook", "os-preflight.yml", "--select", "dev-a"]),
            call(["ansible-playbook", "-i", "inventory.factory.yml", "os-configure.yml"]),
        ])

    def test_preflight_failure_blocks_all_host_configuration(self):
        with patch.object(os_factory.factory, "main", return_value=0), \
             patch.object(os_factory, "run", return_value=2) as run:
            self.assertEqual(os_factory.main(["configure"]), 2)
        run.assert_called_once_with(["python3", "scripts/preflight_runner.py", "--inventory", "inventory.factory.yml",
                                     "--playbook", "os-preflight.yml"])

    def test_verify_runs_preflight_then_only_read_only_playbook(self):
        with patch.object(os_factory.factory, "main", return_value=0), \
             patch.object(os_factory, "run", return_value=0) as run:
            self.assertEqual(os_factory.main(["verify"]), 0)
        self.assertEqual(run.call_args_list, [
            call(["python3", "scripts/preflight_runner.py", "--inventory", "inventory.factory.yml",
                  "--playbook", "os-preflight.yml"]),
            call(["ansible-playbook", "-i", "inventory.factory.yml", "os-verify.yml"]),
        ])

    def test_inventory_generation_failure_blocks_remote_preflight(self):
        with patch.object(os_factory.factory, "main", return_value=2) as generate, \
             patch.object(os_factory, "run") as run:
            self.assertEqual(os_factory.main(["configure", "dev-a"]), 2)
        generate.assert_called_once()
        run.assert_not_called()

    def test_apps_only_inventory_is_rejected_before_inventory_or_remote_work(self):
        with patch.object(os_factory.factory, "load_config", return_value=[{"name": "app-a", "role": "applications"}]), \
             patch.object(os_factory.factory, "main") as generate, \
             patch.object(os_factory, "run") as run:
            self.assertEqual(os_factory.main(["verify"]), 2)
        generate.assert_not_called()
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
