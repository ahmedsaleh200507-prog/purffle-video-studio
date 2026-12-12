# One-time Kaggle authorization

The bridge runs one private, uniquely named benchmark, only on the experimental branch. It does not publish notebooks or videos, store Kaggle credentials in code, or change main production. It uses official Kaggle CLI 2.2.5, requests T4 GPU and internet, checks actual offload and bilingual structured output. It does not yet execute the complete video pipeline.

1. In Kaggle https://www.kaggle.com/settings/api generate a personal API token, with only notebook permissions if that option exists.
2. In https://github.com/ahmedsaleh200507-prog/purffle-video-studio/settings/secrets/actions create repository secret KAGGLE_API_TOKEN. Paste directly there, never in chat or git.
3. No username variable is required. The official Kaggle CLI resolves the account associated with KAGGLE_API_TOKEN. Configuration output is captured and never logged.
4. After authorization, update experiments/kaggle_gpu/request.json on the experimental branch to trigger one benchmark (or dispatch the workflow when present on default branch). The workflow only runs on the experimental branch. No automatic quota-consuming scheduled jobs.
5. Check the Actions artifact kaggle-gpu-benchmark and the private Kaggle notebook. A failure remains a failure; do not merge on a smoke test alone.

No access token has been installed or used by the assistant. Kaggle quota, CLI/API compatibility, build and actual GPU inference must be validated live. A timeout does not cancel the remote notebook automatically. Revoke the token in Kaggle when no longer needed.
