# <Application name>

<Describe who uses this application, what they can do and what falls outside its scope.>

## Run locally

1. <List prerequisites, supported architectures and runtime versions.>
2. <Explain how to configure local settings. List variable names only and keep credentials out of Git.>
3. <Start any required services and load synthetic fixtures.>
4. <Start the application and describe how to confirm it works.>

## Development commands

Replace each entry with a working command or remove it if it does not apply. Keep these commands consistent with CI.

| Task | Command |
|---|---|
| Install dependencies | TBD |
| Run locally | TBD |
| Run checks and tests | TBD |
| Build a release | TBD |

## Delivery

<Describe required PR checks, preview setup and cleanup, health checks, rollback and any data migration constraints.>

## First change checklist

- [ ] Fill in AGENTS.md with application-specific boundaries.
- [ ] Verify setup and tests from a clean checkout using synthetic data.
- [ ] Select CI checks for this application's stack and confirm a failing check blocks merge.
- [ ] Remove this checklist and any unused sections.
