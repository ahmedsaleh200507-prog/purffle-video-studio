# Text and vision foundation experiment

Opt-in only; no soundtrack, narration voice, caption style or editing changes.
- PURFFLE_CREATIVE_COMPARE=1 and PURFFLE_ROLE_SEPARATION=1: use existing router
  models; prefer Gemini for draft A and Groq for draft B. Exclude actual accepted
  writer model IDs from the next writer and that draft's fact reviewer.
  Creative reviewer excludes both admitted writers. If no reviewer is available,
  do not invent independence; do not accept an unreviewed draft. Optional
  creative judge failure preserves a source-screened candidate. IDs identify
  configured model endpoints, not independently certified backend model families.
- PURFFLE_QWEN_MULTI_FRAME=1: when the existing cascade calls Qwen, send
  three ordered real crop frames in one inference; retain Florence and the
  existing CLIP/SigLIP technical and relevance checks. No new hard gate or
  change to baseline default. Three frames cannot prove camera origin or
  continuous action.
- CI runs role routing regressions and real-source diagnostic, not full Shorts.
  Expand to held-out human-labelled clips and actual bilingual scripts before
  enabling this experiment. No paid model or extra dependency introduced.
