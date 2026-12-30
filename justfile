tf := "tofu -chdir=infrastructure/oracle"

default:
    @just --list

init:
    {{tf}} init

check:
    {{tf}} fmt -check
    {{tf}} validate
    {{tf}} test
    ansible-playbook -i hosts.example.ini site.yml --syntax-check
    ansible-playbook -i hosts.example.ini skills.yml --syntax-check

plan:
    {{tf}} plan

provision:
    {{tf}} apply

inventory:
    umask 077; {{tf}} output -raw inventory > inventory.generated.ini

configure:
    ansible-playbook -i hosts.ini site.yml

verify:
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
