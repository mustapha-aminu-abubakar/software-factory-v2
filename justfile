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

skills-check:
    ansible-playbook -i hosts.ini skills.yml --check

skills-sync:
    ansible-playbook -i hosts.ini skills.yml

skills-local:
    ansible-playbook -i localhost, -i hosts.example.ini -c local skills.yml --limit localhost
