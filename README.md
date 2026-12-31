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

## Tool versions

Run `just version` on a laptop or development host to see the installed versions of Git, mise, Just, Docker, Docker Compose, Node.js, Codex, Claude Code and OpenCode. Missing tools are reported as `Not installed`; an installed command that cannot report a version is shown as `Unavailable`. The command is read-only and works offline.

```text
Software Factory — Tool Versions

Git              2.43.0
mise             2026.12.21
Just             1.60.0
Docker           29.1.3
Docker Compose   2.40.3
Node.js          24.12.0
Codex            0.180.0
Claude Code      Not installed
OpenCode         1.19.6
```

## Existing development servers

Copy `factory.example.yml` to the ignored `factory.yml`, then set its SSH aliases and repository list. Bootstrap checks for `factory.yml` before any installation. If controller prerequisites are missing on Ubuntu 24.04, `./bootstrap.sh [SERVER[,SERVER]|all]` runs `apt-get update` and installs only the missing packages from `python3`, `python3-yaml` and `ansible-core` with `--no-install-recommends`. Package steps require root or noninteractive sudo; unsupported systems and missing privileges fail with a clear message. When prerequisites are present, apt is skipped. Bootstrap then accepts only an exact laptop or Azure controller version profile in `versions.yml`, verifies SHA-256 digests, validates the file and creates `inventory.factory.yml` with mode `0600`. It does not contact a host. Add shared, development and application defaults plus per-server overrides as needed; a server can omit `ssh` when its role defaults provide a complete SSH target. Development defaults do not flow to application hosts.

`just factory-inventory` omits a selector; `just factory-inventory-target dev-b` previews and writes only `dev-b`, and `just factory-inventory-target all` selects every development host. With more than one development server, a selection is required. `just preflight-target dev-b` writes a separate ignored `inventory.factory.preflight.yml` for cross-role identity checks, leaving the selected factory inventory untouched. It then verifies root or passwordless sudo plus OS, architecture and resources for `dev-b`. It prints sanitized host results and suppresses raw SSH and fact failures. The existing OpenTofu `just inventory` recipe and `inventory.generated.ini` remain unchanged.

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

## Factory skill selection

| Skill | When to use it |
| --- | --- |
| `grill-me` | Request a design interview before committing to a plan. Keep its `grilling` dependency installed alongside it. |
| `archify` | Explain architecture or a workflow with a diagram when it helps a decision. |
| `archify-pr` | Request a visual walkthrough of a diff. Use the companion `archify` renderer. |
| `leaving-pr-comments` | Attribute authorized GitHub comments and check for private information before posting. |
| `independent-review` | Have a separate reviewer check the current PR revision against acceptance criteria. |

The interview skills come from [mattpocock/skills](https://github.com/mattpocock/skills)
under the [MIT license](third-party/mattpocock-skills-LICENSE). Both diagram skills
come from [tt-a1i/archify](https://github.com/tt-a1i/archify) with notices in their
installed directories. Use Node.js 18 or newer for diagram rendering. The two review and
comment skills are maintained in `agents/skills/`.

## Skill synchronization

The four commands below manage only factory skills defined in
`software-factory-v2`. They leave application repositories untouched.
Each application owns its project-specific skills and documents when and
how to combine them with factory skills in its own
[AGENTS.md](templates/applications/base/AGENTS.md#using-skills). When names match, the
project skill takes precedence automatically, without a clarification prompt.

Add custom factory skills under
`agents/skills/<name>/SKILL.md`. Use the directory name as the skill name.
For third-party dependencies, use GitHub owner/repository sources with the
pinned skills.sh CLI. Install Just, Python 3, Git and Ansible Core on the
controller. Node.js and npx are needed for add and update.

| Command | Effect |
| --- | --- |
| `just skills-add mattpocock/skills grill-me` | Example for a fresh collection. Both this skill and its dependency are already pinned. |
| `just skills-remove grill-me` | Remove one dependency from the project. Delete a custom directory in Git to retire a custom skill. |
| `just skills-update` | Resolve all dependencies with skills.sh, cache verified files and replace the lock only after all succeed. |
| `just skills-sync [target]` | Omit the target for both. Use `laptop` for the current user or `factory` for the Oracle sessions account only. |

Commit only `skills-lock.json` for third-party dependency changes. Review each
source, commit, skill path, license and content hash. Inspect the pinned code
before syncing. Keep custom skills in Git. Never import personal skills.
The add and update commands use a temporary project and populate the
controller cache. Removing a dependency drops its pin and leaves the cache
available for other checkouts. Sync handles retirement on the selected accounts.

The cache lives under `$XDG_CACHE_HOME/software-factory-v2/skills`, defaulting
to `~/.cache/software-factory-v2/skills`. On a cache miss, sync needs GitHub
access to fetch the exact commit. It checks the skills.sh folder hash before
caching and again on every reuse. A warm cache supports offline dependency
resolution. Remote distribution still needs SSH. A mismatch stops sync before
distribution. Inspect the affected cache entry and move it aside before
retrying online. Clearing this cache never removes installed skills.

Run sync from a trusted checkout after owner authorization. For Oracle,
configure one host under `[sessions]` in ignored `hosts.ini` with SSH and
passwordless sudo to t3. The apps group is excluded. Laptop-only sync
ignores hosts.ini. Ansible previews every selected account before applying
changes automatically, skips identical content and verifies changes.
A failure during application can leave one target ahead. Fix the cause and rerun.

Each account stores managed hashes in `~/.agents/.software-factory-v2/managed.json`.
Sync only touches named directories in `~/.agents/skills`. It preserves identical
untracked copies without claiming ownership. A different personal copy,
symlink or modified managed directory blocks sync. Inspect the conflict,
back up local work and move the conflicting directory outside discovery
before retrying. This also applies to copies from the previous playbook.
Previous managed versions are moved into private `previous-*` directories
beside the ledger. Review those backups manually before discarding them.
Verify discovery in a fresh T3 session.

Run `python3 -m unittest discover -s tests` for regression checks.

## Environment diagnostics

Run `just doctor` from the checkout with Python 3.11 or newer. This read-only
check reports versions and suggested fixes without installing software,
syncing skills, launching an agent or requesting inference.

- Required tools include Git, mise, Just, Ansible, Docker with a reachable
  daemon and Compose, and the T3 CLI. If Docker is installed but unavailable,
  check your daemon and current Docker context.
- T3 must serve its web interface at `http://127.0.0.1:3773` or the loopback
  origin in `T3_SERVER_URL`. Check the service and port if detection fails.
  The probe looks for the T3 Code page title. It does not verify mobile access.
- Codex, OpenCode and Claude Code are individually optional. At least one
  provider must be available. An accessible OpenCode credential listing permits
  free use without a login. This is a prerequisite check only. It cannot prove
  model availability, provider configuration inside T3 or remaining quota.
- A Git checkout with a GitHub origin and authenticated metadata access is
  required. Check `factory-app verify` when the helper is installed. A failed
  App check never falls back to personal credentials. Otherwise check your
  laptop GitHub CLI login. Network failures can also block this check.
- The lockfile and installed factory skills must match. Inspect local changes
  before authorizing a sync. The diagnostic never downloads dependencies.

A required failure (`FAIL`) returns exit code 1. Otherwise the command returns
0. `PASS` means success, `WARN` flags conditions such as local edits,
`OPTIONAL` marks an optional provider or missing upstream, and `SKIP` marks
a check that could not run. Probe output is summarized without printing
credentials or raw errors. No elevated privileges are needed.
