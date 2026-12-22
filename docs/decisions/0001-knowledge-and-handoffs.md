# ADR-0001 — Use T3 for working context and GitHub for durable knowledge

- Status — Accepted
- Date — 2026-12-22
- Decision owner — Mustapha

## Context

Work moves between laptop and cloud sessions and between models. A future contributor must be able to understand a decision even without access to the original discussion.

## Decision

Use native T3 thread references and delegation for ongoing work. Track open questions and unfinished tasks in GitHub Issues. Record implementation evidence in PRs and lasting architectural decisions in the affected repository under docs/decisions. Include enough reasoning to understand the decision without opening a private thread.

## Alternatives considered

A custom handoff skill would add a second procedure to every transfer. A shared memory service would introduce another system to secure, back up and maintain.

## Consequences

Agents can continue a discussion in T3 without producing a separate handoff document. Contributors must capture significant decisions in the repository before closing the associated work. A thread link alone can become inaccessible.

## When to revisit

Reconsider if agents repeatedly lose essential context during native delegation despite current issues and documentation.
