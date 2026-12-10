---
name: specify
description: Create and refine a feature specification in Spec-Driven Development (SDD). Create a feature branch, initialize spec.md, ground requirements in OKF docs, and define prioritized user stories. Use with /specify.
version: 1.2.0
requires_agents: terminal-runner
requires_skills: okf-context
optional_skills: explore-unknowns, auto-research, a11y, design-md
artifact_outputs: feature-spec
---

# /specify

$ARGUMENTS

Start the Spec-Driven Development (SDD) cycle for a new feature request. Creates a
structured `spec.md` under `.buddhi/specs/<branch>/` and refines it interactively with
prioritized, independently testable user stories. Do not write code in this skill.

## Steps

0. **Pre-spec discovery (when needed)**:
   - If the task has major unknowns or design ambiguity, suggest `/explore-unknowns` first. It walks four quadrants (known knowns, known unknowns, unknown knowns, unknown unknowns) before you codify the spec.
   - If the feature depends on empirical heuristics, rankings, or algorithm tuning, suggest `/auto-research` to produce a parameter-effect map and verified incumbent in `.buddhi/specs/<branch>/research.md`.
1. **Update code graph**: Run `buddhi generate` via `terminal-runner`. This updates
   the code graph (`.buddhi/graphs/tree-graph.db` and `tree-graph.json`) before
   inspecting or creating files.
2. **Create feature**: Run `buddhi sdd create $ARGUMENTS --json` via `terminal-runner`.
   This computes the feature number and branch name, creates `.buddhi/specs/<branch>/`,
   and initializes `spec.md` from the spec template. Parse the returned JSON to obtain
   `BRANCH_NAME` and `SPEC_FILE`.
3. **Codebase grounding**: Consult `.buddhi/docs/index.md` and use Buddhi MCP tools (`buddhi_search`,
   `buddhi_read`, see the `okf-context` skill). You can also query `.buddhi/graphs/tree-graph.db` or
   `tree-graph.json` for touched subsystems. If OKF docs are missing, proceed without error.
4. **Clarify requirements**: Ask clarifying questions one at a time on purpose, target users,
   constraints, and scope boundaries. Propose concrete answers grounded in step 3's docs
   so the user can confirm with minimal friction. Stop and wait for the user's answer
   between questions. Do not batch them.
5. **Define user stories and priorities**:
   - Organize functionality into prioritized user stories (`P1`, `P2`, `P3`...).
   - Ensure `P1` represents a standalone, viable MVP slice.
   - For each story, write a plain-language journey, priority rationale, independent test
     description, and concrete **Given / When / Then** acceptance scenarios.
6. **Detail requirements and success criteria**:
   - List functional requirements (`FR-001`, `FR-002`...). Mark ambiguities with `[NEEDS CLARIFICATION]`.
   - List key entities if the feature uses data or state.
   - If the feature touches UI, web surfaces, or interactive frontend components, confirm `DESIGN.md` tokens (or suggest `/design-md`). Also add an Accessibility (A11Y) requirement (WCAG 2.2 AA / EN 301 549, keyboard operability, contrast compliance, screen-reader semantics) referencing `a11y`.
   - Define measurable, technology-agnostic success criteria (`SC-001`...).
   - Capture edge cases and boundary conditions.
7. **Write specification**: Write the refined specification to `SPEC_FILE` (`.buddhi/specs/<branch>/spec.md`).
8. **Next step**: Present the completed `spec.md` summary to the user and prompt them to run
   `/spec-plan` for architecture and implementation planning.
