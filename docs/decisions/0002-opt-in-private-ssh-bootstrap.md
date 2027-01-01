# ADR-0002 — Make private SSH migration an explicit guarded operation

- Status — Accepted
- Date — 2026-12-31
- Decision owner — Mustapha

## Context

P2-A needs to remain safe for ordinary OS configuration and verification. Moving a development host from bootstrap SSH to Tailscale can strand the owner if SSH settings or firewall rules are wrong. Existing host identity must remain trusted while the route changes.

## Decision

Expose P2-B through separate single-host `private-prepare`, `private-configure`, and read-only `private-verify` commands. Preparation installs or reuses Tailscale and nftables without changing Tailscale enrollment; the owner runs interactive enrollment directly. Require a preexisting console-verified OpenSSH host key under a stable alias, and use that same strict pin for bootstrap and a fresh nonmultiplexed Tailscale connection. Require an explicit non-root key account with passwordless sudo and literal bootstrap and Tailscale addresses.

Arm a server-side timed rollback before changing SSH or firewall access. Use a dedicated SSH drop-in and a separate nftables table so unrelated firewall policy is not rewritten. Disarm rollback only after fresh private SSH, effective sshd policy, and bootstrap-route denial all pass. Keep Tailscale enrollment interactive and owner approved.

## Consequences

P2-A's commands and defaults stay unchanged. P2-B is limited to one development host and TCP 22. Synthetic tests can inspect command ordering and policy but cannot prove real enrollment, connectivity, or console recovery. A disposable Ubuntu integration run remains required.

## When to revisit

Revisit after the owner's disposable guest test or before supporting multiple hosts, other Ubuntu releases, IPv6, or non-22 SSH ports.
