---
name: leaving-pr-comments
description: Attribute authorized GitHub pull request comments, inline reviews and replies to the agent that wrote them.
---

Use this format for each authorized comment on behalf of a user, including
responses to reviewers and bots. This skill grants no permission to post,
resolve discussions, approve a PR, merge or deploy.

```markdown
> [!NOTE]
> 🤖 **<model> responding on behalf of <user>**

<comment>
```

Replace the placeholders with the runtime's model display name and the
user's public GitHub login or approved display name. If the model is
unavailable, use the agent's name. Never guess an identity. Use the note
once, with the response outside it. Omit it from commit messages, PR
descriptions and messages explicitly requested verbatim without attribution.

Address the specific change, cite the relevant code or check and distinguish
verified results from open questions. Check the entire message and attachments
for secrets and private information before posting. Follow repository access
rules and use the configured GitHub App on the factory host.
