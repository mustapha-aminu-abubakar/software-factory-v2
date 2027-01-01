# P2-C isolated development toolchain

## Status

Accepted for the P2-C implementation.

## Context

P2-A remains the general OS configure and verify path. P2-B owns the one-host transition to pinned, private SSH and the bootstrap denial check. The development toolchain needs privileged package and account setup, but its everyday tools and container daemon must run under an account that cannot use sudo or the rootful Docker socket. Existing projects and account state must remain protected.

## Decision

Extend the existing `just configure HOST` and read-only `just verify HOST` workflows through `os-configure.yml` and `os-verify.yml`. The existing runner must pass its P2-A preflight first, and its normal inventory route selection uses `ssh.private_address` when configured. Complete P2-B separately before using P2-C. Do not change the `private-*` commands, playbooks, or roles.

Create or accept a locked `t3` account with no sudo policy and no sudo or docker group membership. Create `~/projects` only when absent, and refuse unsafe existing ownership or permissions. Install user tools under that account, pin Node LTS, Just, and mise, and configure systemd linger plus user-manager PATH.

Run Docker rootless. Install its CLI and rootless extras with the official repository, but do not install the rootful daemon package or its units. Download the version-pinned static engine archive, verify its published SHA-256 sidecar, and copy only required executables. Use Ubuntu's packaged rootlesskit AppArmor policy without weakening the host user-namespace restriction. Preserve existing subordinate-ID ranges; allocate a new non-overlapping 65,536-ID range only when needed. Configure both persistent `environment.d` and the running user manager with the local tool PATH and per-user Docker socket, then verify health in a transient non-login `systemd-run --user` unit.

## Consequences

P2-C cannot prove AppArmor behavior, rootless networking, Compose health, or post-reboot user-manager persistence from synthetic checks. A disposable Ubuntu 24.04 smoke test remains required before relying on the workflow for a real development host. Hosts with rootful Docker, conflicting `t3` state, unsafe project ownership, or custom mise settings need owner-managed cleanup or reconciliation before P2-C can proceed.
