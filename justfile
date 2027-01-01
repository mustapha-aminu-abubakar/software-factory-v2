tf := "tofu -chdir=infrastructure/oracle"

default:
    @just --list

init:
    {{tf}} init

check:
    python3 -B -m unittest discover -s tests
    ansible-playbook -i hosts.example.ini site.yml --syntax-check
    ansible-playbook -i hosts.example.ini skills.yml --syntax-check
    ansible-playbook -i hosts.example.ini os-preflight.yml --syntax-check
    ansible-playbook -i hosts.example.ini os-configure.yml --syntax-check
    ansible-playbook -i hosts.example.ini os-verify.yml --syntax-check
    ansible-playbook -i hosts.example.ini private-access-prepare.yml --syntax-check
    ansible-playbook -i hosts.example.ini private-access-configure.yml --syntax-check
    ansible-playbook -i hosts.example.ini private-access-verify.yml --syntax-check
    ansible-playbook -i hosts.example.ini private-access-disarm.yml --syntax-check
    ansible-playbook -i hosts.example.ini development-toolchain-configure.yml --syntax-check
    ansible-playbook -i hosts.example.ini development-toolchain-verify.yml --syntax-check
    {{tf}} fmt -check
    {{tf}} validate
    {{tf}} test

plan:
    {{tf}} plan

provision:
    {{tf}} apply

inventory:
    umask 077; {{tf}} output -raw inventory > inventory.generated.ini

factory-inventory:
    python3 scripts/factory.py --write

factory-inventory-target selection:
    python3 scripts/factory.py --select {{quote(selection)}} --write

preflight:
    python3 scripts/factory.py --preflight --inventory inventory.factory.preflight.yml --write
    python3 scripts/preflight_runner.py --inventory inventory.factory.preflight.yml

preflight-target selection:
    python3 scripts/factory.py --preflight --select {{quote(selection)}} --inventory inventory.factory.preflight.yml --write
    python3 scripts/preflight_runner.py --inventory inventory.factory.preflight.yml --select {{quote(selection)}}

configure selection="":
    python3 scripts/os_factory.py configure {{quote(selection)}}

verify selection="":
    python3 scripts/os_factory.py verify {{quote(selection)}}

private-prepare host:
    python3 scripts/private_access.py prepare {{quote(host)}}

private-configure host:
    python3 scripts/private_access.py configure {{quote(host)}}

private-verify host:
    python3 scripts/private_access.py verify {{quote(host)}}

dev-configure host:
    python3 scripts/development_toolchain.py configure {{quote(host)}}

dev-verify host:
    python3 scripts/development_toolchain.py verify {{quote(host)}}

legacy-configure:
    ansible-playbook -i hosts.ini site.yml

legacy-verify:
    ansible -i hosts.ini all -m setup -a 'filter=ansible_architecture'
    ansible -i hosts.ini all -m command -a 'tailscale status'
    ansible -i hosts.ini sessions -m wait_for -a 'host=127.0.0.1 port=3773 timeout=10'
    ansible -i hosts.ini apps -m wait_for -a 'host=127.0.0.1 port=8000 timeout=10'

skills-add source name:
    python3 scripts/skills.py add {{quote(source)}} {{quote(name)}}

skills-remove name:
    python3 scripts/skills.py remove {{quote(name)}}

skills-update:
    python3 scripts/skills.py update

skills-sync target="both":
    python3 scripts/skills.py sync {{quote(target)}}

doctor:
    python3 -B scripts/doctor.py

version:
    python3 -B scripts/tool_versions.py
