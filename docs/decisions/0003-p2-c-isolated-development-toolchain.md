# P2-C isolated development toolchain

## Status

Accepted for the opt-in P2-C implementation.

## Context

P2-A remains the general OS configure and verify path. P2-B owns the one-host transition to pinned, private SSH and the bootstrap denial check. The development toolchain needs privileged package and account setup, but its everyday tools and container daemon must run under an account that cannot use sudo or the rootful Docker socket. Existing projects and account state must remain protected.

## Decision

Expose P2-C as separate `dev-configure HOST` and read-only `dev-verify HOST` commands. Require one development host, successful P2-A preflight over the configured private route, successful P2-B verification, and observed TCP refusal on every configured bootstrap route before P2-C work begins. Do not modify P2-A or P2-B commands or roles.

Create or accept a locked `t3` account with no sudo policy and no sudo or docker group membership. Create `~/projects` only when absent, and refuse unsafe existing ownership or permissions. Install user tools under that account, pin Node LTS, Just, and mise, and configure systemd linger plus user-manager PATH.

Run Docker rootless. Install its CLI and rootless extras with the official repository, but do not install the rootful daemon package or its units. Download the repository-authenticated engine and containerd packages and extract only required executables. Use Ubuntu's packaged rootlesskit AppArmor policy without weakening the host user-namespace restriction. Preserve existing subordinate-ID ranges; allocate a new non-overlapping 65,536-ID range only when needed.

## Consequences

P2-C cannot prove AppArmor behavior, rootless networking, Compose health, or post-reboot user-manager persistence from synthetic checks. A disposable Ubuntu 24.04 smoke test remains required before relying on the workflow for a real development host. Hosts with rootful Docker, conflicting `t3` state, unsafe project ownership, or custom mise settings need owner-managed cleanup or reconciliation before P2-C can proceed.
