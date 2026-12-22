# Application working agreement

Before delegation, the maintainer should fill in the following project details.

- Product purpose and scope — TODO
- Runtime versions and local setup — see README.md
- Build and test commands — see README.md
- Required services and synthetic fixtures — TODO
- Sensitive paths and migration constraints — TODO

Work on one authorized change per branch. Ask for clarification when acceptance criteria are missing. Never use live client data in tests. Report the changed behavior, checks run and remaining risks in a draft PR. Request independent review. Only the owner can merge or authorize deployment.

Use T3 thread references and delegation for working context. Keep unresolved work in GitHub Issues and verification results in PRs. For a lasting architectural decision, copy [the ADR template](docs/decisions/template.md) to the next numbered file in docs/decisions. Summarize the reasoning so readers can understand it without access to the thread.
