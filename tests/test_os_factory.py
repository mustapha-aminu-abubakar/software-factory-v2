import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

import yaml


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

    def test_application_alias_cannot_be_selected_for_os_work(self):
        app_hosts = [{"name": "app-a", "role": "applications"}]
        with patch.object(os_factory.factory, "load_config", return_value=app_hosts), \
             patch.object(os_factory.factory, "main") as generate, \
             patch.object(os_factory, "run") as run:
            self.assertEqual(os_factory.main(["configure", "app-a"]), 2)
        generate.assert_not_called()
        run.assert_not_called()

    def test_legacy_site_reuses_common_package_role_with_unchanged_package_set(self):
        site = yaml.safe_load((ROOT / "site.yml").read_text(encoding="utf-8"))
        tasks = site[0]["tasks"]
        install = next(task for task in tasks if task.get("name") == "Install prerequisites")
        self.assertEqual(install["ansible.builtin.include_role"]["name"], "os_packages")
        self.assertEqual(install["vars"]["os_package_names"], ["curl", "ca-certificates", "git", "unzip", "acl"])
        common = yaml.safe_load((ROOT / "roles/os_packages/tasks/main.yml").read_text(encoding="utf-8"))[0]
        self.assertEqual(common["ansible.builtin.apt"]["update_cache"], True)
        self.assertEqual(common["ansible.builtin.apt"]["cache_valid_time"], 3600)

    def test_verify_is_read_only_and_fails_when_packages_or_patch_check_fail(self):
        play = yaml.safe_load((ROOT / "os-verify.yml").read_text(encoding="utf-8"))[0]
        self.assertFalse(play.get("become", False))
        tasks = play["tasks"]
        def flatten(task_list):
            for task in task_list:
                yield task
                yield from flatten(task.get("block", []))
                yield from flatten(task.get("always", []))

        all_tasks = list(flatten(tasks))
        module_names = {key for task in all_tasks for key in task if key.startswith("ansible.builtin.")}
        self.assertIn("ansible.builtin.package_facts", module_names)
        self.assertNotIn("ansible.builtin.apt", module_names)
        package_assert = next(task for task in all_tasks if task.get("name") == "Require every P2-A base package to be installed")
        self.assertIn("ansible.builtin.assert", package_assert)
        patch_assert = next(task for task in all_tasks if task.get("name") == "Require no pending Ubuntu security package updates")
        self.assertIn("ansible.builtin.assert", patch_assert)
        command_task = next(task for task in all_tasks if task.get("name") == "Count pending security updates with a memory-only APT cache")
        self.assertEqual(command_task["ansible.builtin.command"]["argv"][0:3], ["/usr/bin/python3", "-B", "-c"])
        self.assertNotIn("unattended-upgrade", str(tasks))

    def test_configure_gathers_its_own_release_facts_after_separate_preflight(self):
        configure = yaml.safe_load((ROOT / "os-configure.yml").read_text(encoding="utf-8"))[0]
        self.assertTrue(configure["gather_facts"])
        role = (ROOT / "roles/os_prerequisites/tasks/main.yml").read_text(encoding="utf-8")
        self.assertIn("ansible_facts['distribution_release']", role)
        self.assertNotIn("ansible_distribution_release", role)
        self.assertIn("python3-apt", role)

    def test_temporary_policy_checks_exact_effective_origin_and_never_counts_as_changed(self):
        content = (ROOT / "roles/os_prerequisites/tasks/main.yml").read_text(encoding="utf-8")
        self.assertIn("apt-config, dump, Unattended-Upgrade::Allowed-Origins, Unattended-Upgrade::Automatic-Reboot", content)
        self.assertIn('Unattended-Upgrade::Automatic-Reboot "false";', content)
        self.assertIn("stdout_lines == [", content)
        document = yaml.safe_load(content)

        def flatten(task_list):
            for task in task_list:
                yield task
                yield from flatten(task.get("block", []))
                yield from flatten(task.get("always", []))

        tasks = list(flatten(document))
        by_name = {task.get("name"): task for task in tasks}
        for task_name in ("Create a temporary isolated APT security policy", "Write temporary security-only APT origins", "Remove temporary APT security policy"):
            self.assertFalse(by_name[task_name].get("changed_when", True))
        self.assertFalse(by_name["Apply Ubuntu security updates only"].get("changed_when", True))
        self.assertIn("os_packages_after.stdout != os_packages_before.stdout", by_name["Capture installed package versions after security updates"]["changed_when"])
        self.assertIn("os_pending_security_packages.stdout | trim | int > 0", content)

    @unittest.skipUnless(shutil.which("apt-config"), "apt-config is not installed")
    def test_isolated_policy_effective_origin_is_exact_and_auto_reboot_is_off(self):
        policy = """Dir::Etc::Parts \"\";
Dir::Etc::main \"/dev/null\";
Unattended-Upgrade::Allowed-Origins:: \"Ubuntu:noble-security\";
Unattended-Upgrade::Automatic-Reboot \"false\";
"""
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "apt.conf"
            config.write_text(policy, encoding="utf-8")
            environment = dict(os.environ, APT_CONFIG=str(config))
            result = subprocess.run(
                ["apt-config", "dump", "Unattended-Upgrade::Allowed-Origins", "Unattended-Upgrade::Automatic-Reboot"],
                check=True, capture_output=True, text=True, env=environment,
            )
        self.assertEqual(result.stdout.splitlines(), [
            'Unattended-Upgrade::Allowed-Origins "";',
            'Unattended-Upgrade::Allowed-Origins:: "Ubuntu:noble-security";',
            'Unattended-Upgrade::Automatic-Reboot "false";',
        ])

    def test_security_upgrade_uses_temporary_explicit_security_only_origins(self):
        role = (ROOT / "roles/os_prerequisites/tasks/main.yml").read_text(encoding="utf-8")
        self.assertIn('Dir::Etc::Parts "";', role)
        self.assertIn('Dir::Etc::main "/dev/null";', role)
        self.assertIn("Ubuntu:{{ ansible_facts['distribution_release'] }}-security", role)
        self.assertIn('Unattended-Upgrade::Automatic-Reboot "false";', role)
        self.assertIn("dpkg-query", role)
        self.assertIn("apt-config, dump", role)
        self.assertIn("ansible_facts['distribution_release']", role)

    def test_check_recipe_syntax_checks_all_p2a_playbooks(self):
        justfile = (ROOT / "justfile").read_text(encoding="utf-8")
        for playbook in ("os-preflight.yml", "os-configure.yml", "os-verify.yml"):
            self.assertIn(f"ansible-playbook -i hosts.example.ini {playbook} --syntax-check", justfile)


if __name__ == "__main__":
    unittest.main()
