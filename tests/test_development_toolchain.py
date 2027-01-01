import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def tasks_from(path):
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


class DevelopmentToolchainTests(unittest.TestCase):
    def test_p2c_is_integrated_only_in_existing_os_configure_and_verify_paths(self):
        justfile = (ROOT / "justfile").read_text(encoding="utf-8")
        configure = tasks_from("os-configure.yml")[0]
        verify = tasks_from("os-verify.yml")[0]
        self.assertIn('configure selection="":', justfile)
        self.assertIn('verify selection="":', justfile)
        self.assertNotIn("dev-configure", justfile)
        self.assertNotIn("dev-verify", justfile)
        self.assertIn("private-prepare host:", justfile)
        self.assertIn("private-configure host:", justfile)
        self.assertIn("private-verify host:", justfile)
        self.assertEqual(configure["roles"], ["os_prerequisites", "development_toolchain"])
        verify_tasks = verify["tasks"]
        self.assertEqual(verify_tasks[-1]["ansible.builtin.import_role"]["name"], "development_toolchain")
        self.assertEqual(verify_tasks[-1]["ansible.builtin.import_role"]["tasks_from"], "verify")

    def test_configure_uses_non_privileged_account_and_preserves_existing_projects(self):
        tasks = tasks_from("roles/development_toolchain/tasks/main.yml")
        names = [task["name"] for task in tasks]
        account = next(task for task in tasks if task["name"] == "Create or retain the locked, non-privileged t3 account")
        self.assertTrue(account["ansible.builtin.user"]["password_lock"])
        self.assertEqual(account["ansible.builtin.user"]["password"], "!")
        groups = next(task for task in tasks if task["name"] == "Refuse to preserve privileged sudo or Docker group membership")
        self.assertIn("'sudo' not in dev_user_groups.stdout.split()", groups["ansible.builtin.assert"]["that"])
        self.assertIn("'docker' not in dev_user_groups.stdout.split()", groups["ansible.builtin.assert"]["that"])
        check = next(task for task in tasks if task["name"] == "Refuse to repurpose an existing projects directory")
        self.assertTrue(any("dev_projects_before.stat.pw_name == development_user" in rule
                            for rule in check["ansible.builtin.assert"]["that"]))
        create = next(task for task in tasks if task["name"] == "Create t3's private projects directory when it is absent")
        self.assertEqual(create["when"], "not dev_projects_before.stat.exists")
        self.assertLess(names.index("Refuse to repurpose an existing projects directory"),
                        names.index("Install host build prerequisites and user-namespace helpers"))

    def test_configure_uses_rootless_only_packages_verified_static_binaries_and_unit_checks(self):
        tasks = tasks_from("roles/development_toolchain/tasks/main.yml")
        names = [task["name"] for task in tasks]
        package_check = next(task for task in tasks if task["name"] == "Refuse existing Ubuntu or Docker CE rootful daemon packages")
        self.assertIn("'docker.io' not in ansible_facts.packages", package_check["ansible.builtin.assert"]["that"])
        self.assertIn("'docker-ce' not in ansible_facts.packages", package_check["ansible.builtin.assert"]["that"])
        self.assertIn("'rootlesskit' not in ansible_facts.packages", package_check["ansible.builtin.assert"]["that"])
        docker_packages = next(task for task in tasks if task["name"] == "Install Docker CLI and rootless extras without the privileged daemon package")
        self.assertEqual(set(docker_packages["ansible.builtin.apt"]["name"]),
                         {"docker-ce-cli", "docker-buildx-plugin", "docker-compose-plugin", "docker-ce-rootless-extras"})
        self.assertLess(names.index("Check that no rootful Docker service or socket is active or enabled"),
                        names.index("Install Docker CLI and rootless extras without the privileged daemon package"))
        self.assertLess(names.index("Install Docker CLI and rootless extras without the privileged daemon package"),
                        names.index("Recheck rootful Docker units after CLI and rootless package installation"))
        static_archive = next(task for task in tasks if task["name"] == "Download the pinned Docker static archive and verify its published SHA-256")
        self.assertIn("docker-{{ development_docker_version }}.tgz", static_archive["ansible.builtin.get_url"]["url"])
        self.assertIn(".tgz.sha256", static_archive["ansible.builtin.get_url"]["checksum"])
        binary_install = next(task for task in tasks if task["name"] == "Install Docker and containerd executables needed by rootless mode")
        self.assertEqual(binary_install["loop"], ["dockerd", "containerd", "containerd-shim-runc-v2", "ctr",
                                                  "runc", "docker-proxy", "docker-init"])
        self.assertNotIn("Download the Docker engine package without installing it", names)
        self.assertNotIn("Install Docker Engine", names)
        self.assertIn("apparmor", next(task for task in tasks if task["name"] == "Install host build prerequisites and user-namespace helpers")["ansible.builtin.apt"]["name"])

    def test_factory_azure_versions_are_pinned(self):
        defaults = tasks_from("roles/development_toolchain/defaults/main.yml")
        self.assertEqual(defaults["development_node_version"], "26.15.1")
        self.assertEqual(defaults["development_just_version"], "1.60.0")
        self.assertEqual(defaults["development_mise_version"], "2026.12.21")
        self.assertEqual(defaults["development_docker_version"], "29.10.2")

    def test_verify_is_read_only_and_checks_rootless_health_linger_and_path(self):
        tasks = tasks_from("roles/development_toolchain/tasks/verify.yml")
        modules = {module for task in tasks for module in task if module.startswith("ansible.builtin.")}
        for write_module in ("ansible.builtin.apt", "ansible.builtin.copy", "ansible.builtin.file",
                             "ansible.builtin.systemd", "ansible.builtin.user", "ansible.builtin.lineinfile"):
            self.assertNotIn(write_module, modules)
        text = str(tasks)
        for expected in ("factory-toolchain-health", "Linger", "rootless", "docker.service",
                         "socket", "/var/run/docker.sock", "passwd", "sudo", "systemd-run",
                         "DOCKER_HOST=unix:///run/user/"):
            self.assertIn(expected, text)

    def test_all_p2c_command_tasks_use_argument_vectors(self):
        for filename in ("roles/development_toolchain/tasks/main.yml", "roles/development_toolchain/tasks/verify.yml"):
            for task in tasks_from(filename):
                command = task.get("ansible.builtin.command")
                if command is not None:
                    with self.subTest(file=filename, task=task.get("name")):
                        self.assertIsInstance(command, dict)
                        self.assertIn("argv", command)


if __name__ == "__main__":
    unittest.main()
