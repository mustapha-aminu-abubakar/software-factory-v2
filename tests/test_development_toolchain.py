import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("development_toolchain", ROOT / "scripts/development_toolchain.py")
development_toolchain = importlib.util.module_from_spec(spec)
spec.loader.exec_module(development_toolchain)


def playbook(name):
    return yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))[0]


class DevelopmentToolchainTests(unittest.TestCase):
    def test_explicit_one_host_commands_leave_p2a_and_p2b_commands_unchanged(self):
        justfile = (ROOT / "justfile").read_text(encoding="utf-8")
        for recipe in ("dev-configure host:", "dev-verify host:", "private-configure host:",
                       "private-verify host:", 'configure selection="":', 'verify selection="":'):
            with self.subTest(recipe=recipe):
                self.assertIn(recipe, justfile)
        self.assertIn("development_toolchain.py configure", justfile)
        self.assertIn("development_toolchain.py verify", justfile)

    def test_controller_requires_os_and_private_access_gates_before_p2c(self):
        host = {
            "name": "dev-a", "role": "development",
            "ssh": {"host": "dev-a", "user": "ubuntu", "private_address": "100.64.0.20"},
            "repositories": [], "providers": [], "tools": {}, "environment": None,
        }
        with patch.object(development_toolchain.private_access, "selected", return_value=host), \
             patch.object(development_toolchain.private_access, "verify_pin", return_value=True), \
             patch.object(development_toolchain.private_access, "run_preflight", return_value=0) as preflight, \
             patch.object(development_toolchain.private_access, "run", side_effect=[1]) as run, \
             patch.object(development_toolchain.private_access, "nonprivate_ssh_denied") as denied:
            self.assertEqual(development_toolchain.main(["configure", "dev-a"]), 1)
        preflight.assert_called_once()
        self.assertIn("private-access-verify.yml", run.call_args.args[0][-1])
        denied.assert_not_called()

    def test_controller_stops_when_preflight_fails(self):
        host = {
            "name": "dev-a", "role": "development",
            "ssh": {"host": "dev-a", "user": "ubuntu", "private_address": "100.64.0.20"},
            "repositories": [], "providers": [], "tools": {}, "environment": None,
        }
        with patch.object(development_toolchain.private_access, "selected", return_value=host), \
             patch.object(development_toolchain.private_access, "verify_pin", return_value=True), \
             patch.object(development_toolchain.private_access, "run_preflight", return_value=2), \
             patch.object(development_toolchain.private_access, "run") as run:
            self.assertEqual(development_toolchain.main(["configure", "dev-a"]), 2)
        run.assert_not_called()

    def test_controller_runs_read_only_p2b_gate_then_only_the_selected_p2c_playbook(self):
        host = {
            "name": "dev-a", "role": "development",
            "ssh": {"host": "dev-a", "user": "ubuntu", "private_address": "100.64.0.20"},
            "repositories": [], "providers": [], "tools": {}, "environment": None,
        }
        with patch.object(development_toolchain.private_access, "selected", return_value=host), \
             patch.object(development_toolchain.private_access, "verify_pin", return_value=True), \
             patch.object(development_toolchain.private_access, "run_preflight", return_value=0) as preflight, \
             patch.object(development_toolchain.private_access, "run", return_value=0) as run, \
             patch.object(development_toolchain.private_access, "nonprivate_ssh_denied", return_value=True) as denied:
            self.assertEqual(development_toolchain.main(["verify", "dev-a"]), 0)
        self.assertEqual(run.call_count, 2)
        self.assertIn("private-access-verify.yml", run.call_args_list[0].args[0][-1])
        self.assertIn("development-toolchain-verify.yml", run.call_args_list[1].args[0][-1])
        preflight.assert_called_once()
        denied.assert_called_once_with(host)

    def test_configure_refuses_existing_privileged_docker_and_preserves_projects(self):
        text = (ROOT / "roles/development_toolchain/tasks/main.yml").read_text(encoding="utf-8")
        tasks = yaml.safe_load(text)
        names = [task["name"] for task in tasks]
        self.assertLess(names.index("Read installed package facts before Docker package changes"),
                        names.index("Install Docker CLI and rootless extras without the privileged daemon package"))
        self.assertLess(names.index("Check that no rootful Docker service or socket is active or enabled"),
                        names.index("Install Docker CLI and rootless extras without the privileged daemon package"))
        project_check = next(task for task in tasks if task["name"] == "Refuse to repurpose an existing projects directory")
        self.assertTrue(any("dev_projects_before.stat.pw_name == development_user" in rule
                            for rule in project_check["ansible.builtin.assert"]["that"]))
        create = next(task for task in tasks if task["name"] == "Create t3's private projects directory when it is absent")
        self.assertEqual(create["when"], "not dev_projects_before.stat.exists")
        docker_package_task = next(task for task in tasks if task["name"] == "Install Docker CLI and rootless extras without the privileged daemon package")
        self.assertEqual(set(docker_package_task["ansible.builtin.apt"]["name"]),
                         {"docker-ce-cli", "docker-buildx-plugin", "docker-compose-plugin", "docker-ce-rootless-extras"})
        self.assertNotIn("docker.io", docker_package_task["ansible.builtin.apt"]["name"])
        self.assertIn("Download the Docker engine package without installing it", names)
        self.assertIn("Install only the daemon executable needed by rootless mode", names)
        self.assertIn("Install only the container runtime executables needed by rootless mode", names)
        self.assertNotIn("Install Docker Engine", names)

    def test_configure_account_is_locked_and_never_grants_privileged_groups(self):
        tasks = yaml.safe_load((ROOT / "roles/development_toolchain/tasks/main.yml").read_text(encoding="utf-8"))
        account = next(task for task in tasks if task["name"] == "Create or retain the locked, non-privileged t3 account")
        self.assertTrue(account["ansible.builtin.user"]["password_lock"])
        self.assertEqual(account["ansible.builtin.user"]["password"], "!")
        groups = next(task for task in tasks if task["name"] == "Refuse to preserve privileged sudo or Docker group membership")
        self.assertIn("'sudo' not in dev_user_groups.stdout.split()", groups["ansible.builtin.assert"]["that"])
        self.assertIn("'docker' not in dev_user_groups.stdout.split()", groups["ansible.builtin.assert"]["that"])

    def test_verify_is_read_only_and_requires_rootless_health(self):
        tasks = playbook("development-toolchain-verify.yml")["tasks"]
        modules = {module for task in tasks for module in task if module.startswith("ansible.builtin.")}
        for write_module in ("ansible.builtin.apt", "ansible.builtin.copy", "ansible.builtin.file",
                             "ansible.builtin.systemd", "ansible.builtin.user", "ansible.builtin.lineinfile"):
            self.assertNotIn(write_module, modules)
        self.assertIn("/home/t3/.local/bin/factory-toolchain-health", str(tasks))
        self.assertIn("rootless", str(tasks))
        self.assertIn("Linger", str(tasks))

    def test_configure_and_verify_playbooks_have_syntax_safe_command_argv(self):
        for filename in ("development-toolchain-configure.yml", "development-toolchain-verify.yml"):
            document = yaml.safe_load((ROOT / filename).read_text(encoding="utf-8"))
            self.assertEqual(len(document), 1)
            for task in document[0].get("tasks", []):
                command = task.get("ansible.builtin.command")
                if command is not None:
                    with self.subTest(file=filename, task=task.get("name")):
                        self.assertIn("argv", command)


if __name__ == "__main__":
    unittest.main()
