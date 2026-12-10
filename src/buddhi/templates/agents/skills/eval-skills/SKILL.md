---
name: eval-skills
description: Eval and improve a skill against golden cases by running it blind in a fresh subagent, grading against the expected outcome, and editing from gaps. Use when testing or hardening a skill, or when given input-to-output pairs. Pairs with write-skills.
---

# Eval Skills

Treat a skill like a function under test. Run example inputs in a clean room, grade artifacts against the bar, and edit from failures. An eval is honest only when the run is **blind**: the runner sees none of this conversation and never sees the expected output.

## Inputs you need — refuse without them

Check all three inputs before starting anything. If any input is missing, stop and tell the user which one is missing and what a good version looks like. Never invent cases or eval against a fuzzy wish.

- **Target skill**: must resolve to a real `SKILL.md`. If missing, list visible skills and ask which one the user means.
- **At least one golden case**: a concrete input the skill will receive (a screenshot, prompt, file, or scene). `"Improve write-spec"` with no input is not a case.
- **The bar per case**: the outcome a good artifact achieves and the smells that make it bad, not a parts list. You are testing the skill's **judgment**, so do not pre-list every requirement. Use a conformance checklist only for conformance-style skills that require an exact task shape. If the user gives only a fuzzy wish, draw out the bar and echo it back before running agents.

## Workflow

1. **Check inputs and surface first principles.** Resolve the skill and read its **first principles** (its purpose and standard). Clarify missing principles with the user instead of inventing them. Settle the eval mode here: judgment (a bar the judge applies) or conformance (an exact task shape). Sharpen each case's bar to outcome plus smells. Done when you can state the skill's first principles in one sentence and each case has a concrete input and bar.

2. **Blind run, one fresh agent per case.** Isolate every run so a skill cannot touch the live checkout and each case starts clean. Ask for plans or text inline in the runner's final message so nothing hits disk. When the skill must write files, give the runner a throwaway sandbox directory as its only writable root. After every run, check `git status` and delete anything that leaked. Give the runner **only** the input and the instruction to use the target skill.

3. **Grade with a separate judge that applies judgment.** Give a fresh judge the artifact, the bar, and the skill's **first principles**. Never give the judge the expected output or tell it to pass the artifact. The judge must decide whether the work clears the bar with defensible choices, and cite quotes or pointers as evidence. Done when every part of the bar has an evidence-backed verdict.

4. **Account for nondeterminism.** Agents vary across runs. A single pass is not proof. For key cases or borderline verdicts, rerun the blind test 2-3 times and report the pass rate. A skill passing 1 of 3 runs is not fixed.

5. **Diagnose each failure as skill defect or bad case.** A miss means either the skill failed to drive behavior or the bar punished a defensible choice. If the bar is wrong, tell the user and do not bend the skill. Name each skill defect against `write-skills` failure modes: premature completion, vague criterion, missing rule, no leading word, duplication, sediment, war story, or no-op.

6. **Revise via write-skills.** Fix only the named defect while obeying `write-skills` authoring rules. Sharpen completion criteria before adding bulk, prefer one leading word over extra sentences, and add no no-ops.

7. **Re-eval all cases, not just the failed one.** A fix can break a passing case. Loop until every case clears its pass-rate bar, or report why the skill structurally cannot express a case.

## Output

Write a short report: pass rate and cited gap per case, mapped defect per failure, edits made (or proposed diff), and re-eval results. Make before/after movement clear.

## Rules

- **Blind is non-negotiable.** The runner sees input only. The judge sees artifact, bar, and first principles. Never leak expected output to either.
- **Test judgment, not conformance.** Keep the bar as a quality standard rather than an answer checklist.
- **Isolation is best-effort, while the sweep is the guarantee.** Always check `git status` after a run and clean any leaks.
- Use one fresh agent per case per run so no shared context inflates later cases.
- Grade against the bar, never against other artifacts or on a numeric score that hides which requirement failed.
- Never bend a skill to pass an indefensible bar.
