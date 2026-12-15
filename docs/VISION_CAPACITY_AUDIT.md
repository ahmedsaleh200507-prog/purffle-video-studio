# Local vision upgrade experiment

Compare pinned Qwen3-VL 2B and official Qwen3-VL 4B Instruct on the three
historical Pixabay domestic-cat/tiger/lion replays. Existing loader uses
safetensors and trust_remote_code=False. Same three decoded frames and prompt;
compare source hashes, descriptions, label match, load/inference time and
peak RSS. Source IDs and labels are historical model observations, not human
ground truth. The lexical proxy cannot establish motion understanding or
camera origin. No frame uploads to cloud providers. A green capacity skip
does not count as successful inference. Production unchanged; keep 2B unless
quality improvement and CPU/memory costs justify a replacement on more cases.

Qwen 4B official model revision:
https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct/tree/ebb281ec70b05090aa6165b016eac8ec08e71b17

8B is deferred until measured runner capacity; Molmo2 official model card
uses trust_remote_code=True, requiring separate code review and runtime
isolation before execution. No arbitrary remote code or paid compute.

## Result of run 46275347552

Both models explicitly identified tiger, house cat, and lioness on identical
source hashes. The initial lexical matcher omitted lioness; corrected with
regression cases. Manual label-only rescoring is 3/3 each, not proof of
motion description accuracy. Qwen 2B: 66.10s total, 4.63 GiB peak RSS;
4B: 121.52s, 8.97 GiB. Keep 2B for the current CPU pipeline. Do not add
4B/8B to production without demonstrated improvement on harder fixtures.
