import importlib.util
import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("factory", ROOT / "scripts/factory.py")
factory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(factory)
check_spec = importlib.util.spec_from_file_location("bootstrap_check", ROOT / "scripts/bootstrap_check.py")
bootstrap_check = importlib.util.module_from_spec(check_spec)
check_spec.loader.exec_module(bootstrap_check)


class FactoryTests(unittest.TestCase):
    def write_config(self, directory, content):
        path = Path(directory) / "factory.yml"
        path.write_text(content, encoding="utf-8")
        return path

    def make_prerequisite_fixture(self, directory, python_present=True, yaml_ready=True, ansible_present=True,
                                  uid="0", sudo_status="1"):
        root = Path(directory)
        bin_dir = root / "bin"
        bin_dir.mkdir(exist_ok=True)
        marker = root / "yaml-ready"
        if yaml_ready:
            marker.touch()
        if python_present:
            python = bin_dir / "python3"
            python.write_text("#!/bin/sh\n[ \"$1\" = -c ] || exit 0\ntest -f \"$FAKE_YAML_READY\"\n", encoding="utf-8")
            python.chmod(0o755)
        if ansible_present:
            ansible = bin_dir / "ansible-playbook"
            ansible.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            ansible.chmod(0o755)
        id_command = bin_dir / "id"
        id_command.write_text("#!/bin/sh\nprintf '%s\\n' \"$FAKE_UID\"\n", encoding="utf-8")
        id_command.chmod(0o755)
        sudo = bin_dir / "sudo"
        sudo.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$FAKE_SUDO_LOG\"\nif [ \"$1\" = -n ] && [ \"$2\" = true ]; then exit \"$FAKE_SUDO_STATUS\"; fi\nif [ \"$1\" = -n ]; then shift; fi\nexec \"$@\"\n", encoding="utf-8")
        sudo.chmod(0o755)
        apt_log = root / "apt.log"
        sudo_log = root / "sudo.log"
        apt = bin_dir / "apt-get"
        apt.write_text(
            "#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$FAKE_APT_LOG\"\n"
            "if [ \"$1\" = install ]; then\n"
            "  /usr/bin/touch \"$FAKE_YAML_READY\"\n"
            "  if [ ! -x \"$FAKE_BIN/ansible-playbook\" ]; then printf '#!/bin/sh\\nexit 0\\n' > \"$FAKE_BIN/ansible-playbook\"; /bin/chmod +x \"$FAKE_BIN/ansible-playbook\"; fi\n"
            "  if [ ! -x \"$FAKE_BIN/python3\" ]; then printf '#!/bin/sh\\n[ \\\"$1\\\" = -c ] || exit 0\\ntest -f \\\"$FAKE_YAML_READY\\\"\\n' > \"$FAKE_BIN/python3\"; /bin/chmod +x \"$FAKE_BIN/python3\"; fi\n"
            "fi\n",
            encoding="utf-8",
        )
        apt.chmod(0o755)
        os_release = root / "os-release"
        os_release.write_text("ID=ubuntu\nVERSION_ID=24.04\n", encoding="utf-8")
        environment = dict(os.environ)
        environment.update({
            "PATH": str(bin_dir),
            "FAKE_BIN": str(bin_dir),
            "FAKE_YAML_READY": str(marker),
            "FAKE_APT_LOG": str(apt_log),
            "FAKE_SUDO_LOG": str(sudo_log),
            "FAKE_UID": uid,
            "FAKE_SUDO_STATUS": sudo_status,
        })
        return bin_dir, os_release, apt, apt_log, environment

    def run_prerequisite_helper(self, os_release, apt, environment):
        return subprocess.run([
            "/bin/bash", "-c", 'source "$1"; ensure_controller_prerequisites "$2" "$3"',
            "test", str(ROOT / "scripts/bootstrap_prereqs.sh"), str(os_release), str(apt),
        ], capture_output=True, text=True, env=environment)

    def test_minimal_example_resolves_and_renders_deterministically(self):
        hosts = factory.load_config(ROOT / "factory.example.yml")
        self.assertEqual([host["name"] for host in hosts], ["dev-a"])
        self.assertEqual(factory.inventory(hosts), factory.inventory(hosts))
        self.assertIn("dev-a:", factory.inventory(hosts))
        self.assertIn("sessions:", factory.inventory(hosts))

    def test_same_and_mixed_providers_and_host_overrides(self):
        content = """version: 1
defaults:
  shared:
    ssh: {user: ubuntu, port: 22}
  development:
    providers: [codex, opencode]
    tools: {node: "22", python: "3.12"}
development:
  servers:
    - {name: dev-a, ssh: azure-a, repositories: [example/a]}
    - {name: dev-c, ssh: azure-c, repositories: [example/c]}
    - name: dev-b
      ssh: {host: hetzner-b, port: 2222, private_address: 100.64.0.2}
      providers: [claude]
      tools: {node: "24"}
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
        self.assertEqual(hosts[2]["tools"], {"node": "24", "python": "3.12"})
        rendered = factory.inventory(hosts)
        self.assertIn("ansible_host: 100.64.0.2", rendered)
        self.assertIn("factory_providers", rendered)

    def test_apps_only_and_separate_roles(self):
        content = """version: 1
applications:
  servers: [{name: app-a, ssh: app-a}]
defaults:
  shared:
    ssh: {user: ubuntu}
  development:
    repositories: [example/dev]
    providers: [codex]
    tools: {node: "22"}
  applications:
    ssh: {user: deploy}
"""
        with tempfile.TemporaryDirectory() as directory:
            hosts = factory.load_config(self.write_config(directory, content))
        self.assertEqual(factory.select_hosts(hosts, None), hosts)
        self.assertIn("app-a:", factory.inventory(hosts))
        app = hosts[0]
        self.assertEqual(app["repositories"], [])
        self.assertEqual(app["providers"], [])
        self.assertEqual(app["tools"], {})
        self.assertEqual(app["ssh"]["user"], "deploy")
        self.assertEqual(factory.host_vars(app)["factory_tools"], {})
        with self.assertRaisesRegex(factory.ConfigError, "found no development"):
            factory.select_hosts(hosts, "all")

    def test_omitted_ssh_uses_complete_inherited_defaults(self):
        content = """version: 1
defaults:
  development:
    ssh: {host: inherited-host, user: ubuntu, port: 2200}
development:
  servers: [{name: dev-a}]
"""
        with tempfile.TemporaryDirectory() as directory:
            hosts = factory.load_config(self.write_config(directory, content))
        self.assertEqual(hosts[0]["ssh"], {"host": "inherited-host", "user": "ubuntu", "port": 2200})

    def test_environment_names_are_trimmed_before_uniqueness_checks(self):
        content = """version: 1
development:
  servers:
    - {name: dev-a, ssh: dev-a, environment: '  shared-env  '}
    - {name: dev-b, ssh: dev-b, environment: shared-env}
"""
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(factory.ConfigError, "T3 environment names must be unique"):
                factory.load_config(self.write_config(directory, content))
        one_host = content.replace("    - {name: dev-b, ssh: dev-b, environment: shared-env}\n", "")
        with tempfile.TemporaryDirectory() as directory:
            hosts = factory.load_config(self.write_config(directory, one_host))
        self.assertEqual(hosts[0]["environment"], "shared-env")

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
        self.assertEqual([h["name"] for h in factory.select_hosts(hosts, "all")], ["dev-a", "dev-b"])
        for selection, message in (("", "empty"), ("dev-a,", "empty"), ("dev-a,dev-a", "duplicate"), ("missing", "unknown"), ("app-a", "only development")):
            with self.subTest(selection=selection), self.assertRaisesRegex(factory.ConfigError, message):
                factory.select_hosts(hosts, selection)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(factory.main(["--config", str(ROOT / "factory.example.yml"), "--select", ""]), 2)

    def test_rejects_unknown_fields_duplicate_names_and_bad_ports(self):
        cases = [
            ("version: 1\nnope: true\n", "unknown field"),
            ("version: 1\ndevelopment:\n  servers: [{name: dev, ssh: a}, {name: dev, ssh: b}]\n", "unique"),
            ("version: 1\ndevelopment:\n  servers: [{name: dev, ssh: {host: a, port: 70000}}]\n", "port"),
            ("version: 1\ndevelopment:\n  servers: [{name: dev, ssh: a, secret: x}]\n", "unknown field"),
            ("version: 1\nversion: 1\ndevelopment:\n  servers: [{name: dev, ssh: a}]\n", "invalid YAML"),
            ("version: 1\ndevelopment:\n  servers: [{name: dev, ssh: '-o ProxyCommand=bad'}]\n", "SSH alias"),
            ("version: 1\ndevelopment:\n  servers: [{name: all, ssh: host}]\n", "reserved"),
            ("version: 1\ndevelopment:\n  servers: [{name: ungrouped, ssh: host}]\n", "reserved"),
            ("version: 1\ndevelopment:\n  servers: [{name: sessions, ssh: host}]\n", "reserved"),
            ("version: 1\ndevelopment:\n  servers: [{name: apps, ssh: host}]\n", "reserved"),
            ("version: 1\ndevelopment:\n  servers: [{name: dev, ssh: {host: host, private_address: 'bad host'}}]\n", "private_address"),
            ("version: 1\ndevelopment:\n  servers: [{name: dev, ssh: {host: host, bootstrap_address: '-o ProxyCommand=x'}}]\n", "bootstrap_address"),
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
            path.write_text("old content", encoding="utf-8")
            path.chmod(0o644)
            with contextlib.redirect_stdout(io.StringIO()):
                result = factory.main(["--config", str(ROOT / "factory.example.yml"), "--inventory", str(path), "--write"])
            self.assertEqual(result, 0)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIn("dev-a", path.read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("ansible-inventory"), "ansible-inventory is not installed")
    def test_generated_yaml_inventory_round_trips_typed_vars_and_effective_environment(self):
        content = """version: 1
defaults:
  shared: {ssh: {user: ubuntu}}
  development: {providers: [codex], tools: {node: "22", python: "3.12"}}
  applications: {ssh: {user: deploy}}
development:
  servers:
    - {name: dev-a, ssh: {host: dev-a, port: 2222}, repositories: [example/a], tools: {node: "24"}}
applications:
  servers: [{name: app-a, ssh: app-a}]
"""
        with tempfile.TemporaryDirectory() as directory:
            config = self.write_config(directory, content)
            path = Path(directory) / "inventory.factory.yml"
            hosts = factory.load_config(config)
            factory.write_private(path, factory.inventory(hosts))
            result = subprocess.run(["ansible-inventory", "-i", str(path), "--list"], check=True,
                                    capture_output=True, text=True)
        hostvars = json.loads(result.stdout)["_meta"]["hostvars"]
        dev = hostvars["dev-a"]
        app = hostvars["app-a"]
        self.assertIsInstance(dev["ansible_port"], int)
        self.assertEqual(dev["ansible_port"], 2222)
        self.assertEqual(dev["factory_repositories"], ["example/a"])
        self.assertEqual(dev["factory_providers"], ["codex"])
        self.assertEqual(dev["factory_tools"], {"node": "24", "python": "3.12"})
        self.assertEqual(dev["factory_environment"], "dev-a")
        self.assertEqual(app["factory_repositories"], [])
        self.assertEqual(app["factory_providers"], [])
        self.assertEqual(app["factory_tools"], {})
        self.assertNotIn("factory_environment", app)

    @unittest.skipUnless(shutil.which("ansible-playbook"), "ansible-playbook is not installed")
    def test_preflight_runner_fails_on_duplicate_machine_identity_across_roles_locally(self):
        inventory = """all:
  children:
    sessions:
      hosts:
        synthetic-dev: {ansible_connection: local}
    apps:
      hosts:
        synthetic-app: {ansible_connection: local}
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.yml"
            path.write_text(inventory, encoding="utf-8")
            # Selected development readiness follows identity validation. The
            # app result therefore proves the actual hostvars machine_id check.
            result = subprocess.run(["python3", str(ROOT / "scripts/preflight_runner.py"), "--inventory", str(path),
                                     "--select", "synthetic-dev"], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Preflight synthetic-dev: failed", result.stdout)
        self.assertIn("Preflight synthetic-app: failed", result.stdout)
        self.assertNotIn("Duplicate machine identity detected", result.stdout + result.stderr)

    def test_preflight_runner_redacts_raw_ssh_and_fact_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory) / "bin"
            bin_dir.mkdir()
            fake = bin_dir / "ansible-playbook"
            fake.write_text("#!/bin/sh\nprintf '%s\\n' 'SSH failure FACT-SECRET leaked' >&2\nprintf '%s\\n' 'PLAY RECAP' 'synthetic-dev : ok=0 changed=0 unreachable=1 failed=0 skipped=0 rescued=0 ignored=0'\nexit 2\n", encoding="utf-8")
            fake.chmod(0o755)
            inventory = Path(directory) / "synthetic.yml"
            inventory.write_text("all: {hosts: {synthetic-dev: {}}}\n", encoding="utf-8")
            environment = dict(os.environ)
            environment["PATH"] = str(bin_dir) + os.pathsep + environment["PATH"]
            result = subprocess.run(["python3", str(ROOT / "scripts/preflight_runner.py"), "--inventory", str(inventory)],
                                    capture_output=True, text=True, env=environment)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Preflight synthetic-dev: failed", result.stdout)
        self.assertIn("raw SSH and fact output was suppressed", result.stderr)
        self.assertNotIn("FACT-SECRET", result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("just"), "just is not installed")
    def test_factory_inventory_default_does_not_pass_select(self):
        result = subprocess.run(["just", "--dry-run", "factory-inventory"], cwd=ROOT,
                                capture_output=True, text=True, check=True)
        self.assertNotIn("--select", result.stdout + result.stderr)

    def test_preview_and_yaml_errors_do_not_disclose_ssh_values(self):
        secret_alias = "private-alias-do-not-print"
        content = f"version: 1\ndevelopment:\n  servers: [{{name: dev-a, ssh: {secret_alias}}}]\n"
        with tempfile.TemporaryDirectory() as directory:
            config = self.write_config(directory, content)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(factory.main(["--config", str(config)]), 0)
            self.assertNotIn(secret_alias, output.getvalue())
            bad = self.write_config(directory, f"version: 1\nvalue: {secret_alias}: invalid\n")
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                self.assertEqual(factory.main(["--config", str(bad)]), 2)
            self.assertNotIn(secret_alias, errors.getvalue())

    def test_bootstrap_forwards_selection_and_checks_pinned_versions(self):
        script = (ROOT / "bootstrap.sh").read_text(encoding="utf-8")
        self.assertIn('selection_args=(--select "$1")', script)
        self.assertGreaterEqual(script.count('"${selection_args[@]}"'), 2)
        result = subprocess.run(["python3", str(ROOT / "scripts/bootstrap_check.py")], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_prerequisites_skip_apt_when_ready(self):
        with tempfile.TemporaryDirectory() as directory:
            _, os_release, apt, apt_log, environment = self.make_prerequisite_fixture(directory)
            result = self.run_prerequisite_helper(os_release, apt, environment)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse(apt_log.exists())

    def test_prerequisites_install_only_missing_packages(self):
        with tempfile.TemporaryDirectory() as directory:
            _, os_release, apt, apt_log, environment = self.make_prerequisite_fixture(
                directory, python_present=False, yaml_ready=False, ansible_present=False)
            result = self.run_prerequisite_helper(os_release, apt, environment)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(apt_log.read_text(encoding="utf-8").splitlines(), [
                "update", "install -y --no-install-recommends python3 python3-yaml ansible-core",
            ])

    def test_prerequisites_install_only_missing_ansible_package(self):
        with tempfile.TemporaryDirectory() as directory:
            _, os_release, apt, apt_log, environment = self.make_prerequisite_fixture(directory, ansible_present=False)
            result = self.run_prerequisite_helper(os_release, apt, environment)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(apt_log.read_text(encoding="utf-8").splitlines(), [
                "update", "install -y --no-install-recommends ansible-core",
            ])

    def test_prerequisites_use_noninteractive_sudo_for_package_steps(self):
        with tempfile.TemporaryDirectory() as directory:
            _, os_release, apt, apt_log, environment = self.make_prerequisite_fixture(
                directory, ansible_present=False, uid="1000", sudo_status="0")
            result = self.run_prerequisite_helper(os_release, apt, environment)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(apt_log.read_text(encoding="utf-8").splitlines(), [
                "update", "install -y --no-install-recommends ansible-core",
            ])
            sudo_log = Path(directory) / "sudo.log"
            self.assertEqual(sudo_log.read_text(encoding="utf-8").splitlines(), [
                "-n true", f"-n {apt} update", f"-n {apt} install -y --no-install-recommends ansible-core",
            ])

    def test_prerequisites_fail_without_install_on_unsupported_os_or_privileges(self):
        for kind in ("unsupported", "privileges"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                _, os_release, apt, apt_log, environment = self.make_prerequisite_fixture(
                    directory, python_present=False, yaml_ready=False, ansible_present=False,
                    uid="1000" if kind == "privileges" else "0", sudo_status="1")
                if kind == "unsupported":
                    os_release.write_text("ID=debian\nVERSION_ID=12\n", encoding="utf-8")
                result = self.run_prerequisite_helper(os_release, apt, environment)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(apt_log.exists())
                self.assertIn("Ubuntu 24.04" if kind == "unsupported" else "root or configure noninteractive sudo",
                              result.stderr)

    def test_bootstrap_checks_config_before_any_install_attempt(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / "scripts").mkdir()
            shutil.copy(ROOT / "bootstrap.sh", project / "bootstrap.sh")
            shutil.copy(ROOT / "scripts/bootstrap_prereqs.sh", project / "scripts/bootstrap_prereqs.sh")
            (project / "factory.example.yml").write_text("version: 1\n", encoding="utf-8")
            _, _, _, apt_log, environment = self.make_prerequisite_fixture(project, python_present=False,
                                                                           yaml_ready=False, ansible_present=False)
            dirname = project / "bin/dirname"
            dirname.write_text("#!/bin/sh\nprintf '%s\\n' \"${1%/*}\"\n", encoding="utf-8")
            dirname.chmod(0o755)
            result = subprocess.run(["/bin/bash", str(project / "bootstrap.sh")], capture_output=True,
                                    text=True, env=environment)
            self.assertEqual(result.returncode, 2)
            self.assertIn("Missing factory.yml", result.stderr)
            self.assertFalse(apt_log.exists())

    def test_controller_profile_match_accepts_laptop_and_azure_only_as_complete_tuples(self):
        profiles = {
            "azure": {"python": "3.12.3", "ansible-core": "2.16.3", "pyyaml": "6.0.1"},
            "laptop": {"python": "3.14.4", "ansible-core": "2.20.1", "pyyaml": "6.0.3"},
        }
        self.assertEqual(bootstrap_check.match_profile(profiles["laptop"], profiles), "laptop")
        self.assertEqual(bootstrap_check.match_profile(profiles["azure"], profiles), "azure")
        unsupported = {**profiles["laptop"], "pyyaml": "6.0.2"}
        self.assertIsNone(bootstrap_check.match_profile(unsupported, profiles))

    @unittest.skipUnless(shutil.which("ansible-inventory"), "ansible-inventory is not installed")
    def test_preflight_inventory_is_distinct_and_does_not_overwrite_selection(self):
        content = """version: 1
development:
  servers:
    - {name: dev-a, ssh: dev-a}
    - {name: dev-b, ssh: dev-b}
applications:
  servers: [{name: app-a, ssh: app-a}]
"""
        with tempfile.TemporaryDirectory() as directory:
            config = self.write_config(directory, content)
            selected_path = Path(directory) / "inventory.factory.yml"
            preflight_path = Path(directory) / "inventory.factory.preflight.yml"
            selected = factory.inventory(factory.select_hosts(factory.load_config(config), "dev-b"))
            factory.write_private(selected_path, selected)
            before = selected_path.read_bytes()
            with contextlib.redirect_stdout(io.StringIO()):
                result = factory.main(["--config", str(config), "--select", "dev-b", "--preflight",
                                       "--inventory", str(preflight_path), "--write"])
            self.assertEqual(result, 0)
            self.assertEqual(selected_path.read_bytes(), before)
            round_trip = subprocess.run(["ansible-inventory", "-i", str(preflight_path), "--list"], check=True,
                                        capture_output=True, text=True)
            self.assertEqual(preflight_path.stat().st_mode & 0o777, 0o600)
        hostvars = json.loads(round_trip.stdout)["_meta"]["hostvars"]
        self.assertEqual(set(hostvars), {"dev-a", "dev-b", "app-a"})

    @unittest.skipUnless(shutil.which("just"), "just is not installed")
    def test_preflight_recipes_use_dedicated_ignored_identity_inventory(self):
        default = subprocess.run(["just", "--dry-run", "preflight"], cwd=ROOT,
                                 capture_output=True, text=True, check=True)
        selected = subprocess.run(["just", "--dry-run", "preflight-target", "dev-b"], cwd=ROOT,
                                  capture_output=True, text=True, check=True)
        outputs = [default.stderr + default.stdout, selected.stderr + selected.stdout]
        for output in outputs:
            self.assertIn("--preflight", output)
            self.assertIn("inventory.factory.preflight.yml", output)
        ignored = subprocess.run(["git", "check-ignore", "inventory.factory.preflight.yml"], cwd=ROOT,
                                 capture_output=True, text=True)
        self.assertEqual(ignored.returncode, 0)


if __name__ == "__main__":
    unittest.main()
