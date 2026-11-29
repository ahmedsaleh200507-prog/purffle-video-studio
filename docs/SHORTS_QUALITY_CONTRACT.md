# Shorts quality and release contract

Status: experimental; **not certified for unattended publication**.

The standard Shorts workflow enables one production path. It retains existing
bounded in-pipeline provider, source-review, and native-resolution retries.
A failed attempt remains a failure; the legacy post-failure alternate renderer
and second emergency pass are disabled. Other legacy/long-video workflows are
not migrated by this change.

Machine-checked output is a candidate for human review, never publication
approval. Preserve the diagnostic reports, measured duration, selected source
IDs, licenses, crop evidence, rejected candidates, comparison costs and model
limitations. Do not equate test counts or CLIP scores with viewer retention.

## Acceptance experiment (not yet run)

Before recommending unattended use, test five distinct topics in both English
and German, with the same code revision: cat attention, crow face recognition,
dream recall, black holes, and one different filmable natural phenomenon.
Use real source media only; black hole footage must be honestly illustrative
rather than CGI or a claimed image of the interior.

For each job record:
- completion/failure and stage, wall time, retry count, provider errors;
- selected source ID, license, decoded moving video, actual crop, duplicate
  IDs/hashes; note that camera origin cannot be established by models alone;
- every narration claim and source evidence, narration and caption timing;
- human playback review of the entire final MP4: hook, visual relevance,
  pacing, speech naturalness, captions, music balance, and satisfying ending.

Gate: 10/10 completed, 10/10 manually reviewed and approved for factuality,
real footage, appropriate licenses, intelligible natural language, visual
relevance and technical quality. Failures are reported, not replaced with
graphics or omitted. A human reviewer must inspect the full video; model
observations are not ground truth. These ten cases do not prove generalization
to every topic. No automatic publishing is introduced.

After the gate, compare fixed candidate sets (cap 1/3/5) using the same
source clips and human labels. Measure quality and marginal time; do not
increase model count or replace an engine without comparative evidence.
