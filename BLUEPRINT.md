# Software Factory v2

**Architecture and decision record · 22 December 2026 · Owner: Mustapha**

The factory should let Mustapha decide what to build, understand how it works and delegate the repetitive parts. Its first proof is a change that progresses from an authorized issue to a reviewed PR while the laptop is offline. Mustapha then requests a preview, merges the change and separately approves deployment. The second proof is that he can explain and recover the system that delivered it.

[Implementation plan](ROADMAP.md) · [Learning exercises](LEARNING.md) · [Provisioning](SETUP.md) · [Operations](RUNBOOK.md)

## How a change travels

```text
 Owner on laptop or phone
    |-- Interactive work --> Local T3 Code and checkout
    |-- Delegate ---------> Cloud T3 on Oracle VM 1 <--- signed GitHub events
    |                             |
    |                       short-lived branch
    |                             v
    |                       GitHub pull request
    |                       |                 |
    |                  InstaBox CI      independent AI review
    |                       |                 |
    |                       +-- repair and recheck
    |
    |-- Request preview --> Coolify on Oracle VM 2 --> temporary URL
    |-- Review and merge -> main
    |-- Approve release --> Coolify builds approved SHA --> persistent HTTPS app
                                                          |
                                  PostHog and Grafana Cloud (M4)
```

The arrows describe authority and workflow. The owner manages both VMs privately over Tailscale. Git carries code between machines. Public app domains terminate on the Coolify host. The cloud coding account has no deployment credentials. A signed event authenticates its source, but each task must still verify the actor, repository, authorization and current revision.

## Decision register

The numbers follow the interview. Later answers resolve earlier proposals. Each row gives the agreed direction and the milestone where it first matters.

### Work and automation

| ID | Decision | First milestone |
|---|---|---|
| 01 | **T3-first hybrid.** Use T3 for interactive work and direct delegation. Keep deferred tasks in GitHub Issues for asynchronous authorization. | M1 |
| 02 | **Bounded autonomy.** Agents may implement, push, open PRs, commission independent reviews and repair CI within an agreed bound. Escalate ambiguity or exhaustion. Only Mustapha merges and approves deployments. | M2 |
| 03 | **Laptop-first development.** Keep interactive work local. Run delegated, long-running and asynchronous work on the session VM. | M1 |
| 04 | **Reproducible development.** Use Ansible for hosts, mise for runtimes, Docker Compose for supporting services, Just for commands and AGENTS.md for project guidance. | M1 |
| 05 | **Isolation by sensitivity.** Use native T3 workflows and worktrees by default. They share host access. Separate Linux users or dedicated VMs are options for stricter client requirements. Defer sensitive work if adequate isolation is unavailable. | M1 |
| 06 | **Initial automations.** Start with issue delegation, independent PR review and CI repair. Add read-only application error investigation during the personal pilot. External integrations follow actual need. | M2, M4 |
| 07 | **Observability.** Use PostHog for product behavior and errors, OpenTelemetry for instrumentation and Grafana Cloud for operational telemetry. Sample and redact before export. | M4 |
| 08 | **Direct integrations.** Use native T3 webhook filters and comparisons, existing CLIs and scoped MCP connections. Keep custom gateways, schedulers and n8n out of the initial design. | M2 |
| 09 | **Model selection.** Use OpenCode with free models for routine work and Codex or Claude for demanding tasks and independent reviews. Prefer a different reviewer family. Use existing entitlements and never enable automatic paid fallback. | M1 |

### Infrastructure and operations

| ID | Decision | First milestone |
|---|---|---|
| 10 | **Two Oracle Free Tier VMs.** Dedicate one to T3 and one to Coolify builds, apps and demos. Run CI builds and Playwright on ephemeral InstaBox runners. Verify actual free capacity before committing. | M0 |
| 11 | **On-demand previews.** Use Coolify on the demo VM. Share a preview-only pool with separate PostgreSQL databases, Redis namespaces and Kafka topics and consumer groups as needed. Use synthetic data and keep persistent deployments separate. Fly.io is retired. | M3 |
| 12 | **Infrastructure as code.** OpenTofu provisions Oracle resources, Ansible configures Ubuntu and Just exposes commands. Choose ARM64 or AMD64 independently per host. Treat architecture changes as migrations. Introduce Coolify API automation only when justified. | M0 |
| 13 | **Secrets.** Use SOPS with age for infrastructure secrets. Back up the age private key in the password manager. Keep runtime secrets in scoped platform stores and protect state separately. | M0 |
| 14 | **Recovery.** Combine native Coolify database backups, encrypted Restic backups to Cloudflare R2 and Oracle volume backups before major changes. Protect valuable data immediately and automate recovery checks in M5. | M3, M5 |
| 15 | **Strict cost boundary.** Recurring and one-off non-AI expenditure must remain $0. Only frontier inference is exempt. Reuse existing domains or free endpoints. Check commercial eligibility, included usage and overage behavior. | M0 |
| 16 | **Quota response.** Warn and request manual intervention. Avoid enabling a billable path that cannot be controlled. Defer automatic switching between free alternatives. | M0 |
| 17 | **Mobile access.** T3 Code Mobile for sessions, GitHub Mobile for issues and PRs, Grafana Cloud and PostHog for alerts. Slack and Telegram are outside the initial rollout. | M1, M4 |

### Engineering practice

| ID | Decision | First milestone |
|---|---|---|
| 18 | **One factory repository.** Centralize infrastructure, shared workflows, skills, templates and operational guidance. Each application has its own repository. | M0 |
| 19 | **Base first.** Start with a stack-agnostic template. Extract opinionated templates only from proven application setups. | M2, M6 |
| 20 | **Knowledge.** Use native T3 thread references and delegation. Keep work records in GitHub and durable decisions in repository ADRs. No dedicated memory service or handoff skill. | M0 |
| 21 | **Adaptive specifications.** Match preparation to uncertainty and impact. Use existing interview, design and planning skills as available. Move from direct instructions to tested specifications and ADRs as needed. | M1 |
| 22 | **Skill management.** Use T3 for discovery, invocation and configuration. Retain existing third-party installers. Synchronize factory-owned files with Ansible and Just. | M1 |
| 23 | **Phased adoption.** M0–M3 prove the MVP. Use a personal application for observability, recovery and ongoing refinement in M4–M6. | M0 |
| 24 | **Permanent reference repository.** Maintain a small full-stack app with synthetic fixtures for integration checks and regression exercises before the personal pilot. | M2 |
| 25 | **Missing-person board.** Exercise two photo-submission journeys. Proposed components include PostgreSQL with pgvector, private R2, lightweight local models and Docker on Coolify. Keep this a fictional test fixture. Backend, models and real-world disclosure policy remain undecided. | M2 |
| 26 | **Native concurrency.** Leave parallel development to T3 within and across repositories. Add no factory scheduler, session cap or one-writer rule. | M1 |
| 27 | **PR-based trunk development.** Use small branches from main and ephemeral T3 worktrees. Integrate through PRs directly into main. Retire worktrees safely after merge or abandonment. | M2 |
| 28 | **Maintenance by exception.** Use provider-managed maintenance, native automatic updates and Dependabot PRs. Investigate failures and coordinate disruptive changes. | M0 onward |
| 29 | **Learn through implementation.** Mustapha leads cloud architecture, networking and engineering decisions. Pair on initial OpenTofu and Ansible work. Delegate repetitive implementation, fixtures and documentation. | M0 onward |
| 30 | **Balance delivery and learning.** Judge both the engineering effort saved and the owner's ability to explain, change and recover the system. Retain ownership of technical decisions. | Every milestone |

## Boundaries to validate

| Question | Evidence required | If the check fails |
|---|---|---|
| Can this run for $0 outside frontier AI? | Account-level eligibility and spending controls for both hosts, runners, webhook ingress, DNS, storage and telemetry | Keep the affected path disabled. Record the gap and ask the owner before changing the design. |
| Can both VMs handle the workload? | One representative cloud task and one app build with memory, disk and responsiveness observed | Revisit the placement or workload. Do not silently buy capacity or impose T3 limits. |
| Can a webhook safely authorize work? | A known owner action succeeds. Invalid, replayed, stale and unauthorized deliveries cause no extra writes. | Keep direct T3 delegation available. Mark the webhook criterion incomplete. |
| Can repairs stop reliably? | A deliberately persistent failure reaches a finite bound and requests help. | Use supervised retries. Three attempts remains a proposal. |
| Can tests exercise the release? | Record PR head, tested merge revision, preview commit and final release SHA separately. Check any changed revision before release. | Rerun checks against the correct revision. Passing CI never authorizes release. |

## How to judge success

At each milestone, keep one short note in the existing issue. Link the PR, checks and recovery evidence. Answer four questions.

1. **Delivery:** What repetitive action did the agent take over? Where did the owner still need to intervene?
2. **Understanding:** What can Mustapha now predict, change or troubleshoot independently? Demonstrate one example.
3. **Control:** Were reviews, approvals, spending limits and data boundaries respected? Record any exception.
4. **Next change:** Which recurring friction warrants an improvement? If none recurred, leave the workflow alone.

Use the first reference run as the baseline. Compare it with a similar personal-project change at M6 using elapsed time, owner effort, rework and a concrete troubleshooting exercise. No new dashboard is required. A faster run that bypasses approval, creates non-AI charges or leaves the owner unable to recover the system fails the agreed operating model.
