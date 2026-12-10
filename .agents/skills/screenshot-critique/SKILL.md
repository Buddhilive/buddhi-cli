---
name: screenshot-critique
description: Use an unprimed subagent as a second set of eyes before accepting visual work. Mandatory before declaring any user-reported visual bug fixed or claiming a visual change passes.
---

# Screenshot Critique

Use an unprimed subagent as a second set of eyes before accepting visual work. This skill checks for visual defects, not pixel metrics. Pair it with `compare-screenshots` when you also need numbers, including single-shot scene metrics checking whether a frame holds any content.

## Workflow

1. Capture or locate the exact PNG or GIF frames under review.
2. Keep native-size evidence and create supplementary 2x-4x crops for every key feature plus the full screenshot. Include complete endpoints and fades, and check crop bounds after geometry changes. Crop selected units, city stacks, flags, shadows, selection rings, labels, icons, roads, terrain, water, and artifact-prone areas. If the complaint mentions `"too faint"`, `"wrong order"`, or `"not in perspective"`, the crop is mandatory.
3. Start one fresh explorer with `fork_context: false`. Pass only the full images, crops, and a short neutral task. Include the approved reference and user requirements when judging fidelity. Withhold history, implementation details, prior verdicts, and expected answers.
4. Ask for concrete visible defects with confidence levels. Name likely risk areas: depth ordering, layering, shadows, selection contrast, perspective, flag attachment, label readability, and blur. Also check scale, lighting, artifacts, missing models, terrain, roads, water, and scan readability.
5. Run the returned critique through `buddhi scripts receipts`. Strike or re-measure any number lacking a command or any file the critic named without writing.
6. Compare the subagent critique against your own inspection. Treat overlap as high-priority evidence, and treat novel high-confidence findings as bugs to inspect.
7. Record actionable findings in the spec, visual report, or next task plan before accepting the screenshot.

## Sub-Agent Prompt

Use this template, replacing the bracketed surface and attaching local images:

```text
Fresh visual critique task. You have no project backstory and should only
inspect the supplied screenshots and crops. First inspect the full screenshot
for context, then inspect each crop at zoomed scale. Look for concrete
visual/layout defects in [surface], especially unit/prop depth ordering,
layering, shadows, selection-marker contrast, ground-plane perspective,
flag/pole attachment, label style/icons, blur, scale, lighting, artifacts,
missing models, terrain feature readability, roads, water, and scan
readability. Do not assume these are correct. Return a concise list of issues
you can see, with confidence and whether the issue is visible in the full image,
the crop, or both.

Describe what you see in words. You are looking at these images, not measuring
them, so state no pixel value, luminance, percentage, ratio, count, or offset
unless you ran a command that produced it and you quote that command and its
output beside the number. "The hem reads clearly darker than the floor beside
it" is a finding; "44.0 versus 33.6" without a receipt is a fabrication. The
same goes for files: name no artifact you did not create with a tool you
actually have.
```

Spawn config:

- `agent_type`: `explorer`
- `fork_context`: `false`
- attach screenshots as `local_image` items
- omit model overrides unless the user asks for one
- grant a measurement tool whenever you want numbers back (see Receipts)

## Receipts

A number in a critique is either a **receipt or a guess**, and both look identical once written down. An agent asked how much darker a hem looks may invent a luminance mean to match the question format. The same reflex invents crop filenames.

- **Match the tool surface to the output contract.** Before starting the subagent, check which tool produces each claim you requested. A judge with images and no shell can only report what it sees.
- **A number without its command is not a finding.** Every quantity must arrive with the command and output that produced it. Strike findings that fail this check.
- **Check, do not trust the verifier's eye.** Run `buddhi scripts receipts <report.md>` before reading findings. The command exits nonzero on unbacked numbers or missing files. Remember what each check proves: the file check proves disk existence and sha256, whereas the number check only checks attribution in text.
- **Ordinal words are still findings, while numbers are not.** `"Clearly darker"`, `"roughly a third of the panel"`, and `"the left edge is cut off"` are honest visual findings.
- **Keep measurement separate.** When words justify numbers, measure yourself with `compare-screenshots` or rerun a critic with shell access. Never ask the same author to double-check its own figures.

## Rules

- **Mandatory before `"fixed"`:** never declare a user-reported visual bug fixed on your own inspection alone, because your recent fix biases your eyes. Run the unprimed critique on the candidate shot first.
- **Reproduce the reporter framing.** When the user supplied a screenshot, include a capture at that same camera, zoom, and spot.
- **Prove the change is real before critiquing it.** Pixel-diff the candidate against the pre-change baseline first so you do not critique an unchanged image.
- **Hand over the complete capture set, never a curated one.** Include every state, viewport, desktop view, and mobile view. Drive hard-to-reach states deterministically instead of omitting them.
- **When no subagent is available, argue the other side yourself.** For each feature, write one sentence making the strongest case that it is broken using only visible evidence, then decide. Include those sentences in the report.
- Never tell the subagent which defect you expect it to find.
- Use the current candidate screenshot, not a stale report or baseline image.
- Attach crops around small visual features a user reads (selected units, labels, flags, shadows, ring edges, road crossings, artifact regions).
- If the subagent flags an issue visible in a crop, treat it as a real usability defect whenever users can zoom to that scale.
- For animation, attach deterministic still frames first so specific defects stay easy to name.
- Resolve small mismatches using [Reference Landmarks](../compare-screenshots/references/reference-landmarks.md).
- If the subagent catches an issue you missed, add that failure mode to the feature plan or visual checklist immediately.
