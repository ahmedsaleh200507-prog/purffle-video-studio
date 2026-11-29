# Free-provider expansion (audit only)

Existing production unchanged. No new paid calls, no music, voice, caption,
editing, upload, or synthetic footage changes.

Text audit: identical bilingual two-scene brief for 12 candidate endpoints.
Vision audit: 8 endpoints, two previously replayed animal clips (Pixabay
170617 and 213130), three actual decoded frames displayed side by side as
analysis input. Not continuous video or proof of camera origin. Local
CLIP/SigLIP/Florence/Qwen/Grounding DINO stay in their existing roles.
No new local heavyweight model downloads. Further local models (Qwen3-VL 8B,
Molmo2, Gemma, DINOv2) require a separate hardware and licence comparison.

## Account setup (owner action)

Use repository Settings > Secrets and variables > Actions.
Add secret keys, never paste keys in chat, code, or logs:
NVIDIA_API_KEY, OPENROUTER_API_KEY, MISTRAL_API_KEY, CLOUDFLARE_API_TOKEN,
CLOUDFLARE_ACCOUNT_ID. Existing Gemini/Groq/Pixabay keys reused.
Cloudflare token needs Workers AI access only. Keep Workers Free plan.
For each provider, set matching repository variable
PURFFLE_<PROVIDER>_FREE_CONFIRMED=1 ONLY after confirming the relevant
account is on a non-billing/free or free prototype tier with no overage.
NVIDIA trial and Mistral prototype terms are not a permanent commercial-use
guarantee. Verify account restrictions and data terms first. OpenRouter
requires exact :free ID, fresh catalogue zero-price check and zero price caps.
No credit purchase or paid fallback. Unknown or nonzero prices block requests.
The code cannot remotely establish all account billing terms.
For external vision tests, inspect the two public animal source clips and
confirm rights to send their frames, absence of identifiable people and
provider input/data terms; then set PURFFLE_PUBLIC_ANIMAL_FIXTURES_APPROVED=1.
No personal or confidential media should be sent to trial endpoints.

## Evidence and next steps

Missing keys, unconfirmed plans, network errors, HTTP status, malformed
JSON, structural failure, and vision mismatch are separately recorded.
A green audit job means diagnostic ran, NOT successful live inference.
Text structured/length/storyboard pass is not source or creative quality
approval; separately inspect human ratings and independent source checks
before any model enters production. The comparison is deliberately bounded.
First run via PR, subsequent run via Actions workflow dispatch after merge.
No new provider automatically enters cloud_model_router.

## NVIDIA key refresh

Initial run 46269919217 returned HTTP 410 for Nemotron 3 Super and NVIDIA-hosted Gemma 4, while Nemotron 3 Ultra returned structurally valid bilingual JSON. Removed these two retired test IDs from the NVIDIA text allowlist; added the Nemotron 3.5 Lightning endpoint visibly listed in the user's Build catalogue. PR rerun is NVIDIA-only; manual dispatch can select any provider. Free prototype confirmation remains mandatory. New API key validity and model endpoint support must be demonstrated by the next live run. Vision upload still requires separate fixture approval.

## All-provider retest

NVIDIA Lightning now uses its documented reasoning_budget parameter (384) and max_tokens 1600. An explicit length finish permits exactly one retry with a bounded larger token budget; HTTP 429 or other HTTP errors do not retry. All-provider PR diagnostic restored. No new provider automatically admitted. External visual transmission still requires repository owner fixture approval, unchanged.

## Multi-topic screening

Four shared bilingual tests (cats, crows, dreams, black holes) use the existing reviewed dossier. Length range 7–20 words per scene to avoid forcing awkward grammar. Two repeated structural failures mark an endpoint as an elimination candidate; missing keys, 429, 503, and malformed/absent replies do not prove inferior creative ability. All returned scripts still require independent source and human quality review. No automatic model admission or removal from main; review the actual outputs first. Prior run 46273704801: 7/12 endpoints returned valid JSON, six passed the old structural check, and manual inspection found invented details and grammar errors even among structural passes. Vision still blocked by explicit fixture approval. No production changes.
