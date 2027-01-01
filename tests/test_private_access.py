import importlib.util
import sys
import tempfile
import unittest
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import yaml


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import preflight_runner
spec = importlib.util.spec_from_file_location("private_access", ROOT / "scripts/private_access.py")
private_access = importlib.util.module_from_spec(spec)
spec.loader.exec_module(private_access)


def host(bootstrap="198.51.100.20", private="100.64.0.20", role="development"):
    return {
        "name": "dev-a",
        "role": role,
        "ssh": {"host": "dev-a", "user": "ubuntu", "bootstrap_address": bootstrap, "private_address": private},
        "repositories": [], "providers": [], "tools": {}, "environment": None,
    }


class PrivateAccessTests(unittest.TestCase):
    def test_requires_one_dev_host_and_literal_tailscale_and_bootstrap_addresses(self):
        with patch.object(private_access.factory, "load_config", return_value=[host()]):
            selected = private_access.selected(Path("factory.yml"), "dev-a")
        self.assertEqual(selected["name"], "dev-a")

        for candidate, message in (
            (host(private="192.0.2.4"), "Tailscale IPv4"),
            (host(bootstrap="100.64.0.10"), "non-Tailscale"),
            (host(bootstrap="bootstrap.example"), "literal IP"),
            (host(role="applications"), "exactly one"),
        ):
            with self.subTest(message=message), patch.object(private_access.factory, "load_config", return_value=[candidate]):
                with self.assertRaisesRegex(private_access.factory.ConfigError, message):
                    private_access.selected(Path("factory.yml"), "dev-a")

    def test_inventory_pins_same_alias_and_disables_multiplexing_for_both_routes(self):
        target = host()
        target["ssh"]["host"] = "stable-ssh-alias"
        known_hosts = Path("/tmp/private known_hosts")
        for address in (target["ssh"]["bootstrap_address"], target["ssh"]["private_address"]):
            inventory = private_access.render_inventory(target, address, 22, known_hosts)
            variables = inventory["all"]["children"]["sessions"]["hosts"]["dev-a"]
            options = variables["ansible_ssh_common_args"]
            self.assertEqual(variables["ansible_host"], address)
            self.assertIn("HostKeyAlias=stable-ssh-alias", options)
            self.assertIn("StrictHostKeyChecking=yes", options)
            self.assertIn("PreferredAuthentications=publickey", options)
            self.assertIn("BatchMode=yes", options)
            self.assertIn("ControlMaster=no", options)
            self.assertIn("ControlPath=none", options)
            self.assertIn("ControlMaster=no", variables["ansible_ssh_args"])
            self.assertNotIn("ControlMaster=auto", variables["ansible_ssh_args"])
            self.assertIn("UserKnownHostsFile='/tmp/private known_hosts'", options)
            self.assertFalse(variables["ansible_ssh_multiplexing"])

    def test_localhost_bootstrap_forward_uses_its_own_port_and_private_ssh_stays_on_22(self):
        target = host(bootstrap="127.0.0.1", private="100.64.0.20")
        target["ssh"]["bootstrap_port"] = 41234
        target["ssh"]["private_port"] = 22
        with patch.object(private_access.factory, "load_config", return_value=[target]):
            private_access.selected(Path("factory.yml"), "dev-a")
        known_hosts = Path("/tmp/known_hosts")
        bootstrap = private_access.render_inventory(target, "127.0.0.1", 41234, known_hosts)
        private = private_access.render_inventory(target, "100.64.0.20", 22, known_hosts)
        hosts = lambda inventory: inventory["all"]["children"]["sessions"]["hosts"]["dev-a"]
        self.assertEqual((hosts(bootstrap)["ansible_host"], hosts(bootstrap)["ansible_port"]), ("127.0.0.1", 41234))
        self.assertEqual((hosts(private)["ansible_host"], hosts(private)["ansible_port"]), ("100.64.0.20", 22))

    def test_nonstandard_tailscale_ssh_port_is_rejected(self):
        target = host()
        target["ssh"]["private_port"] = 2222
        with patch.object(private_access.factory, "load_config", return_value=[target]):
            with self.assertRaisesRegex(private_access.factory.ConfigError, "Tailscale SSH port"):
                private_access.selected(Path("factory.yml"), "dev-a")

    def test_unpinned_identity_blocks_all_ansible_invocations(self):
        with patch.object(private_access, "selected", return_value=host()), \
             patch.object(private_access, "verify_pin", return_value=False), \
             patch.object(private_access, "run") as run:
            self.assertEqual(private_access.main(["configure", "dev-a"]), 2)
        run.assert_not_called()

    def test_private_verification_uses_only_private_route_and_is_read_only(self):
        target = host()
        with patch.object(private_access, "selected", return_value=target), \
             patch.object(private_access, "verify_pin", return_value=True), \
             patch.object(private_access, "run", return_value=0) as run, \
             patch.object(private_access, "nonprivate_ssh_reachable") as reachable, \
             patch.object(private_access, "nonprivate_ssh_denied", return_value=True) as denied:
            self.assertEqual(private_access.main(["verify", "dev-a"]), 0)
        self.assertEqual(run.call_count, 2)
        self.assertIn("preflight_runner.py", run.call_args_list[0].args[0][1])
        self.assertIn("private-access-verify.yml", run.call_args_list[1].args[0][-1])
        reachable.assert_not_called()
        denied.assert_called_once_with(target)

    def test_read_only_verify_fails_if_bootstrap_route_still_has_an_ssh_banner(self):
        target = host()
        with patch.object(private_access, "selected", return_value=target), \
             patch.object(private_access, "verify_pin", return_value=True), \
             patch.object(private_access, "run", return_value=0) as run, \
             patch.object(private_access, "nonprivate_ssh_denied", return_value=False) as denied:
            self.assertEqual(private_access.main(["verify", "dev-a"]), 1)
        self.assertEqual(run.call_count, 2)
        denied.assert_called_once_with(target)

    def test_configure_disarms_only_after_fresh_private_and_denied_bootstrap_checks(self):
        target = host()
        events = []
        verify_count = 0
        def run_checked(command):
            nonlocal verify_count
            if "private-access-verify.yml" in command:
                verify_count += 1
                if verify_count == 1:
                    return 1
                events.append("private-firewall-verified")
            if "private-access-disarm.yml" in command:
                events.append("rollback-disarm")
            if "private-access-configure.yml" in command:
                inventory_path = Path(command[command.index("-i") + 1])
                inventory = yaml.safe_load(inventory_path.read_text(encoding="utf-8"))
                selected_host = inventory["all"]["children"]["sessions"]["hosts"]["dev-a"]
                self.assertEqual(selected_host["ansible_host"], target["ssh"]["private_address"])
                self.assertEqual(selected_host["ansible_port"], 22)
            return 0
        def reachable_check(_host):
            events.append("bootstrap-banner-present")
            return True
        def denied_check(_host):
            events.append("bootstrap-banner-absent")
            return True
        with patch.object(private_access, "selected", return_value=target), \
             patch.object(private_access, "verify_pin", return_value=True), \
             patch.object(private_access, "nonprivate_ssh_reachable", side_effect=reachable_check), \
             patch.object(private_access, "run", side_effect=run_checked) as run, \
             patch.object(private_access, "nonprivate_ssh_denied", side_effect=denied_check):
            self.assertEqual(private_access.main(["configure", "dev-a"]), 0)
        self.assertEqual(run.call_count, 5)
        self.assertIn("preflight_runner.py", run.call_args_list[0].args[0][1])
        self.assertIn("private-access-verify.yml", run.call_args_list[1].args[0][-1])
        self.assertIn("private-access-configure.yml", run.call_args_list[2].args[0][-1])
        self.assertIn("private-access-verify.yml", run.call_args_list[3].args[0])
        self.assertIn("factory_require_rollback_timer=true", run.call_args_list[3].args[0])
        self.assertIn("private-access-disarm.yml", run.call_args_list[4].args[0][-1])
        self.assertLess(events.index("bootstrap-banner-present"), events.index("private-firewall-verified"))
        self.assertLess(events.index("private-firewall-verified"), events.index("bootstrap-banner-absent"))
        self.assertLess(events.index("bootstrap-banner-absent"), events.index("rollback-disarm"))

    def test_repeated_configure_skips_bootstrap_when_private_state_is_already_compliant(self):
        with patch.object(private_access, "selected", return_value=host()), \
             patch.object(private_access, "verify_pin", return_value=True), \
             patch.object(private_access, "run", return_value=0) as run, \
             patch.object(private_access, "nonprivate_ssh_reachable") as reachable, \
             patch.object(private_access, "nonprivate_ssh_denied", return_value=True) as denied:
            self.assertEqual(private_access.main(["configure", "dev-a"]), 0)
        self.assertEqual(run.call_count, 3)
        self.assertIn("private-access-verify.yml", run.call_args_list[1].args[0][-1])
        self.assertIn("private-access-disarm.yml", run.call_args_list[2].args[0][-1])
        reachable.assert_not_called()
        denied.assert_called_once()

    def test_repeated_configure_never_disarms_when_bootstrap_denial_fails(self):
        with patch.object(private_access, "selected", return_value=host()), \
             patch.object(private_access, "verify_pin", return_value=True), \
             patch.object(private_access, "run", return_value=0) as run, \
             patch.object(private_access, "nonprivate_ssh_denied", return_value=False) as denied:
            self.assertEqual(private_access.main(["configure", "dev-a"]), 1)
        self.assertEqual(run.call_count, 2)
        self.assertNotIn("private-access-disarm.yml", run.call_args_list[-1].args[0])
        denied.assert_called_once()

    def test_configure_failure_keeps_rollback_armed(self):
        with patch.object(private_access, "selected", return_value=host()), \
             patch.object(private_access, "verify_pin", return_value=True), \
             patch.object(private_access, "nonprivate_ssh_reachable", return_value=True), \
             patch.object(private_access, "run", side_effect=[0, 1, 1]) as run:
            self.assertEqual(private_access.main(["configure", "dev-a"]), 1)
        self.assertEqual(run.call_count, 3)
        self.assertIn("private-access-configure.yml", run.call_args_list[2].args[0][-1])

    def test_configure_refuses_when_controller_cannot_reach_bootstrap_route_before_change(self):
        with patch.object(private_access, "selected", return_value=host()), \
             patch.object(private_access, "verify_pin", return_value=True), \
             patch.object(private_access, "run", side_effect=[0, 1]) as run, \
             patch.object(private_access, "nonprivate_ssh_reachable", return_value=False):
            self.assertEqual(private_access.main(["configure", "dev-a"]), 1)
        self.assertEqual(run.call_count, 2)
        self.assertIn("preflight_runner.py", run.call_args_list[0].args[0][1])

    def test_nonprivate_check_requires_every_configured_bootstrap_family_to_be_closed(self):
        target = host()
        target["ssh"]["bootstrap_ipv6_address"] = "2001:4860:4860::8888"

        class OpenSocket:
            def settimeout(self, _timeout):
                return None

            def recv(self, _size):
                return b"SSH-2.0-synthetic\r\n"

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

        with patch.object(private_access.socket, "create_connection", side_effect=[ConnectionRefusedError(), OpenSocket()]) as connect:
            self.assertFalse(private_access.nonprivate_ssh_denied(target))
        self.assertEqual(connect.call_count, 2)
        self.assertEqual(connect.call_args_list[1].args[0][0], "2001:4860:4860::8888")

    def test_bootstrap_probe_requires_an_ssh_banner(self):
        class BannerSocket:
            def settimeout(self, _timeout):
                return None

            def recv(self, _size):
                return b"SSH-2.0-OpenSSH_9.6\r\n"

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

        with patch.object(private_access.socket, "create_connection", return_value=BannerSocket()):
            self.assertTrue(private_access.has_ssh_banner("127.0.0.1", 41234))
        with patch.object(private_access.socket, "create_connection", side_effect=TimeoutError()):
            self.assertFalse(private_access.has_ssh_banner("127.0.0.1", 41234))

    def test_ansible_ssh_args_disables_controlmaster_defaults(self):
        result = type("Result", (), {"returncode": 0})()
        with patch.object(private_access.subprocess, "run", return_value=result) as run:
            self.assertEqual(private_access.run(["ansible-playbook", "synthetic.yml"]), 0)
        args = run.call_args.kwargs["env"]["ANSIBLE_SSH_ARGS"]
        self.assertIn("ControlMaster=no", args)
        self.assertIn("ControlPath=none", args)
        self.assertIn("ControlPersist=no", args)

    def test_nonprivate_tcp_probe_uses_forwarded_bootstrap_port(self):
        target = host(bootstrap="127.0.0.1")
        target["ssh"]["bootstrap_port"] = 41234
        with patch.object(private_access.socket, "create_connection", side_effect=ConnectionRefusedError()) as connect:
            self.assertTrue(private_access.nonprivate_ssh_denied(target))
        self.assertEqual(connect.call_args.args, (("127.0.0.1", 41234),))

    def test_factory_config_accepts_optional_global_bootstrap_ipv6(self):
        config = """version: 1
development:
  servers:
    - name: dev-a
      ssh:
        host: dev-a
        user: ubuntu
        bootstrap_address: 198.51.100.10
        bootstrap_port: 41234
        bootstrap_ipv6_address: 2001:4860:4860::8888
        private_address: 100.64.0.10
        private_port: 22
      repositories: []
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "factory.yml"
            path.write_text(config, encoding="utf-8")
            target = private_access.selected(path, "dev-a")
        self.assertEqual(target["ssh"]["bootstrap_ipv6_address"], "2001:4860:4860::8888")
        self.assertEqual(target["ssh"]["bootstrap_port"], 41234)
        self.assertEqual(target["ssh"]["private_port"], 22)

    def test_configure_recipe_is_opt_in_and_p2a_commands_are_unchanged(self):
        justfile = (ROOT / "justfile").read_text(encoding="utf-8")
        self.assertIn("private-prepare host:", justfile)
        self.assertIn("private-configure host:", justfile)
        self.assertIn("private-verify host:", justfile)
        self.assertIn("python3 scripts/os_factory.py configure", justfile)
        self.assertIn("python3 scripts/os_factory.py verify", justfile)

    def test_prepare_only_installs_packages_and_never_enrolls(self):
        path = ROOT / "private-access-prepare.yml"
        play = yaml.safe_load(path.read_text(encoding="utf-8"))[0]
        modules = {key for task in play["tasks"] for key in task if key.startswith("ansible.builtin.")}
        self.assertIn("ansible.builtin.apt", modules)
        self.assertIn("ansible.builtin.systemd", modules)
        content = path.read_text(encoding="utf-8")
        self.assertNotIn("tailscale, up", content)
        self.assertIn("nftables", content)

    def test_prepare_is_separate_from_private_hardening_and_uses_bootstrap_route(self):
        target = host()
        with patch.object(private_access, "selected", return_value=target), \
             patch.object(private_access, "verify_pin", return_value=True), \
             patch.object(private_access, "run", return_value=0) as run:
            self.assertEqual(private_access.main(["prepare", "dev-a"]), 0)
        self.assertEqual(run.call_count, 2)
        self.assertIn("preflight_runner.py", run.call_args_list[0].args[0][1])
        self.assertIn("private-access-prepare.yml", run.call_args_list[1].args[0][-1])

    def test_prepare_does_not_require_private_address_before_enrollment(self):
        config = """version: 1
development:
  servers:
    - name: dev-a
      ssh:
        host: dev-a
        user: ubuntu
        bootstrap_address: 127.0.0.1
        bootstrap_port: 41234
      repositories: []
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "factory.yml"
            path.write_text(config, encoding="utf-8")
            self.assertEqual(private_access.selected(path, "dev-a", require_private=False)["name"], "dev-a")
            with self.assertRaisesRegex(private_access.factory.ConfigError, "private_address"):
                private_access.selected(path, "dev-a")

    def test_generated_private_inventory_passes_through_real_preflight_runner_selection(self):
        target = host()
        target["ssh"]["host"] = "stable-ssh-alias"
        inventory = private_access.render_inventory(target, "100.64.0.20", 22, Path("/tmp/pinned_hosts"))
        with tempfile.TemporaryDirectory() as directory:
            inventory_path = Path(directory) / "private.json"
            inventory_path.write_text(json.dumps(inventory), encoding="utf-8")
            real_run = subprocess.run
            calls = []

            def capture_runner(command, **kwargs):
                calls.append((command, kwargs))
                if command[0] == "ansible-inventory":
                    return real_run(command, **kwargs)
                return type("Result", (), {"returncode": 0, "stdout": "dev-a : ok=1 changed=0 unreachable=0 failed=0\n"})()

            with patch.object(private_access.subprocess, "run", side_effect=capture_runner), \
                 patch.dict(private_access.os.environ, {"ANSIBLE_SSH_ARGS": "-o ControlMaster=no -o ControlPath=none -o ControlPersist=no"}, clear=False):
                self.assertEqual(preflight_runner.main([
                    "--inventory", str(inventory_path), "--playbook", "os-preflight.yml", "--select", "dev-a"
                ]), 0)
            runner_command, runner_kwargs = calls[-1]
            self.assertIn("-i", runner_command)
            self.assertEqual(runner_command[-2:], ["-e", "factory_selected=dev-a"])
            self.assertIn("ControlMaster=no", runner_kwargs["env"]["ANSIBLE_SSH_ARGS"])
            check = real_run(["ansible-inventory", "-i", str(inventory_path), "--host", "dev-a"],
                             check=True, capture_output=True, text=True)
            variables = json.loads(check.stdout)
            self.assertEqual(variables["ansible_host"], "100.64.0.20")
            self.assertIn("HostKeyAlias=stable-ssh-alias", variables["ansible_ssh_args"])
            self.assertIn("ControlMaster=no", variables["ansible_ssh_args"])

    def test_all_ansible_command_tasks_use_argv(self):
        for filename in ("private-access-prepare.yml", "private-access-configure.yml",
                         "private-access-verify.yml", "private-access-disarm.yml"):
            document = yaml.safe_load((ROOT / filename).read_text(encoding="utf-8"))
            for play in document:
                for task in play["tasks"]:
                    command = task.get("ansible.builtin.command")
                    if command is not None:
                        with self.subTest(file=filename, task=task.get("name")):
                            self.assertIsInstance(command, dict)
                            self.assertIn("argv", command)

    def test_configure_arms_server_rollback_before_sshd_and_nft_changes(self):
        play = yaml.safe_load((ROOT / "private-access-configure.yml").read_text(encoding="utf-8"))[0]
        names = [task.get("name") for task in play["tasks"]]
        self.assertLess(names.index("Arm automatic server-side SSH rollback before access changes"),
                        names.index("Install keys-only non-root SSH policy"))
        self.assertLess(names.index("Arm automatic server-side SSH rollback before access changes"),
                        names.index("Write dedicated additive nftables SSH restriction"))
        nft = next(task for task in play["tasks"] if task.get("name") == "Write dedicated additive nftables SSH restriction")
        self.assertIn("table inet factory_private_ssh", nft["ansible.builtin.copy"]["content"])
        self.assertIn('iifname != "tailscale0" tcp dport 22 reject with tcp reset', nft["ansible.builtin.copy"]["content"])
        timer = next(task for task in play["tasks"] if task.get("name") == "Install persistent rollback timer unit")
        self.assertIn("OnActiveSec=10m", timer["ansible.builtin.copy"]["content"])
        armed = next(task for task in play["tasks"] if task.get("name") == "Arm automatic server-side SSH rollback before access changes")
        self.assertTrue(armed["ansible.builtin.systemd"]["enabled"])
        service = next(task for task in play["tasks"] if task.get("name") == "Install persistent SSH restriction service")
        self.assertIn("Before=ssh.socket ssh.service sshd.service", service["ansible.builtin.copy"]["content"])
        self.assertIn("WantedBy=sockets.target", service["ansible.builtin.copy"]["content"])

    def test_repeated_configure_only_reloads_open_ssh_when_policy_changes(self):
        play = yaml.safe_load((ROOT / "private-access-configure.yml").read_text(encoding="utf-8"))[0]
        tasks = {task.get("name"): task for task in play["tasks"]}
        active_check = tasks["Check whether the SSH service is active under systemd"]
        self.assertEqual(active_check["when"], "private_ssh_policy.changed")
        reload_task = tasks["Reload OpenSSH when the service is active"]
        self.assertIn("ssh_service_active.rc == 0", reload_task["when"])
        firewall_service = tasks["Apply SSH restriction and reload sshd"]["ansible.builtin.systemd"]
        self.assertIn("private_ssh_nft_file.changed", firewall_service["state"])
        self.assertIn("existing_private_table.rc != 0", firewall_service["state"])
        replace = tasks["Replace only a drifted role-owned nftables table"]["when"]
        self.assertIn("count('tcp dport 22') != 1", replace)
        self.assertIn("tcp dport 22 reject with tcp reset", replace)
        self.assertIn("tcp dport 22 reject with tcp reset", firewall_service["state"])
        verify = (ROOT / "private-access-verify.yml").read_text(encoding="utf-8")
        self.assertIn('iifname != "tailscale0" tcp dport 22 reject with tcp reset', verify)
        self.assertIn("count('accept') != 1", replace)

    def test_read_only_verification_does_not_write_or_disarm(self):
        play = yaml.safe_load((ROOT / "private-access-verify.yml").read_text(encoding="utf-8"))[0]
        modules = {key for task in play["tasks"] for key in task if key.startswith("ansible.builtin.")}
        self.assertNotIn("ansible.builtin.copy", modules)
        self.assertNotIn("ansible.builtin.systemd", modules)
        self.assertNotIn("ansible.builtin.apt", modules)
        self.assertIn("Require direct root SSH to be disabled", [task["name"] for task in play["tasks"]])
        self.assertIn("Confirm private target matches the enrolled Tailscale IPv4 address", [task["name"] for task in play["tasks"]])
        timer = next(task for task in play["tasks"] if task.get("name") == "Require rollback timer while configure is being verified")
        self.assertEqual(timer["when"], "factory_require_rollback_timer | default(false) | bool")

    def test_disarm_requires_live_timer_after_external_access_checks(self):
        play = yaml.safe_load((ROOT / "private-access-disarm.yml").read_text(encoding="utf-8"))[0]
        tasks = {task.get("name"): task for task in play["tasks"]}
        existence = tasks["Check whether the rollback timer unit still exists"]
        self.assertEqual(existence["ansible.builtin.stat"]["path"],
                         "/etc/systemd/system/factory-private-ssh-rollback.timer")
        self.assertEqual(tasks["Stop automatic rollback after private policy verification"]["when"],
                         "rollback_timer_unit.stat.exists")
        ordered_names = [task.get("name") for task in play["tasks"]]
        self.assertLess(ordered_names.index("Require a known rollback timer state"),
                        ordered_names.index("Stop automatic rollback after private policy verification"))
        for name in (
            "Read automatic rollback timer state",
            "Require a known rollback timer state",
            "Remove the expired rollback service unit",
            "Remove the completed rollback snapshot",
            "Remove completed rollback units and action",
            "Reload systemd after removing rollback units",
        ):
            with self.subTest(task=name):
                self.assertEqual(tasks[name]["when"], "rollback_timer_unit.stat.exists")

    def test_firewall_service_ordering_has_no_reverse_ssh_or_tailscale_edge(self):
        play = yaml.safe_load((ROOT / "private-access-configure.yml").read_text(encoding="utf-8"))[0]
        service = next(task for task in play["tasks"]
                       if task.get("name") == "Install persistent SSH restriction service")
        content = service["ansible.builtin.copy"]["content"]
        self.assertIn("After=network-pre.target tailscaled.service", content)
        self.assertIn("Before=ssh.socket ssh.service sshd.service", content)
        after = content.split("After=", 1)[1].splitlines()[0].split()
        before = content.split("Before=", 1)[1].splitlines()[0].split()
        self.assertNotIn("ssh.socket", after)
        self.assertNotIn("tailscaled.service", before)

    def test_rollback_restores_saved_sshd_and_separate_firewall_files(self):
        script = (ROOT / "files/factory-private-ssh-rollback").read_text(encoding="utf-8")
        self.assertIn("saved_value sshd", script)
        self.assertIn("saved_value nft", script)
        self.assertIn("saved_value service", script)
        self.assertIn("saved_value service_enabled", script)
        self.assertIn("saved_value service_active", script)
        self.assertIn("nft delete table inet factory_private_ssh", script)
        self.assertIn("systemctl reload ssh.service", script)
        self.assertIn("systemctl enable factory-private-ssh.service", script)
        self.assertIn("systemctl start factory-private-ssh.service", script)
        self.assertIn("set -u", script)
        self.assertNotIn("set -eu", script)
        self.assertIn("nft -f \"$nftfile\"", script)


if __name__ == "__main__":
    unittest.main()
