# Local-only model validation and staged production policy

Status: experimental branch, not approved for main or routine production.
The real English lion replay at run 47354284132 uses the previous revision; this branch must have its own live EN/DE validation before adoption.

## License review
The following model cards identify Apache-2.0:
- Qwen3.5 35B A3B: https://huggingface.co/unsloth/Qwen3.5-35B-A3B-GGUF/tree/5837636277e91f2c8684016ac8dfd300a6306b9c
- Qwen3.5 9B: https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/tree/3885219b6810b007914f3a7950a8d1b469d598a5
- Qwen3.8 27B: https://huggingface.co/unsloth/Qwen3.8-27B-GGUF
- Gemma 4 12B: https://huggingface.co/google/gemma-4-12B-it
- Gemma 4 26B: https://huggingface.co/google/gemma-4-26B-A4B-it
- GPT-OSS 20B: https://huggingface.co/openai/gpt-oss-20b and https://huggingface.co/unsloth/gpt-oss-20b-GGUF

The four abbreviated pinned GGUF revisions were not independently accessible during the license check. Do not describe the exact files or other fallback models as fully license-audited until the pinned model cards and applicable LICENSE/NOTICE files have been verified. No new models or defaults are selected here. The existing pinned digest verification remains mandatory.

GitHub Actions terms: https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#actions
Use hosted runners only for bounded software development and testing. Do not schedule continuous Shorts output or treat public runner capacity as unlimited. For ongoing output use an existing local computer running the pipeline directly; a self-hosted runner for permitted development/testing orchestration can be considered, subject to the applicable terms.

## Target stage graph (not yet implemented as separate jobs)
1. Research: retrieve, disambiguate, screen exact-answer sources, preserve original excerpts. Artifact: source dossier, topic/language, commit, evidence digest.
2–4. Three independent writer jobs (matrix, fail-fast false): same screened evidence hash, pinned model weights, JSON and deterministic language/repetition preflight, model telemetry. Each job persists failure or success separately. No secrets in artifacts. A failed writer must not erase the other artifacts.
5. Blind selector + editorial and independent claim ledger review: consume only schema-valid, compatible candidate artifacts; repair or switch candidate under a bounded budget. Persist each version and approved story checkpoint. No TTS on a failed or incomplete verdict.
6. Existing renderer: load verified approved-story checkpoint only; voice, actual timing, visual rights and relevance, captions, montage, ffprobe and final QA. Missing or incompatible checkpoint fails closed. Do not silently regenerate text after a footage failure. A successful JSON is not a successful MP4.

Use existing production_checkpoint compatibility and hashes; do not create an alternate renderer. Transfer only small text artifacts, not multi-GB weights. On a single local CPU host the writer jobs must be sequential unless independent resource budgets prove sufficient. For a hosted development experiment each writer gets an isolated runner, bounded downloads, maximum three parallel workers and explicit manual dispatch. Measure total runner-minutes as well as elapsed time.

## Promotion
Keep both languages in the same topic-balanced evaluation set. At least one successful real MP4 in each language plus all regressions is necessary, not sufficient, for promotion. Use human-rated evidence entailment and blind hook/story comparisons on multiple topics before changing model rankings. Model JSON acceptance is distinct from preflight validity, scientific approval and publication readiness. Report uncertainty and sample counts. No external paid text inference or subscriptions. 
