# Application working agreement

Before delegation, the maintainer should fill in the following project details.

- Product purpose and scope — TODO
- Runtime versions and local setup — see README.md
- Build and test commands — see README.md
- Required services and synthetic fixtures — TODO
- Sensitive paths and migration constraints — TODO

Start each authorized change from current main in a short-lived branch and ephemeral T3 worktree. Submit small PRs directly to main. Retire the worktree through T3 after merge or explicit abandonment, checking for uncommitted or unpushed work first. Ask for clarification when acceptance criteria are missing. Never use live client data in tests. Report the changed behavior, checks run and remaining risks in a draft PR. Request independent review. Only the owner can merge or authorize deployment.

Use T3 thread references and delegation for working context. Keep unresolved work in GitHub Issues and verification results in PRs. For a lasting architectural decision, copy [the ADR template](docs/decisions/template.md) to the next numbered file in docs/decisions. Summarize the reasoning so readers can understand it without access to the thread.

## Using skills

Keep application-specific skills in this repository. When a project skill
and a factory skill share a name, always use the project skill without
asking for clarification. Read the project's `SKILL.md` directly if the
provider lists both versions or defaults to the factory version.
Use distinct names when a workflow needs both skills.

For each workflow, record the trigger, skill names, order and expected output
here. For example, if this application provides `billing-migration-check`,
run it on billing schema changes and include its findings in the draft PR.
Then ask a separate reviewer to use the factory `independent-review` skill
to check the diff and the migration evidence.

## Adaptive specification-driven development

Use the lightest preparation that makes the outcome testable. A small diff touching permissions, persistent data or a public contract may warrant design review.

- For a trivial edit, use the direct instruction and a focused check.
- For a bug, capture the reproduction, expected behavior and regression check.
- For a small feature, put scope and acceptance checks in the issue or T3 task.
- For a complex feature, copy the [specification template](docs/specs/template.md) to a descriptive filename. Break the work into reviewable tasks with dependencies and verification steps.
- For a lasting design choice, link an ADR. For a new application, agree on product scope, architecture and the first deliverable before planning later phases.

Use available requirements, design and planning skills as needed. Resolve ambiguity with the owner before implementation. If new risks emerge mid-task, pause the affected work and revisit the plan. Link the relevant checks to evidence in the PR.
