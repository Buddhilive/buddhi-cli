---
name: explore-unknowns
description: Guide the user through a four-quadrant walk that maps task unknowns across known knowns, known unknowns, unknown knowns, and unknown unknowns. Use when requests are ambiguous, domains are unfamiliar, or changes need buy-in. Pairs with write-spec.
---

# Explore Unknowns

The map is not the territory. The prompt, plan, and context window form the map, while the codebase, domain, and user intent form the territory. Finding an unknown before writing code costs minutes, while finding it three PRs later costs three PRs.

This skill runs a guided conversation: the **quadrant walk**. You and the user fill a four-quadrant map one stage at a time, and the user keeps the completed map. The map is the deliverable. Implementation is a separate task that starts only after you hand over the map.

Apply two moves at every stage:

- **Reacting beats imagining.** Never ask the user to describe what they want when you can show concrete options (rendered options, clickable mocks, decision tables). Reacting extracts tacit knowledge that users rarely state unprompted.
- **Every artifact assembles the reply.** End each artifact with a pre-drafted reply (steal/skip chips, checkboxes, decision tables, copyable prompts) so the user responds with minimal typing.

## The Quadrant Walk

Walk five stages in order, one at a time. **When you enter a stage, read its reference file and follow it.** Name the active quadrant so the user always knows where they stand, and finish the active stage before opening the next.

1. **[Known knowns](references/stage-1-known-knowns.md)**: scan the territory, then open with settled ground.
2. **[Known unknowns](references/stage-2-known-unknowns.md)**: list named questions and resolve them one at a time.
3. **[Unknown knowns](references/stage-3-unknown-knowns.md)**: extract taste and tacit context nobody put into words.
4. **[Unknown unknowns](references/stage-4-unknown-unknowns.md)**: sweep the territory for hidden risks.
5. **[Hand over the map](references/stage-5-hand-over-the-map.md)**: deliver the completed four-quadrant map (the only done condition).

When the user moves on to build, review, or merge what the walk mapped, read [after the walk](references/after-the-walk.md).

## Preference Checkpoint — Offer to Answer on Their Behalf

Count questions the user answered across the walk, not turns or territory facts. After five or six answers, if preferences form a clear pattern and questions remain, pause for this checkpoint. If the pattern stays unclear, ask targeted questions and offer once it clears.

1. List inferred preferences grounded in user answers, and invite edits. Ask the user to **check or edit these preferences and opt in, or keep answering directly**. This replaces the next interview question.
2. Wait for explicit opt-in. Approving preferences alone is not consent to delegate, and silence is not consent. If the user declines, continue without repeating the offer.
3. Once opted in, answer questions that follow clearly from approved preferences within delegated scope. Ask the user when preferences conflict or a tradeoff falls outside scope. Check territory facts first, because preferences never replace facts.
4. Disclose every delegated answer as you make it: **question -> answer -> preference and reason**, labeled **Answered by the agent on your behalf**. Carry that label into the map and invite edits.
5. Honor edits and withdrawal immediately. Edits update the preference summary and reopen invalidated decisions. Withdrawal stops future delegated answers while keeping earlier attributed answers unless the user reopens them.

**Done when** the user chooses whether to delegate and, if opted in, you record approved preferences and scope beside the map ledger.

## Rules

- Walk the quadrants in order, one stage at a time, naming the active quadrant. The walk finishes only when the map reaches the user's hands.
- Stages order presentation, never disclosure. Report a finding affecting an active decision immediately, then file it under its quadrant.
- Close nothing off-screen. Show every closed question or judgment call to the user first, including answers found in the territory.
- Close items as decisions, not discussions. Each resolved unknown ends as a one-line decision plus its reason for the spec.
- Cite real files actually read for territory claims, and label invented data explicitly.
- Build HTML artifacts as single self-contained files: inline CSS/JS, no external requests, and realistic fake data over lorem ipsum.
- Stop at every stage boundary needing user reaction. Never start implementation on unapproved guesses.
