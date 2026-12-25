# Before / After Examples

Adapted from `danyuchn/asd-ste100-skill` (MIT License).

## Part 1 — Rule Illustrations

| Rule | Before | After | Why |
|---|---|---|---|
| One meaning per word | "Verify the system." / "Check the connections." / "Confirm receipt." | "Make sure the system is correct." / "Make sure the connections are correct." / "Make sure that the receipt arrived." | Three near-synonyms force the reader to guess whether they mean the same action. |
| One part of speech per word | "Oil the valve." | "Apply oil to the valve." | Keeps `oil` strictly as a noun. |
| Precise verb meaning | "Follow the safety instructions." | "Obey the safety instructions." | `Follow` can mean `come after` or `obey`. |
| Simple tense only | "We have received the technical reports from HQ." | "We received the technical reports from HQ." | Simple past avoids compound-tense ambiguity. |
| Verb, not noun | "Perform an inspection of the filter." | "Inspect the filter." | Removes filler verb and nominalization. |
| No phrasal verbs | "Take off the access panel." | "Remove the access panel." | Phrasal verbs hide meaning from non-native readers and parsers. |

## Part 2 — Applied to Agent Output

### Example A — Tool description

**Before:**
> This tool will attempt to synchronize state across the various backends that have been configured, and if a conflict is detected it may resolve it automatically depending on the strategy that has been set, or otherwise it will surface the conflict for manual review.

**After:**
> The tool tries to synchronize state across the configured backends. If it finds a conflict, it reads the configured strategy. If the strategy allows automatic resolution, the tool may resolve the conflict without a user. If the tool does not resolve the conflict, it reports the conflict for manual review.

### Example B — Error message (Modality preserved)

**Before:**
> An error may have occurred while processing your request due to a possible mismatch in the expected data format, which could be caused by an outdated client version.

**After:**
> Your request may have failed. The cause may be a data format that does not match what the server expects. An outdated client can cause this mismatch. Check your client version.

> Note: `"may have failed"` keeps the hedge because uncertainty is content.

### Example C — Inter-agent instruction

**Before:**
> Once the upstream job has completed and assuming no errors were raised, the downstream agent should proceed to consume the output artifact, though it is worth noting that partial artifacts are sometimes produced under timeout conditions.

**After:**
> Wait for the upstream job to finish with no errors. Then read the output artifact. Warning: a timeout can produce a partial artifact. Check that the artifact is complete before you use it.
