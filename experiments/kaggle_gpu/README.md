# V5 reliability / Kaggle GPU experiment

This branch is not production-ready and does not change main. No credentials in source; no public LLM server or paid API.

## Evidence
- Production #135 and #130: exact-answer source retrieval failures (penguins and cold phone batteries).
- Production #136: source-linked story drafts failed (Saturn rings).
- Long #59 and #46: repeated local inference timeouts, duplicate narration and inadequate grounded duration (waterfalls, volcanoes).
- Older visual audit: excessive metadata rejection, incorrect semantic plans, portrait crop failures. GPU does not create missing licensed footage.

## Changes in this first patch
- Extra bounded search vocabulary, deterministic recovery before additional AI planning, fail closed on empty recovery.
- Opt-in CUDA llama-server backend with existing checksum-pinned GGUF models. CPU default unchanged. CUDA requires local executable and detected device. Existing JSON and editorial validators remain required.
- CPU vs CUDA two-language experiment; compare identical model/tier and prompts. Does not prove full production or audience retention.

## Kaggle manual trial
Enable GPU and internet in a private Kaggle notebook. Run these cells (only public repo and model files are downloaded):

```bash
!git clone -b purffle-v5-reliability-gpu https://github.com/ahmedsaleh200507-prog/purffle-video-studio.git /kaggle/working/purffle
!git clone --depth 1 --branch b12644 https://github.com/ggml-org/llama.cpp.git /kaggle/working/llama.cpp
!cmake -S /kaggle/working/llama.cpp -B /kaggle/working/llama.cpp/build -DGGML_CUDA=ON -DCMAKE_BUILD_TYPE=Release
!cmake --build /kaggle/working/llama.cpp/build --target llama-server -j 2
!python -m pip install requests jsonschema
```

```python
import os, subprocess, sys
os.environ["PURFFLE_CUDA_LLAMA_SERVER"]="/kaggle/working/llama.cpp/build/bin/llama-server"
os.environ["PURFFLE_LOCAL_LLM_CACHE"]="/kaggle/working/model-cache"
os.environ["PURFFLE_BENCH_REPORT"]="/kaggle/working/gpu-benchmark.json"
subprocess.run([sys.executable,"/kaggle/working/purffle/experiments/kaggle_gpu/benchmark.py"],check=True)
```

CUDA build, real inference and model downloads are untested by this patch. A Kaggle account with available GPU quota is needed; no persistent server or automatic production dispatch yet. The local binary must be built from trusted source; the CPU runtime and GGUF keep their original hash verification.

## Next acceptance gates (not completed)
1. Re-run the exact failed topics using real retrieved evidence; independent source and final narration review.
2. Run GPU and CPU same model; check GPU memory/offloaded layers in server logs, valid outputs and speed. Only after real success integrate asynchronous job/result handoff using private Kaggle notebooks and GitHub Secrets, never a public tunnel.
3. Diagnose per-stage retry budgets for long runs, preserve approved narration/voice/media across runners; compare with failed historical runs (their commits may differ from main).
4. Improve actual final-frame visual review and multi-frame subject/action ranking; do not lower resolution/licensing thresholds. If evidence-backed alternate visual plan cannot cover topic, fail explicitly.
5. Test EN/DE 10 Shorts and two full documentaries; track per-video success, wall time, source errors, actual clip coverage, and blinded human quality review. Keep audience analytics separate. No claim of 10/10 until measured.

## Additional changes
- Generic documentary groups receive actual earlier chapter excerpts and specific retry feedback; repeated 7-grams are rejected before expensive audio/video work, using the existing final QA threshold. Checkpoint group identity includes prior narration hash.
- Optional CUDA CLIP and visual-language inference: set PURFFLE_VISION_DEVICE=cuda only after installing a CUDA-enabled PyTorch build. CPU stays default; no acceptance threshold changed. Qwen uses FP16 on CUDA for T4 compatibility. Run the existing visual_language_audit.py for both devices before integrating into production.
- Existing PR audit now includes V5 regression tests. Historical long runs reference files not present on current main (e.g. long_coverage.py); fixes here target current main, not all historical implementations.

- Four failure-topic routes now start with real public institutional URLs: NOAA/Cornell for penguin flight, NASA/ESA for Saturn rings, PubMed/Apple for low-temperature batteries, and NPS/New York State Museum for waterfall erosion. They are only source discovery hints; a live fetch and normal source/claim review remain mandatory. No text or video is fabricated.
