# Software factory v2

Run one supervised change from a GitHub issue to a client demo while the laptop can go offline during implementation. T3 Code owns sessions, delegation, models, usage views and triggers. GitHub owns the work record. No factory daemon, custom scheduler, webhook receiver or dashboard is required.

| Location | Responsibilities | Access |
|---|---|---|
| Laptop | Plan in T3, delegate, review PRs, manage releases with Coolify CLI | Owner credentials stay here |
| Session VM | Persistent T3 service, provider CLIs, working copies and worktrees | Private via Tailscale, no deployment credentials |
| GitHub Actions + InstaBox | Build PR head, run integration and Playwright tests | Disposable runner, synthetic data, read-only checkout |
| Application VM | Coolify builds approved source again and hosts previews and apps | Public app domains, private administration |

Reuse the Oracle ARM VM for sessions if the chosen provider tools support it. Start with a separate x86-64 Ubuntu VM for Coolify to reduce image compatibility problems. Keep one build at a time and watch disk, memory and response times during demos. If builds disrupt clients, move builds off-host later. Keep client demos isolated from production data.

## Operating agreement

1. Write the objective, scope, acceptance checks and constraints in an issue. For the pilot, the owner authorizes implementation by starting the cloud task in T3. The earlier `factory:ready` label is optional tracking until the trigger decision is settled. Start with one active change. Use the laptop's linked T3 environment to assign the work to the cloud. A local checkout and a cloud checkout exchange changes through Git.
2. Use a cloud worktree and branch for the issue. Check for an existing branch or PR first. Ask for clarification on ambiguity and wait for renewed approval. Open a draft PR with evidence and remaining risks.
3. Require the current head's CI check and owner review. Inspect the diff and test results, then merge manually. Keep deployment separate. Approve the exact release revision and verify it in Coolify.
4. Review token use after each pilot. Choose a low-cost provider for routine work and explicitly select a stronger model for difficult reviews. Disable paid fallbacks and set provider spending limits where available. The earlier $20 monthly target needs rechecking against both VMs, CI and model costs. Usage displays do not enforce caps.

The old queue limits, overnight scheduling, automated labels and retry logic are retired as implementation requirements. One writer per repository and owner approval remain operating rules. Consider unattended low-risk work only after reviewing pilot mistakes and explicitly changing this agreement.

## Rollout and acceptance

Follow [Setup and recovery](RUNBOOK.md). Start with one disposable canary repository.

- **Private access** — reboot each machine. Reconnect over the tailnet and confirm a cloud thread survives laptop disconnection. Verify that public clients cannot reach admin ports.
- **Delivery** — deliberately break a browser assertion, confirm the merge check fails, then fix it. Deploy the reviewed revision to a demo subdomain and rehearse rollback.
- **Automation** — enable a single read-only webhook task last. Replay an event and verify neither run changes code or deploys. Check usage and stale-event handling before expanding.

This repository configures two existing machines. Cloud accounts, VM creation, network rules, DNS, provider login and app-specific settings are operator steps. The bootstrap tracks upstream installers, so repeat installs can select different releases. Record tested versions before rebuilding. Keep the previous infrastructure intact until the canary passes.

## First automation decision

Try a failed Playwright check on an open PR while the laptop is asleep. Choose the highest level of authority the cloud session should have.

| Mode | What you see when you return | Required boundary |
|---|---|---|
| Manual | GitHub check results | Start diagnosis from T3 yourself |
| Diagnosis (proposed) | A T3 thread with the failure and reproduction steps | Signed workflow_run event, read-only workspace and credentials, no shell writes |
| Repair | A proposed fix on the PR branch and fresh CI results | Explicit prior approval for that PR, trusted branches only, one attempt per failure, no self-trigger loop |

Start with diagnosis. Use a separate read-only account or isolated environment if the provider can reach the writer's credentials. Keep repair disabled until duplicate delivery, stale commits and retry limits can be enforced. If native controls fall short, keep the handoff manual. Review the first five failures for useful diagnoses, false alarms and model cost before expanding.
