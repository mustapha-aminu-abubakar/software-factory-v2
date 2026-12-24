# Software Factory v2 implementation plan

[Blueprint and 30 decisions](BLUEPRINT.md) · [Setup](SETUP.md) · [Operations](RUNBOOK.md)

[Interactive overview](docs/diagrams/index.html) · [Network access map](docs/diagrams/access.html) · [Access design and failure behavior](BLUEPRINT.md#private-administration-remote-sessions-and-public-traffic)

**Starting point — M0, before live provisioning.** The repository contains working files and proposed operating procedures. No milestone has passed its live acceptance checks. Complete the exit test before moving to the next milestone.

| Workstream | Current evidence | Outstanding proof |
|---|---|---|
| Infrastructure | OpenTofu validation and two mocked architecture plans passed locally. | Account-specific plan, real provisioning, billing and resource capacity. |
| Host configuration | Ansible syntax checked. Skill sync preview, copy and repeat tested locally. | Both hosts, native T3 discovery, remote access and provider authentication. |
| Automation | CI caller, shared npm workflow, review skill, diagnosis prompt and Dependabot configuration exist. | Published repositories, stack-specific CI, signed triggers, autonomy limits and approved release. |
| Reference application | Separate design and acceptance scenarios exist. | Build a minimal application and exercise the scenarios. |
| Operations | Preview isolation, secrets, monitoring and recovery procedures are planned. | Configure each service, verify alerts, restore data and measure outcomes. |

Follow the [hands-on learning guide](LEARNING.md) alongside each milestone. Use the same acceptance evidence for the build and the exercises.

**M0–M3 deliver the MVP.** Prove the complete workflow in the separate, maintained factory-reference repository. Then use one real personal application to guide M4–M6. Milestones describe outcomes. The current OpenTofu and Ansible entry points address both machines together, so initial host setup overlaps M1 and M3.

## MVP acceptance test

Start with a small user-visible change in factory-reference. Use synthetic data and a deliberately failing browser assertion. Record links to the issue, PR, CI run and rollout evidence in the issue. Keep secrets and private session content out of it.

- [ ] With the laptop offline, authorize an issue from GitHub Mobile. Confirm one cloud task starts through the signed T3 Connect webhook. Open that session on the phone and check progress without the laptop SSH tunnel.
- [ ] Return to a draft PR. Confirm a failed test blocked merge, a bounded repair corrected the problem and CI passed on the latest revision.
- [ ] Verify a different model family reviewed the current change. Resolve material findings and rerun affected checks.
- [ ] Request a Coolify preview of the approved revision. Check the feature and confirm the persistent demo is unchanged.
- [ ] Merge personally. Check the resulting release revision, approve deployment separately and verify the live SHA and HTTPS behavior.
- [ ] Remove the preview and its scoped data. Rehearse rollback and confirm the demo remains available. Check that non-AI charges stayed at zero.

## Working agreement for every milestone

Use one GitHub issue per outcome. Mustapha predicts behavior and reviews consequential choices. Agents can draft configuration, repeat proven patterns and prepare test evidence. Record the result, how to reverse it and one lesson learned. Follow the [success review](BLUEPRINT.md#how-to-judge-success) at each exit. If blocked, record the missing evidence and continue independent work.

## M0 — Foundation

**Available:** [setup instructions](SETUP.md), Oracle configuration, mock architecture tests, Ansible bootstrap, Just commands and skill sync.

- [ ] Trace the [two hosts](docs/diagrams/hosts.html) and their access rules. Confirm the account allows Tailscale enrollment, linked T3 Connect sessions and public webhook tasks within the $0 boundary. Plan temporary bootstrap SSH from the owner’s IP only. Keep T3, Coolify admin and database ports private.
- [ ] Start with a read-only inventory of the Oracle home region, unused free capacity, quotas and existing network ranges. Draw the intended public HTTPS path and private administration path. Compare both with the OpenTofu rules before applying anything.
- [ ] Check tenancy capacity, supported shapes and ARM image availability. Verify free eligibility and overage controls for CI, webhook delivery and hosting. Stop and notify the owner if a required service risks billing. No paid fallback.
- [ ] Configure SOPS and age, back up the private key in the password manager and recover an encrypted test value. Keep plaintext and OpenTofu state outside Git. Add a documented state recovery procedure.
- [ ] Run `just init`, `just check` and `just plan`. Inspect ingress, both architectures, storage and resource replacements before provisioning.

**Exit:** A clean checkout passes checks, secrets are recoverable and a reviewed plan fits the actual free allowance.

## M1 — Remote development

- [ ] Provision both hosts per [setup](SETUP.md). Enroll the laptop and VMs in Tailscale. Restrict SSH to authorized owner devices. Follow the [tunnel instructions](RUNBOOK.md#enroll-and-connect) to secure the first Coolify account immediately.
- [ ] Switch Ansible inventory to private addresses. Test fresh SSH connections to both hosts before removing public SSH. Confirm private access still works and that VM 1 cannot administer VM 2. Verify public management ports are unreachable.
- [ ] Confirm the loopback T3 listener through laptop port 13773. Separately link the existing VM 1 environment to T3 Connect under the t3 account. Verify that the linked environment shows the same project and thread as the SSH route. Avoid starting a second independent server.
- [ ] Require device approval. Follow the [remote work diagram](docs/diagrams/work.html). Close the laptop tunnel, disconnect the laptop and reopen the cloud thread on mobile over cellular with the VPN off. Check the active route and confirm progress. Repeat after a host restart. Record only sanitized results.
- [ ] Configure providers, GitHub access, mise, Just and Docker Compose on the session host. Keep deployment credentials on the laptop. Run `just skills-sync` and verify discovery on both targets.
- [ ] Exercise native T3 sessions and worktrees on a representative task. Monitor memory and disk, especially on a small x86 host. Reconnect from mobile with the laptop offline. Verify service recovery after reboot.

**Exit:** A cloud change survives disconnection, can be inspected remotely and reaches a branch without access to deployment secrets.

## M2 — Automated development

- [ ] Set up a read-only T3 Connect webhook URL for a test repository. Keep the URL and signature secret out of the repo, screenshots and logs. Follow the [checks diagram](docs/diagrams/checks.html). Verify delivery with the laptop offline and without opening VM 1 management ports.
- [ ] Simulate an unavailable webhook by pausing the test task. Confirm private T3 access via Tailscale and SSH still works. Reconcile the current GitHub issue before resuming to prevent duplicate work.

- [ ] Establish a green baseline in the separate factory-reference repository. Choose the simplest backend that supports a form, persistence and two fictional submission paths. Build a health check, migration, deterministic fixtures, Docker build and Playwright journey. Stub matching and storage for CI. Use private synthetic data only. Real model selection and public launch are outside factory acceptance.
- [ ] Apply the [base guidance](templates/applications/base/AGENTS.md). Keep the baseline on main. For the first offline change, add an optional case description, verify existing records survive and deliberately exercise a failing browser check on a test branch.
- [ ] Define the owner authorization event and confirm branch protections before granting write access. Use the [webhook pilot](RUNBOOK.md#t3-webhook-pilot) in read-only mode first. A manual substitute does not pass the asynchronous automation check.

- [ ] Verify a small PR targets main directly. After owner merge, retire its temporary worktree in T3 and confirm other active worktrees remain intact.

- [ ] Publish and test the [shared workflow](.github/workflows/application-ci.yml) in factory-reference after adapting it to the chosen stack. Confirm InstaBox eligibility, runner label, isolation and required checks. Adapt test commands for the application.
- [ ] Configure signed, filtered T3 triggers for authorized issues, independent review and CI failures. Reject invalid signatures and unauthorized senders. Replay duplicate and stale events.
- [ ] Demonstrate a finite repair limit and escalation. Three attempts is a proposed starting point. If native controls cannot prevent loops, keep retries manual and record the unmet criterion.

**Exit:** The offline issue-to-PR portion of the MVP test passes. Agents cannot merge or deploy.

## M3 — Application delivery

- [ ] Follow the [release diagram](docs/diagrams/release.html). Run the Coolify CLI through laptop port 18000 over Tailscale and SSH. Close the tunnel to verify that the private CLI route stops working while the public HTTPS app remains available. Reconnect before approving any release.

- [ ] Configure Coolify CLI, existing DNS access, TLS and a persistent test deployment. Disable deployments on push. Back up configuration and any persistent data before changing it.
- [ ] Follow the [preview procedure](RUNBOOK.md#on-demand-previews). Use only the supporting services the app needs. Check resource pressure during builds, isolation and cleanup. Manual operation is sufficient.
- [ ] Complete the entire MVP acceptance test, including rollback. Record failures and remaining manual steps.

**Exit:** All MVP checks pass. Select a personal application with a real backlog and a low-risk first change. Keep client workloads out of the pilot.

## M4–M6 — Improve the factory using the personal application

- [ ] **M4:** Follow the [monitoring and recovery diagram](docs/diagrams/operate.html). Choose a reversible change on a real personal project. Capture the time spent by the owner, collect sanitized error evidence, follow the trace and verify the alert is delivered independently of T3. Keep incident work read-only.
- [ ] **M5:** Inventory irreplaceable data. Measure backup size and available storage before scheduling jobs. Recover infrastructure state, a database and a representative file in isolation. Record recovery time, data age and remaining manual steps. Test notifications before exhaustion.
- [ ] **M6:** Compare owner effort, elapsed time and rework with the reference run. Independently diagnose a network or configuration failure. Turn a repeated pattern into a template or runbook only if the evidence warrants it. Keep manual quota handling until a separate decision authorizes fallback.

| Milestone | Work | Exit evidence |
|---|---|---|
| M4 — Observability | Instrument a real request with OpenTelemetry. Connect Grafana Cloud and PostHog within free limits. Configure read-only T3 investigation. | A synthetic fault produces a phone alert and a diagnosis linked to the correct release without exposing sensitive data. |
| M5 — Recovery and costs | Schedule Coolify database backups, encrypted Restic backups to R2 and Oracle volume backups before significant changes. Verify capacity first. Configure native quota warnings. | Restore into an isolated target, validate data and app behavior, record recovery time and verify a quota warning reaches the owner. |
| M6 — Refinement | Review repeated manual work, agent mistakes, CI failures and usage. Extract tested conventions into the [base template](templates/applications/base/README.md) or a stack-specific sibling. | Reuse an improvement on a second change and document its effect. Defer new tooling until a recurring need is demonstrated. |

Keep owner approval for merges and deployments throughout. Back up valuable data from the first persistent use. Until a restore succeeds, keep the personal pilot recoverable from source and disposable fixtures.
