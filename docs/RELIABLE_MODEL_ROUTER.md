# Reliable text router (experimental)

Candidate order prefers observed working GPT-OSS 120B, NVIDIA Ultra (only
confirmed free account), Qwen and Gemini Flash-Lite; intermittently available
models remain later fallbacks until multi-topic evidence justifies removal.
NVIDIA uses documented thinking control, explicit schema instruction, and
the exact unchanged local JSON Schema validator; no claim of server-enforced
schema. Source/footage gates and role exclusions remain authoritative.
Network and upstream HTTP 503 are separately recorded; retired endpoints
are blocked; same-provider network failures receive short cooldown.
PURFFLE_RELIABLE_MODEL_PROFILE=1 is opt-in, defaults off. No new secrets
needed for already confirmed NVIDIA; no paid fallback. Existing production
workflows unchanged. Live router audit on two languages must pass before
activation; multi-topic human editorial review still required.
No voice, soundtrack, captions, editing or video production changes.

## Four-topic evidence and cross-language review

Run 46274217726: GPT-OSS 120B, Gemini Flash-Lite and NVIDIA Ultra each
returned schema-valid output for 4/4 topics; Qwen 3.8 3/4; GPT-OSS 20B 3/4
with unsupported additions, Lightning 2/4. OpenRouter Ultra is a duplicate
model family, slower and produced unsupported dream claims; no admission.
Hydrogen and Gemini 3.8 repeatedly unavailable; do not infer quality from
transport. Experimental profile omits Hydrogen and GPT-OSS 20B; keeps
3.6 Flash, which independently succeeded in model role audits. Baseline
profile is unchanged. Live NVIDIA router audit failed German review twice;
clarify original-language literal quotations, log scene-level decisions and
feed rejected checks into one bounded rewrite. No relaxation of source or
schema validation. Exact cause of earlier rejection not established.

Run 46276122965 identified the German failure: the independent reviewer used a source URL instead of `editorial-1`, while its reasons supported the factual meaning. The source-id field is now constrained to actual IDs (or empty for unsupported claims) in both bulk and single-scene schemas. Explicit instruction forbids URL/title substitutions. Existing exact-source quote and support validation is unchanged. Offline tests cover both the enum and fail-closed behavior for URL substitution. Live retest still required.

## Trial versus actual Shorts production

Live run 46276534822 passed both English and German with NVIDIA Ultra and
independent GPT-OSS 120B review. This is a narrow prior-dossier diagnostic,
not broad creative quality certification. NVIDIA hosted developer API trial
terms prohibit production use of trial output:
https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf
See also https://docs.api.nvidia.com/nim/docs/product . A free-confirmed trial
key is no longer sufficient for production admission. Only isolated audit
code sets PURFFLE_NVIDIA_TRIAL_AUDIT=1. Actual manually invoked Shorts jobs
set it to 0 and require both PURFFLE_NVIDIA_FREE_CONFIRMED and
PURFFLE_NVIDIA_PRODUCTION_CONFIRMED to be 1 before calling NVIDIA. Do not set
the latter unless the owner has verified production rights AND genuinely
free/no-overage access. No paid account or subscription is requested.
The manual Shorts workflow selects the measured shorter profile by default,
with repository variable PURFFLE_RELIABLE_MODEL_PROFILE=0 for rollback.
Existing source, editorial, real-footage, audio and publication gates are
unchanged. No production job is dispatched by this PR.
