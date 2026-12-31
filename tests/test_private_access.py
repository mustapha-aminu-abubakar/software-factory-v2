import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("private_access", ROOT / "scripts/private_access.py")
private_access = importlib.util.module_from_spec(spec)
spec.loader.exec_module(private_access)


def host(bootstrap="198.51.100.20", private="100.64.0.20", role="development"):
    return {
        "name": "dev-a",
        "role": role,
        "ssh": {"host": "bootstrap", "user": "ubuntu", "bootstrap_address": bootstrap, "private_address": private},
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
        known_hosts = Path("/tmp/private known_hosts")
        for address in (target["ssh"]["bootstrap_address"], target["ssh"]["private_address"]):
            inventory = private_access.render_inventory(target, address, known_hosts)
            variables = inventory["all"]["children"]["sessions"]["hosts"]["dev-a"]
            options = variables["ansible_ssh_common_args"]
            self.assertEqual(variables["ansible_host"], address)
            self.assertIn("HostKeyAlias=dev-a", options)
            self.assertIn("StrictHostKeyChecking=yes", options)
            self.assertIn("PreferredAuthentications=publickey", options)
            self.assertIn("BatchMode=yes", options)
            self.assertIn("ControlMaster=no", options)
            self.assertIn("ControlPath=none", options)
            self.assertIn("UserKnownHostsFile='/tmp/private known_hosts'", options)
            self.assertFalse(variables["ansible_ssh_multiplexing"])

    def test_unpinned_identity_blocks_all_ansible_invocations(self):
        with patch.object(private_access, "selected", return_value=host()), \
             patch.object(private_access, "verify_pin", return_value=False), \
             patch.object(private_access, "run") as run:
            self.assertEqual(private_access.main(["configure", "dev-a"]), 2)
        run.assert_not_called()

    def test_private_verification_never_disarms_and_requires_nonprivate_denial(self):
        target = host()
        with patch.object(private_access, "selected", return_value=target), \
             patch.object(private_access, "verify_pin", return_value=True), \
             patch.object(private_access, "run", return_value=0) as run, \
             patch.object(private_access, "nonprivate_ssh_denied", return_value=False):
            self.assertEqual(private_access.main(["verify", "dev-a"]), 1)
        self.assertEqual(run.call_count, 2)
        self.assertIn("preflight_runner.py", run.call_args_list[0].args[0][1])
        self.assertIn("private-access-verify.yml", run.call_args_list[1].args[0][-1])

    def test_configure_disarms_only_after_fresh_private_and_denied_bootstrap_checks(self):
        target = host()
        with patch.object(private_access, "selected", return_value=target), \
             patch.object(private_access, "verify_pin", return_value=True), \
             patch.object(private_access, "nonprivate_ssh_reachable", return_value=True), \
             patch.object(private_access, "run", return_value=0) as run, \
             patch.object(private_access, "nonprivate_ssh_denied", return_value=True):
            self.assertEqual(private_access.main(["configure", "dev-a"]), 0)
        self.assertEqual(run.call_count, 4)
        self.assertIn("preflight_runner.py", run.call_args_list[0].args[0][1])
        self.assertIn("private-access-configure.yml", run.call_args_list[1].args[0][-1])
        self.assertIn("private-access-verify.yml", run.call_args_list[2].args[0][-1])
        self.assertIn("private-access-disarm.yml", run.call_args_list[3].args[0][-1])

    def test_configure_failure_keeps_rollback_armed(self):
        with patch.object(private_access, "selected", return_value=host()), \
             patch.object(private_access, "verify_pin", return_value=True), \
             patch.object(private_access, "nonprivate_ssh_reachable", return_value=True), \
             patch.object(private_access, "run", side_effect=[0, 1]) as run:
            self.assertEqual(private_access.main(["configure", "dev-a"]), 1)
        self.assertEqual(run.call_count, 2)
        self.assertIn("private-access-configure.yml", run.call_args_list[1].args[0][-1])

    def test_configure_refuses_when_controller_cannot_reach_bootstrap_route_before_change(self):
        with patch.object(private_access, "selected", return_value=host()), \
             patch.object(private_access, "verify_pin", return_value=True), \
             patch.object(private_access, "run", return_value=0) as run, \
             patch.object(private_access, "nonprivate_ssh_reachable", return_value=False):
            self.assertEqual(private_access.main(["configure", "dev-a"]), 1)
        run.assert_called_once()
        self.assertIn("preflight_runner.py", run.call_args.args[0][1])

    def test_nonprivate_check_requires_every_configured_bootstrap_family_to_be_closed(self):
        target = host()
        target["ssh"]["bootstrap_ipv6_address"] = "2001:4860:4860::8888"

        class OpenSocket:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

        with patch.object(private_access.socket, "create_connection", side_effect=[OSError("closed"), OpenSocket()]) as connect:
            self.assertFalse(private_access.nonprivate_ssh_denied(target))
        self.assertEqual(connect.call_count, 2)
        self.assertEqual(connect.call_args_list[1].args[0][0], "2001:4860:4860::8888")

    def test_factory_config_accepts_optional_global_bootstrap_ipv6(self):
        config = """version: 1
development:
  servers:
    - name: dev-a
      ssh:
        host: dev-a
        user: ubuntu
        bootstrap_address: 198.51.100.10
        bootstrap_ipv6_address: 2001:4860:4860::8888
        private_address: 100.64.0.10
      repositories: []
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "factory.yml"
            path.write_text(config, encoding="utf-8")
            target = private_access.selected(path, "dev-a")
        self.assertEqual(target["ssh"]["bootstrap_ipv6_address"], "2001:4860:4860::8888")

    def test_configure_recipe_is_opt_in_and_p2a_commands_are_unchanged(self):
        justfile = (ROOT / "justfile").read_text(encoding="utf-8")
        self.assertIn("private-configure host:", justfile)
        self.assertIn("private-verify host:", justfile)
        self.assertIn("python3 scripts/os_factory.py configure", justfile)
        self.assertIn("python3 scripts/os_factory.py verify", justfile)

    def test_configure_arms_server_rollback_before_sshd_and_nft_changes(self):
        play = yaml.safe_load((ROOT / "private-access-configure.yml").read_text(encoding="utf-8"))[0]
        names = [task.get("name") for task in play["tasks"]]
        self.assertLess(names.index("Arm automatic server-side SSH rollback before access changes"),
                        names.index("Install keys-only non-root SSH policy"))
        self.assertLess(names.index("Arm automatic server-side SSH rollback before access changes"),
                        names.index("Write dedicated additive nftables SSH restriction"))
        nft = next(task for task in play["tasks"] if task.get("name") == "Write dedicated additive nftables SSH restriction")
        self.assertIn("table inet factory_private_ssh", nft["ansible.builtin.copy"]["content"])
        self.assertIn('iifname != "tailscale0" tcp dport 22 drop', nft["ansible.builtin.copy"]["content"])
        timer = next(task for task in play["tasks"] if task.get("name") == "Install persistent rollback timer unit")
        self.assertIn("OnActiveSec=10m", timer["ansible.builtin.copy"]["content"])
        armed = next(task for task in play["tasks"] if task.get("name") == "Arm automatic server-side SSH rollback before access changes")
        self.assertTrue(armed["ansible.builtin.systemd"]["enabled"])

    def test_repeated_configure_only_reloads_open_ssh_when_policy_changes(self):
        play = yaml.safe_load((ROOT / "private-access-configure.yml").read_text(encoding="utf-8"))[0]
        tasks = {task.get("name"): task for task in play["tasks"]}
        reload_task = tasks["Reload OpenSSH with validated keys-only policy"]
        self.assertEqual(reload_task["when"], "private_ssh_policy.changed")
        firewall_service = tasks["Apply SSH restriction and reload sshd"]["ansible.builtin.systemd"]
        self.assertIn("private_ssh_nft_file.changed", firewall_service["state"])
        self.assertIn("existing_private_table.rc != 0", firewall_service["state"])

    def test_read_only_verification_does_not_write_or_disarm(self):
        play = yaml.safe_load((ROOT / "private-access-verify.yml").read_text(encoding="utf-8"))[0]
        modules = {key for task in play["tasks"] for key in task if key.startswith("ansible.builtin.")}
        self.assertNotIn("ansible.builtin.copy", modules)
        self.assertNotIn("ansible.builtin.systemd", modules)
        self.assertNotIn("ansible.builtin.apt", modules)
        self.assertIn("Confirm rollback timer is still armed until external checks complete", [task["name"] for task in play["tasks"]])

    def test_rollback_restores_saved_sshd_and_separate_firewall_files(self):
        script = (ROOT / "files/factory-private-ssh-rollback").read_text(encoding="utf-8")
        self.assertIn("sshd=", script)
        self.assertIn("nft=", script)
        self.assertIn("service=", script)
        self.assertIn("nft delete table inet factory_private_ssh", script)
        self.assertIn("systemctl reload ssh.service", script)


if __name__ == "__main__":
    unittest.main()
