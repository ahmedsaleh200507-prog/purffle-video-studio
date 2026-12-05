# Isolated long-documentary team integration validation

The successful Shorts revision remains 8e2075b87af38f3b464ef278c442af07e5373b8c. This branch changes only long-form files and adds an isolated development/integration workflow.

The existing 14-chapter, 9–11-minute, 1920×1080 documentary renderer is retained. The validation path uses one research job, three independent full-script writer jobs (existing pinned Gemma4 12B, Qwen3.5 35B, Qwen3.8 27B), one blind ranking and independent editor job, and one real render job. Two complete independent writers are the minimum to proceed if a third fails. GPT-OSS 20B must actually produce the retention score; 85/100 weighted and all seven dimensions at least 8/10. Practical factual checks use retrieved source IDs for every chapter pair. This is model screening, not human verification. One bounded targeted repair and one alternate complete draft may be tried; no writer is called from render.

The new landscape theme engine searches chapter subjects, not individual sentences. It compares verified real moving clips, requires native 1080p landscape crop, and never stretches footage, repeats bytes, uses still-image recovery, or rewrites narration to fit footage. Existing Piper Joe/Thorsten, real word-timed SRT sidecar, AAC and final timeline checks remain. Failed chapters are preserved in scoped checkpoints; no complete success without a validated MP4.

The first development benchmark is en|How do lions hunt and survive in the wild? The existing 10-slot long-batch workflow is not migrated until this path passes real integration tests. Hosted Actions here are solely for development/integration testing; continuous production should run on the user's own machine. No paid text or video generation API is required, but hosted runner and local resource costs remain possible.


Long research now retrieves complementary animal-behavior and habitat evidence before source screening. Art/history collisions are excluded, literal passage IDs must support at least two independent references and two complementary facets, and compound hunting/survival questions must cover both facets. Chapter-level independent factual review remains mandatory. This change is confined to the long path; the existing Shorts source gate is unchanged.

The source selector uses three fixed evidence slots rather than a variable-length array. Every slot must refer to a real distinct passage, and at least two sources must contribute. Invalid selections are recorded and retried once; there is no automatic approval. Known animal-name collisions (sea lions, fictional lions and human hunting) are rejected in the long documentary path.
