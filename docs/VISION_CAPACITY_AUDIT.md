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
