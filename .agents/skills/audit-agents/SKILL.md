---
name: audit-agents
description: Audit or rewrite AGENTS.md so it holds only lasting principles. Run it only when the user asks for it by name. Never invoke it on your own.
disable-model-invocation: true
---

# Audit Agents

Every contributor who works on this project reads `AGENTS.md`. Picture the next thousand contributors over the next hundred years. A line belongs only if it stays true and changes what they do after every file, tool, and dependency changes.

## Workflow

1. Read `AGENTS.md` and the root README. This is a document audit, so run no builds and no tests.
2. Give every line one verdict, using the tests below.
   - **Keep**: a principle that passes every test.
   - **Rephrase**: a lasting lesson worded in today's mechanics, or too vague to guide action.
   - **Move**: a detail someone needs. Name the owner it belongs to: a README, a manifest, a skill, or a spec.
   - **Delete**: repetition, history, or a line that changes nothing.
3. Check the shape against the example below.
4. Report the findings, highest impact first. Quote each line, give its verdict and replacement text, and group repeats. Report no finding you cannot quote.
5. Edit only when the user asks for a rewrite. Start from the example, write the file, and read it again as a newcomer with no history of this session.

## Tests for a line

- **A hundred years.** Omit commands, flags, paths, file or function names, dependency choices, tuned values, plans, status, and bug stories. Keep the lesson and move mechanics to their owner. A pointer to an owner (a README or skill) is the one exception.
- **A thousand people.** A newcomer can act on the line without knowing this session, this author, or this month's work.
- **Changes what they do.** Delete any line a capable contributor already follows.
- **Plain and concrete.** A principle is not an abstraction. `"Look at the picture"` works, while `"match verification to the claim"` does not. Prefer a short sentence with its consequence and one product example over a general noun.
- **Iteration speed.** State this core principle outright: optimize time to feedback you can trust. Run the narrowest check that answers the question, and run everything once when the spec implementation finishes. Flag any rule that adds process to every loop, puts the full run before every commit or merge, or adds intermediate checkpoints. Run the full suite early only when the next step cannot be trusted without it. Never trade away a real acceptance requirement for speed.

## Shape

[`assets/example-agents.md`](assets/example-agents.md) shows an `AGENTS.md` any project can adopt, and it owns the section order. Read it before judging shape or rewriting.

To adopt it, copy it and resolve every `<…>` placeholder so none survive into the project file.

- `<skill: name>` names a skill from this pack. Point it to where the project installs that skill. If the project lacks that skill, drop the pointer and keep the principle.
- `<skill: the project's own …>` stands for a project-specific skill. Link it, or delete the sentence.
- Fill every other `<…>` from the project README.

Delete sections the project does not need. Add a section only for a principle that fits nowhere else.
