# Explicit specification gaps and provisional policies

These are engineering assumptions, **not official organizer statements**. Keep the selected behavior in one policy module or configuration and record it in the release evidence. A verified official clarification supersedes an assumption before the deadline. Do not silently change behavior after the submission freeze.

## A1: Combining multiple matching rules

Rule Language §1.2, p. 4, defines priority, ID order, enabled rules and stop behavior. Problem Statement §§8 and 10, pp. 11 and 13, define outputs and the decision pipeline. The supplied text does not explicitly identify the winning decision when several non-stop rules with different decisions match, or specify how reasons are deduplicated.

**Provisional policy:** evaluate rules by ascending priority and then Unicode code-point ID order, collecting matches until a matching stop rule. Select the most severe collected decision using `DECLINE > HOLD > APPROVE`. If none match, use the ruleset default. Keep reasons in first-seen matching-rule order with stable deduplication. Suppress `NONE` when a substantive reason exists; otherwise return `["NONE"]`. Freeze only under the official final-decision and matched-DECLINE rule.

Test and label this assumption separately. A passing test of the selected policy does not prove equivalence to the hidden grader.

## A2: Missing-sequence timeout

Problem Statement §§6.2, 7.7 and 8.4 specify a 1500 ms timeout and the `STALE_SEQ` response, but do not fully describe timer start/reset behavior or handling of a contiguous gap.

**Provisional policy:** start a real monotonic timer when a higher valid, accepted sequence first reveals that the current expected sequence is missing. Later arrivals and duplicates must not extend that timer indefinitely. If the expected sequence arrives, process the contiguous buffered prefix; a newly exposed gap receives its own timer. On expiry, abandon the absent interval from the expected sequence through the position immediately before the smallest buffered sequence, persist that skipped range and continue processing. A late delivery for an abandoned position receives HTTP 409 with `STALE_SEQ`.

Do not derive elapsed wall time from `ts` or `received_at`. Test multiple missing positions, timer transitions and the complete 8-second request budget.

## A3: Extra event keys, unknown paths and payload identity

Problem Statement §7.2 says unlisted fields may appear and must be ignored. Rule Language §1.5 describes general event dotted paths, while §2 calls the keyword table exhaustive. These statements leave some uncertainty about rules reading unlisted fields.

**Provisional catalog policy:** interpret documented event paths; an unknown path resolves to missing. Preserve the raw accepted JSON for identity and evidence, but never let extra fields create undocumented features. Required-field validation must tolerate harmless extra keys. Preserve the literal feature definitions, including event types that usually lack a particular measurement or grouping key; do not invent substitute keys.

**Provisional payload-equivalence policy:** compare a canonical, type-preserving representation of the entire accepted JSON object. Ignore object-key order, but retain array order, null, strings, values and extra keys. Reordered object keys therefore represent a duplicate; a changed accepted payload produces `PAYLOAD_MISMATCH`. The specification does not explicitly say whether otherwise ignored extra keys should be excluded from identity. Isolate and test this choice.

## A4: Timestamp/order guarantees and unspecified totals

The grader guarantees that timestamps strictly increase with sequence and that `SESSION_START` is sequence 1 and is sent alone. Do not invent limits on total sessions, events per night or rule count. If an engineering limit is unavoidable, make it explicit, test it and report the remaining risk for otherwise valid input. `SESSION_END` does not justify deleting responses needed for later duplicate replay.

## A5: Uptime and ranking sources

Problem Statement pp. 6 and 15 place the evaluation end at **12 December 2026, 22:00 Bangladesh time**. The general rulebook, p. 5, and the official contest site's published requirements call for unchanged availability until **14 December 2026, 22:00 Bangladesh time**. Follow the longer uptime requirement unless the organizers explicitly clarify otherwise.

Submit the union of required artifacts: the public HTTPS base URL, repository/access details, deployed commit SHA, README with setup/stack/AI-tool credits, and explanation video. The problem-specific ranking uses total marks, total Taka saved and then the video; the older general rulebook gives a different tie-breaking order. Do not infer hidden scoring weights beyond the nine dimensions explicitly published in the problem statement.

## Handling clarifications

Do not send the organizers a message without the user's authorization. If an official clarification is supplied, record its exact source, time and scope. Update only the affected policy, rerun its tests and directly affected integration cases, and deploy only before the deadline. An unanswered question never makes an assumption an official rule.
