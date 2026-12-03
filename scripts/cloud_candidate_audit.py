"""Bounded bilingual API candidate audit; no paid-account activation or secret logging."""
import json
import os
import time
from pathlib import Path
from cloud_model_router import Router, EXPERIMENTAL_CLOUD_MODELS, ModelError


def request_candidate(router,provider,model,messages,schema):
    # Retry only temporary upstream failures once, not retired endpoints,
    # quotas, schema failures or authentication errors. Keep total bounded.
    deadline=time.monotonic()+60
    for attempt in range(2):
        try:
            return router.request(provider,model,messages=messages,schema=schema,
                                  max_tokens=512,temperature=0,remaining=min(25,deadline-time.monotonic()))
        except ModelError as exc:
            if attempt or exc.status_code not in (502,503,504) or deadline-time.monotonic()<5:
                raise
            time.sleep(2)

def main():
    env={**os.environ,"PURFFLE_RELIABLE_MODEL_PROFILE":"1",
         "PURFFLE_EXPERIMENTAL_CLOUD_MODELS":"1","PURFFLE_NVIDIA_TRIAL_AUDIT":"1"}
    router=Router(env)
    schema={"type":"object","properties":{"en":{"type":"string"},"de":{"type":"string"}},
            "required":["en","de"],"additionalProperties":False}
    messages=[{"role":"system","content":"Return only JSON."},
              {"role":"user","content":"Write the answer to two plus three in en in English and in de in German, using words not digits."}]
    rows=[]
    for provider,model in EXPERIMENTAL_CLOUD_MODELS:
        row={"provider":provider,"model":model}
        if (provider,model) not in router.allowed_experimental:
            row["status"]="skipped_free_access_not_confirmed"
        elif not router.keys[provider]:
            row["status"]="skipped_missing_key"
        else:
            try:
                result=json.loads(request_candidate(router,provider,model,messages,schema))
                row["status"]="verified_bilingual_json" if (result["en"].strip().casefold()=="five"
                    and result["de"].strip().casefold()=="fünf") else "language_test_failed"
            except ModelError as exc:
                row["status"]="unavailable_"+str(exc.status_code)
            except Exception as exc:
                row["status"]="error_"+type(exc).__name__
        rows.append(row)
        print("[CLOUD CANDIDATE AUDIT]",model,row["status"],flush=True)
    out=Path("cloud-model-audit")
    out.mkdir(exist_ok=True)
    (out/"candidates.json").write_text(json.dumps(rows,indent=2),encoding="utf8")
    # Skipped is not a successful live test; actual failures fail the audit.
    return int(any(not row["status"].startswith("skipped_") and row["status"]!="verified_bilingual_json" for row in rows))

if __name__=="__main__":
    raise SystemExit(main())
