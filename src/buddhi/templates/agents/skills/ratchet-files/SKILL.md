---
name: ratchet-files
description: Ratchet source file size so every file stays small enough for an agent to read whole. Find files over a token budget, split oversized files by concept, and set up the pre-commit ratchet. Use when a commit blocks on file size, when splitting long files, or when adding a file-size hook.
---

# Ratchet Files

A source file exceeds budget when it passes one-pass reading limits (8,000 tokens, or bytes / 4, unless the repo sets another cap). [`buddhi scripts check-file-size`](scripts/buddhi scripts check-file-size) owns what counts as source, the budget, the ratchet, and the split rules. Run it with `--help` before anything else.

## Splitting

1. Run the script with `--all` from the repository root, passing the repository `--max-tokens` if its hook sets one. Its list is the backlog.
2. Pick the files to split: the file blocking your active work, or the largest files your change will touch.
3. Split each file by the rules the script prints. A seam is a concept the file already owns, not a line count. Use [refactor-clean](../refactor-clean/SKILL.md) to find seams when available.
4. Prove the split changed no behavior with repository checks, and commit it alone before the feature change.

A file whose split would cost more than it saves (one table or state machine that only reads whole) may opt out instead. Put `@ratchet-files-ignore` in a comment within its first 10 lines, in the file's own comment syntax, followed by why splitting fails:

```js
// @ratchet-files-ignore: one opcode table; split, each half reads without the other.
```

The check then skips the file completely, even as it grows. Opt out only after looking for a seam and finding none worth its cost, never to bypass a refusal. Tell the user each file you opt out and why. `--all` counts opted-out files so they stay visible.

Done when every selected file sits under budget in its own commit, behavior checks pass, and `--all` omits those files.

## Setting up the ratchet

Never install the hook without explicit user approval, even when asked to set up the repository. Installing it freezes every file already over budget, so audit first while leaving the repository untouched:

1. Run `buddhi scripts check-file-size --all` from the repository root.
2. Ask once with every approval detail: how many files the hook freezes, the largest files (excluding generated or vendored files), and the token budget. Default the budget to 8,000 unless changed, and name which pre-commit runner will run the hook.
