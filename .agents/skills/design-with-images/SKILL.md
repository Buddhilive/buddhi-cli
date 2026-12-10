---
name: design-with-images
description: Explore UI and visual design with image generation, then iterate the real implementation against the user-selected concept. Use when brainstorming visual directions, offering mockup variants, or implementing an approved design. Never stop at mockups or the first code pass.
---

# Design With Images

The deliverable is the working design, visibly matched to the approved reference. Image generation explores the target, while real screenshots prove the implementation. For an exploration-only request, deliver the options and wait for a selection.

## Workflow

1. **Frame the decision.** Read the relevant design skill and capture the current surface. Pin what may change and what must stay: content, framing, palette, interactions, and surrounding UI. Keep the original capture.
2. **Generate alternatives.** Use the image-generation tool with that capture as a reference. Produce a small, labeled set of distinct visual directions. Present them as concepts, never as screenshots of running code.
3. **Freeze the chosen target.** Use an existing approval or delegated discretion, or obtain the user's selection. Save the selected image, prompt, and provenance in the project reference area. Name its visible requirements: spacing, padding, silhouette, typography, opacity, edge softness, hierarchy, and placement. Never substitute prompt text for what the selected image actually shows. Complete [Reference Landmarks](../compare-screenshots/references/reference-landmarks.md) before coding.
4. **Implement the design.** Use real project components and visual primitives. A generated mockup is not source code, and easy CSS is not proof of fidelity. Preserve intended relationships when implementation limits require another mechanism. Label generated text errors or invented details as artifacts, and never ship them just to match pixels.
5. **Compare and iterate.** Capture the running implementation at comparable scale, framing, and state. Run [compare-screenshots](../compare-screenshots/SKILL.md) against the **approved concept** with full views and tight crops. Complete its boundary and overlap checks across all four sides and any crossed foreground. List material mismatches, fix them in code, recapture, and compare again until every feature matches or the user revises the target. Passing functional tests or a lower distance score is not a stopping condition.
6. **Check and hand over.** Inspect the real design across relevant states and sizes, including crowded and low-contrast cases. Run [screenshot-critique](../screenshot-critique/SKILL.md) for an unprimed review. Show the approved reference beside the actual result using [preview-shots](../preview-shots/SKILL.md) when available. Stabilize this visual gate before running expensive closeout suites, and never invent an extra approval gate when the user already approved shipping.

## Rules

- Keep concept, previous implementation, and current implementation separate. Never replace the approved reference with the latest code screenshot.
- Keep native-scale captures as primary evidence. Label derived alignments, and never rescale or crop out defects to improve agreement.
- Judge generated references by their intended design features, not literal equality of generated text or scenery. Record explicit exclusions instead of using them to excuse wrong padding, shapes, or hierarchy.
- Treat a selected concept as a requirement, not inspiration to reinterpret silently. If faithful implementation hits a conflict, show the conflict and ask for a revised target.
