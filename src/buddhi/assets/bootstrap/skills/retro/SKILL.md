---
name: retro
description: "Conduct a retrospective on a coding session."
disable-model-invocation: true
---

The user requested a **retrospective**. Suggest improvements to the coding agent's **environment** to improve future runs.

## Steps

1. Read [write-skills](../write-skills/SKILL.md) for the writing style guide.

2. Read the primary sources for the session the user names (such as session logs on this machine). If the user names no session, use the current session.

3. Look for improvement candidates in these categories:

- **Navigation**: how easily did the agent find the right files? Do hidden dependencies exist between files? Would a **navigation pointer** help? *Use when* the session spent long periods searching for facts.
- **Automated checks**: could automated checks catch mistakes the agent made (linting, typing, tests, filesystem linters)? Read the repo check commands first (`package.json`, build scripts, CI workflows) so an existing unwired check is the finding, not a new tool. A repo with no **guardrail** (no pre-commit hook and no CI check job) is itself a finding. *Use when* the agent made a mistake a check could catch, or the repo lacks guardrails.
- **Coding standards**: should the **reviewer agent** enforce a new rule, or drop/clarify an existing rule? Classify the issue first. A **mechanical** issue (fixed syntax, banned API, import shape, file-location rule) gets a deterministic check: a custom linter rule, pre-commit hook, or CI job. Reserve `CODING_STANDARDS.md` for genuine **judgment calls** (cross-file consistency, surrounding style). *Use when* the reviewer agent missed a mistake.
- **Global AGENTS.md**: should any steering rules move to coding standards or automated checks instead? *Use when* `AGENTS.md` grows too large in the repo or global scope.
- **Tool economy**: did the agent run expensive tool calls that you could streamline? Is any custom CLI or MCP tool token-inefficient? *Use when* the agent made an expensive tool call.
- **No-ops**: look for rules in steering files that do not change agent behavior. *Use when* steering files grow large and unwieldy.
- **Information access**: look for ways to expand agent access to context (teeing dev server logs, read-only access to third-party services). *Use when* the agent lacked a key piece of information.

4. Present these candidates to the user, ordered by severity.

## Reference

### Implementation vs Review

All work moves through two stages: implementation and review. The implementation agent carries the highest **context pressure** because it explores, writes code, and debugs failures.

The review agent carries the lowest context pressure because it receives a diff and rarely needs to explore, write code, or debug.

Therefore, the review agent should enforce coding standards rather than the implementation agent.

### Files

You can inspect several files in the repo:

- `CLAUDE.md`/`AGENTS.md`: these files enter the context window of every agent in this repo. Keep them small, mainly as **navigation pointers** to other files.
- `CODING_STANDARDS.md`: reviewers read this file during review, not implementation. Add **navigation pointers** to docs folders if this file exceeds 1,000 lines.
- Docs: use docs as reference files linked from other files. Check existing docs before creating new ones.
- Skills: use skills for procedures (their description enters the context window) or user-invoked commands. Follow [write-skills](../write-skills/SKILL.md).
