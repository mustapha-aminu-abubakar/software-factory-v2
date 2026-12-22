# Software factory v2

Open the [interactive factory overview](docs/diagrams/index.html) or the [network access map](docs/diagrams/access.html). For offline viewing, extract the repository and open `docs/diagrams/index.html` in your browser. Keep all seven HTML files together.

Start with the [blueprint and all 30 decisions](BLUEPRINT.md), then follow the [implementation plan and MVP acceptance test](ROADMAP.md).

Run one supervised change from a GitHub issue to a client demo while the laptop can go offline during implementation. T3 Code owns sessions, delegation, models, usage views and triggers. GitHub owns the work record. No factory daemon, custom scheduler, webhook receiver or dashboard is required.

| Location | Responsibilities | Access |
|---|---|---|
| Laptop | Plan in T3, delegate, review PRs, manage releases with Coolify CLI | Owner credentials stay here |
| Oracle Free Tier session VM | Persistent T3 service, provider CLIs, working copies and worktrees | Private via Tailscale, no deployment credentials |
| GitHub Actions + InstaBox | Build PR merge revision, run integration and Playwright tests | Disposable runner, synthetic data, read-only checkout |
| Oracle Free Tier application VM | Coolify rebuilds approved source for on-demand previews, persistent client demos and hosted apps | Public app domains, private administration |

## Capacity check before provisioning

Check the home region, existing allocations and the actual tenancy entitlement. [Oracle](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) lists 2 A1 OCPUs, 12 GB RAM and 200 GB combined boot and block storage across the tenancy. [Coolify](https://coolify.io/docs/start-with-self-hosted) specifies two cores minimum. A 1+1 A1 split falls short. Reserve both cores for Coolify if using the published allowance. Test a free E2.1.Micro with one provider and one small repo before relying on it for T3. Its 1 GB RAM makes concurrent work and local databases risky. If that fails, revisit the session host before provisioning. Verify ARM64 image builds and serialize Coolify builds.

## Delivery agreement

T3 manages concurrent development across and within repositories. Use its native session and worktree controls. The factory adds no scheduler, queue or session limits.

1. Work interactively on the laptop. Delegate explicitly in T3 or authorize a GitHub issue via a signed, filtered webhook. Verify sender authority and current issue state. Use PR-based trunk development across the factory and applications. Start each small change from current main in a short-lived branch and ephemeral T3 worktree. Target main directly with the PR. After merge or explicit abandonment, check for unsaved work before retiring the worktree through T3. Worktrees share credentials and host files. Use separate users or VMs for confidential work.
2. Standardize development with mise, Just and Docker Compose. Use OpenCode free models for routine work and subscription-backed Codex or Claude for harder tasks. Pause on quota exhaustion. Commission a different model family for review.
3. Require CI on the latest revision. Permit bounded repairs on approved branches only. Three attempts is a proposed ceiling. Keep retries manual until duplicate events, stale revisions and loops are controlled.
4. Only the owner merges and approves deployments. On explicit request, deploy a passing commit to a temporary Coolify resource on the same Oracle VM as client demos. Share supporting services among previews only. Follow the [preview runbook](RUNBOOK.md#on-demand-previews) for data isolation and cleanup.
5. For client demos, approve the final revision separately and rebuild in Coolify. Keep public application domains on Oracle. Smoke-test HTTPS and rehearse rollback.

Use direct T3 integrations for delegation, review, repair and read-only incident investigation. Correlate PostHog errors with OpenTelemetry traces and logs in Grafana Cloud. Sample noisy data and monitor ingestion costs. Confirm each sender's verification requirements before enabling webhooks.

## Implementation status

Start with [OpenTofu and just](SETUP.md). Follow the [runbook](RUNBOOK.md) in the separate factory-reference application first. Keep the repository for repeat tests and reset its synthetic data between runs. The Ansible bootstrap targets two existing Ubuntu machines. It installs Tailscale, T3 and Coolify. Credentials, project tooling, integrations, telemetry and preview automation remain setup work. The CI template assumes npm and Playwright. Validate laptop disconnect, failed CI, preview cleanup and rollback before migrating real projects.

## Mobile operations

Use T3 Code Mobile for cloud sessions, delegation and clarification. Use GitHub Mobile for the durable issue and PR record, review requests, CI results and owner merges. Grafana Cloud handles infrastructure and service alerts. PostHog handles application errors and user impact. Keep the original alert linked to any investigation. The owner still approves every deployment.

Before unattended use, disconnect the laptop, confirm mobile access to a cloud thread, receive a test PR review request and trigger one synthetic alert per monitoring service. Verify delivery on the phone. Keep provider alerts independent of agent availability. Mobile access and alert destinations require setup and testing.

## Operating constraints

- Target $0 infrastructure spend. Only frontier AI tokens are exempt. Check eligibility and overage controls before enabling services. If charges cannot be prevented, leave the integration disabled. Use native warnings and manual intervention first. Defer automatic fallback.
- Plan for SOPS with age for infrastructure secrets. Back up the private key in the owner's password manager. Keep plaintext secrets and OpenTofu state outside Git.
- Plan encrypted Restic backups to Cloudflare R2, native Coolify database backups and Oracle volume backups before significant changes. Check available free capacity first. Exclude disposable previews and test restores.

These operational policies are documented here. The bootstrap does not configure alerts, spending controls, encryption or backups.

## Repository boundaries

This repository owns the shared engineering tools. Each application has its own source, issue tracker, release history and runtime configuration.

- infrastructure/oracle, site.yml and justfile provision and configure the hosts.
- agents/skills contains portable review instructions. automations/t3 contains prompts for manual setup.
- .github/workflows/application-ci.yml defines shared npm and Playwright checks. See [CI setup](RUNBOOK.md#ci-and-deployment) before copying templates/ci.yml into an application.
- templates/applications/base contains starter instructions. Copy them into a new application and fill in its commands and boundaries. Keep project-specific edits there.

The workflow caller is a sample. It requires a published factory revision. No template or skill is installed automatically.

## Application templates

Start with [the stack-agnostic base](templates/applications/base/README.md). Copy its README.md, AGENTS.md and docs/ (including the ADR and specification templates) into a new application repository. For existing applications, merge relevant guidance by hand to preserve local instructions. The npm and Playwright workflow is optional and lives outside the base.

When a real application yields a repeatable setup, extract a sibling template with its tested commands, CI and deployment configuration. Remove application-specific data, business logic and credentials. Verify a clean checkout before recommending it for reuse. Keep stack-specific requirements out of the base.

## Knowledge and handoffs

Use native T3 thread references and delegation for working context. Keep durable information in GitHub and repository documentation. See [ADR-0001](docs/decisions/0001-knowledge-and-handoffs.md).

For a consequential choice, copy the [ADR template](templates/applications/base/docs/decisions/template.md) to docs/decisions/NNNN-short-title.md in the affected repository. Use the next available number. Start as Proposed and record acceptance when the decision owner agrees. If the choice changes, link a new ADR and mark the old one Superseded. Preserve the original rationale.

## Adaptive development

Use the [application guidance](templates/applications/base/AGENTS.md#adaptive-specification-driven-development) to select the level of planning. The [specification template](templates/applications/base/docs/specs/template.md) is optional.

Reuse skills available on the executing machine. For unclear requirements, use grill-me if its grilling dependency is available, otherwise ask focused questions in T3. For design, use archify when a diagram clarifies dependencies. Use an installed planning or decomposition skill if available. Otherwise outline the plan in T3 and capture independently assignable work in GitHub Issues. Keep the specification as the shared reference instead of duplicating it in each issue.

## Skill synchronization

T3 handles discovery, invocation and configuration per environment and project. Keep third-party skills in their existing installers. Run those installers under the intended account on each machine with the same reviewed revision where supported. Keep project-specific instructions in the application repo.

For factory-owned skills, edit agents/skills/ here. After configuring hosts.ini and the t3 account, run `just skills-check` to preview changes and `just skills-sync` to copy them to the laptop user and cloud t3 user. Run `just skills-local` to install on the laptop alone. The Coolify VM is excluded.

The default destination is ~/.agents/skills. Confirm the intended agent discovers that directory in T3. Override skills_dir with an absolute inventory host variable for a different path. Matching files are overwritten. Other files, including retired skills, remain in place. Review name collisions before syncing and remove retired skills explicitly. Verify discovery in each T3 environment before delegating.
