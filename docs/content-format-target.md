# PURFFLE content target: wildlife countdowns

User decision (2026-12-03): use CritterClipzLOL as the editorial format benchmark, not as a source of reusable copyrighted clips or scripts.

## Observed reference
- Channel: https://www.youtube.com/@critterclipzlol
- Specific reference: https://youtube.com/shorts/nB86XuSh3BY
- Public catalogue (2026-12-02): https://vidiq.com/youtube-stats/channel/%40critterclipzlol/videos/
- Cross-check: https://digitalcreators.jp/en/channel/en/UCSJPhVc02KDgAD4C1eM5lNQ/popular-videos/
- The catalogue of 48 recent Shorts has a median duration of 58 seconds and median views of 44,035. All are Shorts; the dominant format is Top 5 wildlife discoveries. Several reached millions of views. This is descriptive evidence, not proof of causal retention performance.
- Direct access to the supplied video's playback/transcript was unavailable. Exact caption typography, narration pace, transitions, soundtrack and shot timing are UNVERIFIED. Do not describe these as observed.

## New production design (experimental implementation; live output not yet verified)
- Produce original, curiosity-led ranked discoveries for user-selected topics. Default five entries, countdown 5 to 1, greatest editorial surprise last. Avoid unsupported superlatives or objective rankings; choose editorial order unless a reliable comparable measure exists.
- Establish five distinct, relevant, evidence-backed subjects before drafting. Prefer compelling facts that can be illustrated by obtainable licensed camera footage.
- Verify footage per entry, not generic montage across unrelated animals. Never show the wrong species under another entry's narration. Require all five entries for a Top 5; no silently omitted entries.
- Preserve valid footage, approved text and dry WAV in entry-level checkpoints. Recover only the failed entry; never silently change user-selected theme. No copied competitor footage, scripts, music, logo, or voice.
- Aim for 50–59 seconds including end padding. Initial design budget: first 0–3 seconds hook, five approximately 9–11 second entries, strongest final reveal. Actual Piper timing controls cuts. These are engineering targets, not verified details of the reference video.
- Short natural spoken sentences, clear rank and subject labels, readable synchronized captions, no redundant introduction or outro. Prioritize visible surprising facts over anatomy and jargon; factual claims remain grounded.
- Keep existing technical requirements: 1080x1920, 30 fps, H.264/AAC, licensed real moving video, Piper Joe EN / Thorsten DE medium, no Pexels, watermark or background music, no automatic publication.
- Keep technical validation and real-output editorial assessment separate. Target all eight quality dimensions 10/10 and validated MP4 for every requested slot, without claiming guaranteed performance. Preserve the #70 reference for comparable single-subject outputs; establish a new actual-output baseline for countdowns.

## Release criteria
1. Add a distinct countdown planning contract and per-entry evidence/footage association using the existing renderer and models; do not simply change writer prompts in the single-topic montage pipeline.
2. Unit tests for exactly five unique entries, ranking labels, cross-entry footage mismatch, measured timing, and recovery of one failed entry without losing the other four.
3. Produce one user-selected countdown test, inspect the actual MP4 and evidence before promoting the mode. Do not start a batch or replace the stable single-subject mode before verification.
4. Record limitations and any quality regression. Do not claim exact visual similarity to the reference until its actual audiovisual content can be examined.

## First pilot
- Explicit countdown titles starting with Top 5 or 5 route to the new experimental wildlife countdown adapter. Other topics keep the old single-topic mode.
- Pilot: Top 5 animals with surprising abilities. Five selected research questions cover gecko, dolphin, chameleon, crow and hummingbird; no prewritten facts. Entry-specific source retrieval and review, native Piper word timing, separate verified footage pools and final cross-entry checks. Actual visual similarity and 50–59s pacing are not yet verified.

## Text reliability revision after pilot #74
- Split the five-fact writer/reviewer request into one short source-bound writer and one compact material-claim review per rank. Use literal passage IDs in place of generated quotations. Checkpoint each independently accepted fact and the exact pending draft on model outage; finish the hook and overall creative review separately.
- Smaller completion budgets apply only to these narrow schemas. Keep local schema validation, source relevance, per-entry factual review, and visual gates. A model outage is distinguished from a genuine unsupported-fact verdict so the existing text-stage recovery can resume.
- Log a safe category for HTTP 400 (schema, token request, other bad request) without account data or raw provider messages. No definitive cause for the original #74 400s is established.
- No new production provider activated. OpenRouter Gemma 4 26B A4B free is an optional candidate if the smaller tasks still need a separate provider. It requires its own free-tier API key and live validation; published limit 50 free requests/day without credit purchase. Do not send requests to paid models or enable billing.
- New tests and actual MP4 still require validation.