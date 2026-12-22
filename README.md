# Software factory v2

Run one supervised change from a GitHub issue to a client demo while the laptop can go offline during implementation. T3 Code owns sessions, delegation, models, usage views and triggers. GitHub owns the work record. No factory daemon, custom scheduler, webhook receiver or dashboard is required.

| Location | Responsibilities | Access |
|---|---|---|
| Laptop | Plan in T3, delegate, review PRs, manage releases with Coolify CLI | Owner credentials stay here |
| Oracle Free Tier session VM | Persistent T3 service, provider CLIs, working copies and worktrees | Private via Tailscale, no deployment credentials |
| GitHub Actions + InstaBox | Build PR head, run integration and Playwright tests | Disposable runner, synthetic data, read-only checkout |
| Fly.io | Temporary preview of a CI-tested revision | Synthetic data, owner approval, explicit teardown |
| Oracle Free Tier application VM | Coolify rebuilds approved source for client demos and hosted apps | Public app domains, private administration |

## Capacity check before provisioning

Check the home region, existing allocations and the actual tenancy entitlement. [Oracle](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) lists 2 A1 OCPUs, 12 GB RAM and 200 GB combined boot and block storage across the tenancy. [Coolify](https://coolify.io/docs/start-with-self-hosted) specifies two cores minimum. A 1+1 A1 split falls short. Reserve both cores for Coolify if using the published allowance. Test a free E2.1.Micro with one provider and one small repo before relying on it for T3. Its 1 GB RAM makes concurrent work and local databases risky. If that fails, revisit the session host before provisioning. Verify ARM64 image builds and serialize Coolify builds.

## Delivery agreement

1. Work interactively on the laptop. Delegate explicitly in T3 or authorize a GitHub issue via a signed, filtered webhook. Verify sender authority and current issue state. Use one branch and worktree per change. Worktrees share credentials and host files. Use separate users or VMs for confidential work.
2. Standardize development with mise, Just and Docker Compose. Use OpenCode free models for routine work and subscription-backed Codex or Claude for harder tasks. Pause on quota exhaustion. Commission a different model family for review.
3. Require CI on the latest revision. Permit bounded repairs on approved branches only. Three attempts is a proposed ceiling. Keep retries manual until duplicate events, stale revisions and loops are controlled.
4. Only the owner merges and approves deployments. For an optional preview, approve a specific passing SHA, run a disposable Fly Machine with synthetic data and record its expiry. Destroy it on expiry or PR closure and verify removal of associated storage. [Fly pricing](https://fly.io/docs/about/pricing/) bills Developer usage even with no monthly fee. Check the organization plan before launch.
5. For client demos, approve the final revision separately and rebuild in Coolify. Keep public application domains on Oracle. Smoke-test HTTPS and rehearse rollback.

Use direct T3 integrations for delegation, review, repair, Slack and read-only incident investigation. Correlate PostHog errors with OpenTelemetry traces and logs in Grafana Cloud. Sample noisy data and monitor ingestion costs. Confirm each sender's verification requirements before enabling webhooks.

## Implementation status

Follow the [runbook](RUNBOOK.md) on a disposable project first. The Ansible bootstrap targets two existing Ubuntu machines. It installs Tailscale, T3 and Coolify. VM creation, credentials, project tooling, integrations, telemetry and preview automation remain setup work. The CI template assumes npm and Playwright. Validate laptop disconnect, failed CI, preview cleanup and rollback before migrating real projects.
