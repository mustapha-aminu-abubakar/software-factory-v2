# <User-visible outcome>

Keep only sections that help someone implement, test or review the change.

## Requirements

- Who needs this, and what can they do after the change?
- What is out of scope? Which constraints or open questions affect the design?

## Acceptance checks

| Given | When | Then | How to verify |
|---|---|---|---|
| <starting state> | <action> | <observable result> | <test or manual check> |

Cover relevant failure cases and permissions as well as the successful path.

## Technical approach

Which components, interfaces and data change? What stays compatible? Link any ADR. Describe migration and rollback where needed.

## Implementation plan

List independently reviewable changes in dependency order. Link GitHub issues when work is delegated asynchronously.

| Task | Depends on | Acceptance check | Verification command or evidence |
|---|---|---|---|
| <smallest useful change> | <none or issue> | <expected behavior> | <check> |
