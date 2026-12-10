---
name: compare-screenshots
description: Compare screenshots against the intended design, separating approved references from historical baselines. Use for iterative visual matching, before/after review, image telemetry, or checking a lone capture for flat, empty, or badly framed content.
---

# Compare Screenshots

Judge images against the intended result. A user-approved design is the target, while a historical baseline is an earlier attempt that may be wrong. Metrics locate differences, never decide correctness. Use [design-with-images](../design-with-images/SKILL.md) for the full exploration-to-implementation loop.

## Workflow

1. **Establish the target.** Use the user-approved reference and stated design requirements when available instead of your own taste. Otherwise derive the target from visual requirements, physics, and the owning domain skill. Write it down in one or two sentences (`"low sun casts long shadows east. Trees fill the canopy. Labels stay legible"`).
   - If the right answer is unclear (competing readings, taste calls, or owner tradeoffs), **stop and ask the user** and show the comparison. Never default to the baseline to avoid asking.
2. **Check comparability** so differences are real, not capture artifacts: same viewport, DPR, route, frozen tick, camera intent, UI state, data, and assets. If not comparable, fix capture setup or compare only a valid crop.
3. **Measure the approved design.** For reference matching, complete [Reference Landmarks](references/reference-landmarks.md) before changing code or accepting a candidate. Generate needed artifacts: side-by-side views, detail crops, grayscale, heatmaps, pixelmatch diff, Sobel edge maps, and JSON metrics.
4. **Inspect boundaries before judging the whole.** For every changed visual effect, inspect all sides at native scale and in matched detail crops. Include the full fade and surrounding space so the crop does not hide spill. Compare top, right, bottom, and left extents anchored to visible text or silhouettes. Check every foreground feature crossed by the effect for brightness, color, sharpness, and continuity. Record each check as `reference -> candidate -> pass/fix/uncertain` with its crop.
5. **Judge each divergence against the target.** State every difference in plain terms: missing content, wrong camera, weak contrast, wrong depth, text overlap, layout shift, clipped edge, blur, or style mismatch. Decide which side is closer to the target: candidate, baseline, both wrong, or toss-up.
6. **Get a neutral second opinion** for disputed or high-stakes calls: dispatch a fresh subagent with only the two images and neutral labels per `references/subagent-visual-review.md`.
7. **Resolve mismatches to an approved target.** Record material differences in spacing, shape, softness, typography, and hierarchy. Revise code, recapture, and repeat until resolved or the user changes the target.
8. **Conclude with one verdict:** candidate wins (accept and update baseline), baseline wins (reject), both wrong (another pass needed), or unclear (ask user). Accept only when every boundary and overlap check passes or has a user-approved exception. Never accept on a lower score alone, and never crop or blur captures to improve numbers.

## Useful Metrics

Pick metrics that answer the question. For full visual comparisons, report:

- `mae`: mean absolute grayscale difference, 0..255 (lower is closer).
- `rmse`: grayscale root mean square error (lower is closer).
- `diffRatio16`, `diffRatio32`, `diffRatio64`: fraction of pixels over each grayscale delta threshold.
- `pixelmatchRatio`: mismatch ratio from pixelmatch over grayscale images.
- `edgeEnergyCurrent` and `edgeEnergyCandidate`: average Sobel edge strength.
- `edgeEnergyRatio`: candidate/current. Far below 1 often means missing geometry or labels. Far above 1 often means noisy detail.
- `edgeDiffRatio32`: fraction of pixels whose Sobel edge differs materially.
- `avgLuminanceCurrent`, `avgLuminanceCandidate`, `avgLuminanceDelta`: average brightness and delta. Use when a render looks too dark or light even if a distance score improves.
- Scene content proxies: black/void ratio, terrain-like ratio, water-like ratio, team-color ratio, label/text mask ratio.

For UI or layout reviews, also use crop bounds, text mask coverage, contrast checks, edge clipping, element positions, and before/after dimensions.

## Single-Image Metrics

Pair metrics cannot judge a lone capture when no reference exists. Because pair scores are symmetric, a large distance never reveals which side is empty. These single-image PNG metrics catch empty or broken frames:

- `colorEntropyBits` under ~3.0, or `dominantColorShare` over ~0.6: one color dominates the frame (sparse scene, unlit frame, or missing subject).
- `edgeDensity` under ~0.04: almost no form anywhere (empty framing or subject outside crop).
- `luminanceContrast` under ~60: fog, darkness, or haze compressing the frame into one band.
- `transparentShare` above 0 on an opaque capture: invalid transparency. Transparent pixels keep underlying RGB, so an invisible frame can look rich until composited. Scene metrics composite first and report `transparentShare`.

Treat these numbers as *suspicion* signals, not hard gates. Minimal designs, night scenes, empty states, and whiteboards trip them honestly. Never change a capture just to raise a number.

## Distance Score

When one fixed-pair number helps, use this default for structural changes:

`distance = 0.35 * diffRatio32 + 0.25 * pixelmatchRatio + 0.25 * edgeDiffRatio32 + 0.15 * min(1, abs(log2(edgeEnergyRatio)))`

It measures **distance from the other image**, nothing more. Because the baseline can be wrong, 0 is not success and a large distance is not failure. Name the field `distance` (not `parity`) so readers do not treat it as a verdict.

Report the full-frame score and, when UI dominates, a labeled world-crop score.

## Score Discipline

- Quote previous and new distance for the same pair each iteration, and state whether change moves toward or away from the target.
- Prefer edge metrics for missing-content bugs, because flat maps can show small grayscale diffs even when trees, roads, or silhouettes vanish.
- Segment out stable UI when judging world renders, and keep a labeled full-frame score too.
- If the camera is wrong, fix camera intent first before judging pixel scores.

## Tooling

Visual comparison is part of `buddhi-cli`:

- `buddhi scripts visual-parity-diff` decodes PNGs and runs pixel diffs in pure Python (no external binary or Node dependencies). Set `REFERENCE_DIR=<png-folder>`, `CANDIDATE_DIR=<png-folder>`, and optional `OUT_DIR=<artifact-folder>`. `REPORT_ORDER=a,b,c` pins order, and `CROPS_JSON=<file>` adds labeled crops (pixels or `{ "unit": "ratio" }`).
- Omit `REFERENCE_DIR` to run on a lone folder. The helper writes `scene-metrics.json` with single-image metrics and no diff artifacts.
- Adapt this same artifact set instead of adding one-off scripts to the application.

## References

- `references/reference-landmarks.md`: landmark table for measuring approved designs.
- `references/subagent-visual-review.md`: neutral subagent prompt and config for independent visual judgment.
