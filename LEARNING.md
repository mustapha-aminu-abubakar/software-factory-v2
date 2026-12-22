# Learn by building the factory

Use this guide with the [roadmap](ROADMAP.md). Start each exercise by predicting what will happen. Ask an agent to explain any difference between your prediction and the observed result. Keep a brief note in the milestone issue about what you changed, what proved it worked and how to recover. Never attach raw state, secrets or full plans.

You own the architecture, network boundaries, cost decisions, infrastructure approvals and final acceptance. Pair on the first example of an unfamiliar resource or playbook task. Delegate repetitive configuration, test fixtures, documentation and comparisons of sanitized results. Ask agents to surface unexpected changes before applying them.

## M0 — Read an OpenTofu plan

Start with [main.tf](infrastructure/oracle/main.tf), the example variables and [setup](SETUP.md). Before using cloud credentials, trace the dependencies from the VCN through routing and subnets to each VM. Explain what the provider lockfile pins, what state tracks and what the configuration declares.

1. Draw the two subnets. Predict which inbound ports should be reachable from a public browser, the bootstrap laptop and another internet address.
2. Pair with an agent on one shape selection. Have it explain the opposite architecture using the existing mock tests. Run the checks in SETUP.md. Mock tests cannot confirm regional availability or billing.
3. Inspect a real plan when credentials are available. Find the security lists, images, boot sizes and addresses. Predict what setting admin_ipv4 to null would change. Compare plans without applying the change. Keep bootstrap access until M1.

**Check:** Explain one unexpected plan entry before proceeding. If a VM would be replaced, stop and identify the changed input. Revert the experimental input and replan. Keep state intact.

## M1 — Trace traffic and configure hosts

Use [site.yml](site.yml) and the [runbook](RUNBOOK.md). Trace one task from the inventory group through fact gathering, privilege escalation and service startup. Ask an agent to prepare the inventory and summarize changes by host. Verify the account and architecture yourself.

1. Follow a laptop request through Tailscale, SSH forwarding and the loopback service. Contrast this with a public HTTPS request to Coolify's proxy.
2. Open a second private SSH connection before removing bootstrap SSH. Preserve cloud console access. After the change, test both private access and the expected public denial.
3. Review the first configuration run with an agent. Repeat on stable test hosts and explain every repeated change. Distinguish an installer skipped by a file check from a service verified healthy.

**Check:** Diagnose a failed tunnel by checking the local forward, private SSH and remote listener separately. If private access fails, retain the working session and restore the single-address bootstrap rule through a reviewed plan if needed.

## M2–M6 — Apply the same method

| Stage and prerequisite | You practice | Delegate | Evidence and recovery |
|---|---|---|---|
| M2 · Test repository | Trace an authorized event to the PR and CI revision | Prepare duplicate and stale event fixtures | Show that replay produces no extra writes. Pause the trigger on failure. |
| M3 · Healthy Coolify host | Trace DNS, TLS, proxy and container routing | Prepare smoke tests and cleanup checks | Verify the deployed SHA and restore the prior release. |
| M4 · Personal pilot | Follow one request across logs and traces | Add instrumentation and synthetic faults | Locate the failing release. Disable noisy or sensitive instrumentation. |
| M5 · Isolated restore target | Recover a database and measure elapsed time | Script integrity checks and inventory backups | Compare fixture records. Discard the isolated restore on mismatch. |
| M6 · Two real changes | Decide what deserves reuse | Extract and test a reusable template | Verify a clean checkout. Revert the template change if it breaks existing projects. |
