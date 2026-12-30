# M1.5 — Reproducible development infrastructure

**Planned** · [Issue #11](https://github.com/mustapha-aminu-abubakar/software-factory-v2/issues/11) · [Roadmap](https://github.com/mustapha-aminu-abubakar/software-factory-v2/blob/main/ROADMAP.md)

Configure one or more Ubuntu development servers from the first release. A single server remains the quick start. Additional servers use the same inventory and setup workflow. Support AMD64 and ARM64 on existing VPSs before adding optional cloud provisioning.

## Development server selection

The owner chooses a named T3 environment when assigning each task. **Task assignment stays manual.** Automatic scheduling, load balancing and moving tasks between hosts are deferred. Selecting several machines for setup never distributes coding tasks.

- Give each development server a stable inventory alias and a unique T3 environment name. Keep application hosts separate. An apps-only setup requires no development server.
- Apply shared defaults with per-host overrides for SSH, architecture, tool versions, providers and approved repositories. Keep sign-ins, age identities, worktrees, session history and health results separate per host.
- Support all development servers, one alias or a subset. Resolve and display targets before changes. Reject empty, unknown, duplicate or wrong-role selections without changing any machine. With multiple servers, require an explicit selection or an explicit all-hosts choice for changes. Keep the one-server command unchanged.
- Report ready, pending, failed and skipped checks by host. Continue independent work on other selected hosts after a host-specific failure. Never report overall success while a required check is failed or pending. Retry a single host without disturbing healthy peers.

## Ideal installation experience

These commands describe the target workflow. They are not yet implemented in full.

```sh
cp factory.example.yml factory.yml
# Set one SSH alias per host, roles, repositories and provider preferences.
./bootstrap.sh
just setup
```

```mermaid
flowchart TD
    A["Configure factory.yml and run bootstrap.sh"] --> V["Validate inventory and confirm targets"]
    V --> B{"For each selected host: existing VPS?"}
    B -->|Yes| C["Use the supplied SSH connection"]
    B -->|No| D["Review OpenTofu plan and estimated cost"]
    D -->|Owner approves| E["Provision VM and run cloud-init"]
    E --> C
    C --> F["just setup: validate host and inventory"]
    F --> G["Enroll Tailscale and test fresh private SSH"]
    G --> H{"Private admin login works?"}
    H -->|No| I["Keep bootstrap SSH open and report how to recover"]
    I -->|Fix and rerun| F
    H -->|Yes| J["Switch SSH alias and close public SSH"]
    J --> K{"Selected host role"}
    K -->|Sessions| L["Create t3 user and install rootless Docker and tools"]
    L --> M["Start T3 and install selected AI providers"]
    M --> N["Configure scoped GitHub access, projects and skills"]
    K -->|Apps| O["Configure Coolify on its separate host"]
    N --> P{"Required approvals pending?"}
    O --> P
    P -->|Yes| Q["Show sign-in links or defer in unattended mode"]
    Q -->|just auth| R["Verify selected hosts and providers"]
    P -->|No| R
    R --> S["Report passed, skipped, pending and failed checks"]
    S -->|All required checks pass| T["Factory ready"]
    S -->|Repair and rerun| F
```

Run the shared steps once per selected host. For mixed roles, verify each selected development server and the separate application host before declaring success. Request enrollment or repository authorization when first needed. Unattended runs should finish independent work and report blocked steps without claiming readiness.

## Execution plan

Complete P1–P5 on both single-server and multi-server inventories before starting P6. Deliver each phase through a reviewable PR with verification evidence.

### P1 — Configuration and bootstrap

- [ ] Add `factory.example.yml`, validate the private `factory.yml`, and generate inventory. Support SSH aliases, users, ports, key paths, bootstrap and private addresses, optional providers and approved repositories.
- [ ] Support one or more sessions hosts, an apps-only setup or both roles on separate machines. Replace the exact two-host assumption with distinct machine identity checks across the inventory. Check host identity, architecture, supported Ubuntu release, resources, SSH and administrator access before changes.
- [ ] Add `bootstrap.sh` for controller prerequisites and `versions.yml` for tested versions and integrity checks. Require OpenTofu only for cloud provisioning. Ignore local configuration, credentials, inventories and state.

### P2 — Secure hosts and install tools

- [ ] Split `site.yml` into reusable Ansible roles. Install OS prerequisites and security updates. Enforce key-based SSH, disable root login and restrict bootstrap SSH to the administrator.
- [ ] Install and enroll Tailscale. Verify the host key and a fresh private administrator session before switching the SSH alias and removing public SSH. Retest both routes. Preserve recovery access on failure.
- [ ] Create a locked, unprivileged `t3` account with a private project directory and systemd lingering. Install Git, mise, Node.js LTS, Just, Ansible, build dependencies, rootless Docker, Compose and Buildx. Verify startup without an interactive login.
- [ ] Keep Coolify, its credentials and deployment privileges on the separate application host. Verify private administration and intended public application ports.

### P3 — T3 and coding agents

- [ ] Migrate the legacy `t3.service` to T3's native user service without launching duplicate servers. Configure PATH, environment name, loopback binding, automatic restart and T3 Connect.
- [ ] Install enabled Codex, OpenCode and Claude Code CLIs under `t3`. Verify discovery from the service environment. Merge settings and preserve existing sessions and credentials.
- [ ] Guide T3 Connect and ChatGPT device approvals separately for each named server. Never copy a login session between servers. Support Claude Code installed but signed out. Configure anonymous OpenCode with sharing disabled, verified free primary and secondary models, and no paid fallback. Report missing free models explicitly.

### P4 — Access, projects and skills

- [ ] Install GitHub CLI, SOPS, age and the GitHub App helper. Restore encrypted credentials from an independent backup, keep the age identity outside Git and document rotation and shared-account risks.
- [ ] Use short-lived, repository-scoped App tokens for feature branches and draft PRs. Preserve owner-only merges and deployment approvals. Never log secrets or place them in cloud-init, state or agent prompts.
- [ ] Clone approved repositories and register each once in T3. Preserve dirty worktrees, branches and project settings.
- [ ] Integrate verified lockfile-only dependency caching from [PR #15](https://github.com/mustapha-aminu-abubakar/software-factory-v2/pull/15) into setup. Resolve a single reviewed lockfile and custom skill set on the controller. Sync it to selected development servers only, preserving personal skills and project skill precedence. Preview conflicts and verify hashes and T3 discovery on each target. Exclude application hosts.

### P5 — Verification and recovery

- [ ] Add CI for configuration validation, Ansible syntax and lint, ShellCheck, OpenTofu validation and mock tests, secret scanning, version pins and skill regressions.
- [ ] Test fresh installs, repeated runs, interrupted setup, missing optional providers, authentication preservation and reboot recovery on both architectures. Confirm a second run makes no unnecessary changes.
- [ ] Verify private SSH, blocked public SSH, Docker Compose, T3 service recovery, mobile Connect access with the laptop offline, provider smoke tests and GitHub permission boundaries. Use synthetic data and report skipped or deferred checks.
- [ ] Rebuild without access to the previous VM. Update README, SETUP, RUNBOOK, BLUEPRINT and ROADMAP with quick start, troubleshooting, upgrades and recovery.

### P5 acceptance scenarios

| Scenario | Evidence required |
| --- | --- |
| One development server | Existing quick start works without a selector. Setup, sign-in, verification, reboot and repeat run pass without unexplained drift. |
| Two development servers and a separate app host | Both named T3 environments are available with independent provider settings and project lists. The owner can manually start a task on either server. The other server starts no task. |
| Select only server B | Configure, authenticate, sync skills and check B. Server A and the app host retain their configuration, credentials and running sessions. |
| Select all development servers | Both report the same managed skill hashes and successful discovery. Personal skills survive. The application host receives no development skills. |
| Server B offline or awaiting sign-in | A completes its checks. The report identifies B and the recovery step. Retry B alone without reauthenticating A. |
| Invalid selection or duplicate machine identity | Fail before any host changes. Never silently expand the selection to every host. |

### P6 — Optional cloud provisioning

- [ ] Retain Oracle support and add Azure OpenTofu modules with one stable inventory entry per server, CPU architecture detection and optional host roles. Adding a server must not replace existing machines.
- [ ] Share a minimal cloud-init template for initial SSH, Python and bootstrap readiness. Keep software installation in Ansible so existing VPSs follow the same path.
- [ ] Require owner review of cost, ingress and resource replacements before applying. Close cloud-level bootstrap SSH after private verification. Document encrypted state backup and recovery.

## Command contract

The planned inventory selector applies to setup, configuration, authentication, verification and upgrades. Keep `just doctor` local and aggregate its results per selected server during verification. Keep the four skill commands. For `skills-sync`, apply server selection to the factory portion only. Preserve the existing laptop-only target and single-server defaults. Exact selector syntax is a P1 decision.

| Command | Outcome |
| --- | --- |
| `./bootstrap.sh` | Prepare the controller and report missing prerequisites. |
| `just setup` | Run guided setup or resume safely from the current state. |
| `just configure` | Reconcile host configuration without replacing working credentials. |
| `just auth` | Complete outstanding identity approvals. |
| `just verify` | Run acceptance checks and report status per component. |
| `just doctor` | Diagnose configuration drift and suggest recovery steps. |
| `just upgrade` | Apply reviewed version changes. |

Preserve the existing OpenTofu commands and all four skill recipes, `skills-add`, `skills-remove`, `skills-update` and `skills-sync`.

## Definition of done

A new user can set up one server, then add another without reinstalling the first or manually installing packages. All P5 scenarios pass and task assignment remains manual. Required checks pass after setup, a second run and a reboot. Only explicit identity, cost and access approvals require interaction. No setup step merges code, deploys an application or silently enables paid services.
