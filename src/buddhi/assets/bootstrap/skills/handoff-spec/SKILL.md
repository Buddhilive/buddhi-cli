---
name: handoff-spec
description: Hand a spec that is mid-implementation to another machine or another agent.
disable-model-invocation: true
---

# Handoff Spec

I am moving this spec's work to another machine or another agent. The next
session starts **cold** with only the repository. It has none of this
conversation, none of this machine's files, and none of your memory.
Update the spec so that session can continue from the same state.

Collect what this session knows and the spec does not yet say. Pull this from
the discussion and from the work itself, and write it in the spec:

- Which tasks finished, which are half-done, where work stopped, and what is next.
- What I decided or corrected, and how I want the work done.
- Calls you made where I was silent, and anything still waiting on me.
- What is broken or unverified, with what you already found out about it.
- Anything that lives only on this machine that the next session needs:
  unpushed branches, uncommitted work, or scratch results worth keeping.

Write this into the spec's handoff section in place. The spec stays one current
account, not a transcript with a new note on top. Then push so everything
the spec points at exists on the remote.

Done when a fresh agent, given only the repository, picks the same next
step you would and does not repeat a question I already answered.
