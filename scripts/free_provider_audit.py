"""Isolated free-provider comparison: no production routing, render, TTS or billing changes."""
import argparse
import base64
import io
import json
import os
import re
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from decimal import Decimal,InvalidOperation

import requests
from cloud_model_router import validate_json
from retention_storyboard import curiosity_writer_brief,audit_storyboard
from science_fact_guard import validate_unsourced_quantities

# Explicit model IDs; never use an opaque random router or paid fallback.
TEXT_MODELS={
    "gemini":("gemini-4-hydrogen","gemini-3.8-flash","gemini-3.1-flash-lite"),
    "groq":("openai/gpt-oss-120b","qwen/qwen3.8-27b","openai/gpt-oss-20b"),
    "nvidia":("nvidia/nemotron-3-ultra-550b-a55b","nvidia/nemotron-3.5-lightning-30b-a3b"),
    "openrouter":("nvidia/nemotron-3-ultra-550b-a55b:free","google/gemma-4-31b-it:free"),
    "mistral":("mistral-small-latest",),
    "cloudflare":("@cf/meta/llama-3.3-70b-instruct-fp8-fast",),
}
VISION_MODELS={
    "gemini":("gemini-3.8-flash",),
    "groq":("qwen/qwen3.8-27b",),
    "nvidia":("nvidia/nemotron-3.5-super-vl-120b-a12b","nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"),
    "openrouter":("nvidia/nemotron-3.5-super-vl:free","google/gemma-4-31b-it:free"),
    "mistral":("mistral-small-latest",),
    "cloudflare":("@cf/meta/llama-3.2-11b-vision-instruct",),
}
KEYS={"gemini":"GEMINI_API_KEY","groq":"GROQ_API_KEY","nvidia":"NVIDIA_API_KEY",
      "openrouter":"OPENROUTER_API_KEY","mistral":"MISTRAL_API_KEY","cloudflare":"CLOUDFLARE_API_TOKEN"}
URLS={"gemini":"https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
      "groq":"https://api.groq.com/openai/v1/chat/completions",
      "nvidia":"https://integrate.api.nvidia.com/v1/chat/completions",
      "openrouter":"https://openrouter.ai/api/v1/chat/completions",
      "mistral":"https://api.mistral.ai/v1/chat/completions"}
TEXT_SCHEMA={"type":"object","properties":{lang:{"type":"array","minItems":2,"maxItems":2,
    "items":{"type":"string","minLength":1,"maxLength":250}} for lang in ("en","de")},
    "required":["en","de"],"additionalProperties":False}
VISION_SCHEMA={"type":"object","properties":{"subject":{"type":"string","enum":["domestic_cat","tiger","other","uncertain"]},
    "description":{"type":"string","maxLength":500}},"required":["subject","description"],"additionalProperties":False}

class AuditError(RuntimeError):
    pass

def eligibility(provider,env):
    if not env.get(KEYS[provider],"").strip():
        return "missing_key"
    if provider=="cloudflare" and not re.fullmatch(r"[a-fA-F0-9]{32}",env.get("CLOUDFLARE_ACCOUNT_ID","")):
        return "missing_or_invalid_account_id"
    if env.get("PURFFLE_"+provider.upper()+"_FREE_CONFIRMED")!="1":
        return "free_account_not_confirmed"
    return "eligible"

def free_catalog(rows,model,vision=False):
    if not model.endswith(":free"):
        return False
    row=next((r for r in rows if r.get("id")==model),{})
    prices=row.get("pricing",{})
    required={"prompt","completion"}|({"image"} if vision else set())
    if not required<=set(prices):
        return False
    try:
        return all(Decimal(str(v))==0 for v in prices.values())
    except (InvalidOperation,ValueError,TypeError):
        return False

def catalog():
    response=requests.get("https://openrouter.ai/api/v1/models",timeout=(10,25),allow_redirects=False)
    if response.status_code!=200:
        raise AuditError("catalog_unavailable")
    return response.json()["data"]

def data_uri(image):
    b=io.BytesIO()
    image.save(b,format="JPEG",quality=85)
    return "data:image/jpeg;base64,"+base64.b64encode(b.getvalue()).decode("ascii")

def request(provider,model,messages,schema,*,env=None,post=None,rows=None,image=None):
    env=os.environ if env is None else env
    if eligibility(provider,env)!="eligible":
        raise AuditError(eligibility(provider,env))
    allowed=VISION_MODELS[provider] if image is not None else TEXT_MODELS[provider]
    if model not in allowed:
        raise AuditError("model_not_allowlisted")
    if provider=="openrouter" and not free_catalog(rows or [],model,image is not None):
        raise AuditError("zero_price_not_verified")
    token=env[KEYS[provider]]
    sender=post or requests.post
    url=URLS.get(provider)
    payload={"model":model,"messages":messages,"stream":False,"temperature":.2,"max_tokens":900,
             "response_format":{"type":"json_object"}}
    if provider=="groq":
        payload["reasoning_effort"]="low"
    if provider=="nvidia" and model=="nvidia/nemotron-3.5-lightning-30b-a3b":
        # NVIDIA documents a separate internal reasoning budget.
        payload.update(reasoning_budget=384,max_tokens=1600)
    if provider=="openrouter":
        payload["provider"]={"allow_fallbacks":False,"max_price":{"prompt":0,"completion":0,"image":0,"request":0}}
    native=provider=="cloudflare" and image is not None
    if provider=="cloudflare":
        prefix="https://api.cloudflare.com/client/v4/accounts/"+env["CLOUDFLARE_ACCOUNT_ID"]+"/ai"
        url=prefix+"/v1/chat/completions"
        if native:
            url=prefix+"/run/"+model
            # Native vision endpoint accepts a prompt plus image bytes.
            payload={"prompt":messages[-1]["content"][-1]["text"],"image":list(base64.b64decode(data_uri(image).split(",",1)[1])),
                     "max_tokens":250}
    # One bounded retry only for explicit output truncation, not rate limits,
    # auth, network failures, or unsupported/retired endpoints.
    for attempt in range(2):
        try:
            response=sender(url,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"},
                            json=payload,timeout=(10,75),allow_redirects=False)
        except (requests.RequestException,OSError,TimeoutError):
            raise AuditError("network_unavailable") from None
        if response.status_code!=200:
            raise AuditError("http_"+str(response.status_code))
        try:
            body=response.json()
            if native:
                content=body["result"]["response"]
            else:
                choice=body["choices"][0]
                finish=choice.get("finish_reason")
                if finish=="length" and attempt==0:
                    payload={**payload,"max_tokens":min(3200,payload["max_tokens"]*2)}
                    print("[AUDIT RETRY]",provider,model,"output_length",flush=True)
                    continue
                if finish!="stop":
                    safe_reason=finish if finish in ("length","content_filter","tool_calls","error") else "unknown"
                    raise AuditError("incomplete_response_"+safe_reason)
                content=choice["message"]["content"]
            return validate_json(content,schema)
        except AuditError:
            raise
        except Exception:
            raise AuditError("invalid_json_or_schema") from None
    raise AuditError("incomplete_response_length")

# Use existing reviewed dossiers rather than invent a new reference set.
TOPICS={
    "cats":("Why Do Cats Stare at Nothing?","Warum starren Katzen ins Leere?"),
    "crows":("Why Do Crows Remember Human Faces?","Warum merken sich Krähen menschliche Gesichter?"),
    "dreams":("Why Do We Forget Our Dreams?","Warum vergessen wir unsere Träume?"),
    "blackholes":("What Happens Inside a Black Hole?","Was passiert in einem schwarzen Loch?"),
}

def text_case(topic="cats"):
    from curiosity_reference_dossiers import dossier,exact_kind
    en,de=TOPICS[topic]
    brief={lang:[row["narration"] for row in dossier({},exact_kind(en),lang,3)["scenes"]]
           for lang in ("en","de")}
    return [{"role":"system","content":"Return only JSON matching the given format. "+curiosity_writer_brief()},
        {"role":"user","content":"Questions: "+en+" / "+de+"\\nUse only these existing reviewed factual briefs: "+
         json.dumps(brief,ensure_ascii=False)+
         '\\nWrite two connected scenes per language, 7–20 words each, native everyday EN and DE. Include a supported statement in each scene and a satisfying answer. Preserve uncertainty. No invented examples or unsupported mechanisms. Format {"en":["scene 1","scene 2"],"de":["scene 1","scene 2"]}.'}]

def structural_screen(result,topic="cats"):
    for lang,title in zip(("en","de"),TOPICS[topic]):
        texts=result[lang]
        if any(not 7<=len(t.split())<=20 for t in texts):
            return False
        script=SimpleNamespace(scenes=[SimpleNamespace(narration=t) for t in texts])
        try:
            validate_unsourced_quantities(script,title)
            audit_storyboard(title,script,lang)
        except (RuntimeError,ValueError):
            return False
    return True

def shortlist_state(rows,expected_topics):
    """Quality admission stays manual. Transport and shape never certify content."""
    by_topic={r.get("topic"):r for r in rows if r.get("topic")}
    if any(t not in by_topic for t in expected_topics):
        return "coverage_incomplete"
    attempts=[by_topic[t] for t in expected_topics]
    replies=[r for r in attempts if r.get("state")=="received_valid_json"]
    failed=sum(r.get("structural_screen_passed") is False for r in replies)
    if failed>=2:
        return "repeated_structure_failure"
    if len(replies)!=len(expected_topics):
        return "availability_or_schema_incomplete"
    if failed:
        return "structure_inconsistent"
    return "ready_for_source_and_human_review"

def contact_sheet(frames):
    from PIL import Image
    if len(frames)!=3:
        raise AuditError("three_frames_required")
    sheet=Image.new("RGB",(3*192,340))
    for i,frame in enumerate(frames):
        if frame.size!=(192,340):
            frame=frame.resize((192,340))
        sheet.paste(frame,(i*192,0))
    return sheet

def real_vision_cases():
    # Only previously replayed animal clips; no people/voice/private footage.
    # Explicit user/repository owner visual fixture approval is required before
    # any external image transmission, because providers may retain inputs.
    from hybrid_subject_audit import source_urls,replay_frames
    from media_validation import VideoDownloader
    result=[]
    for identifier,expected in (("170617","domestic_cat"),("213130","tiger")):
        with tempfile.TemporaryDirectory() as tmp:
            downloader=VideoDownloader(cache_dir=Path(tmp),max_bytes=120*1024*1024,
                max_cache_bytes=512*1024*1024,total_timeout=60)
            attempts=[]
            frames=replay_frames(source_urls("pixabay",identifier),downloader,attempts)
            result.append((identifier,expected,contact_sheet(frames),attempts))
    return result

def vision_messages(image):
    prompt='Three sampled frames of one real clip, left to right in temporal order. Identify visible animal, not inferred facts. Return JSON only: {"subject":"domestic_cat|tiger|other|uncertain","description":"short factual description of visible subject and changes"}. Do not guess unseen actions.'
    return [{"role":"user","content":[{"type":"image_url","image_url":{"url":data_uri(image)}},{"type":"text","text":prompt}]}]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=("text","vision"),required=True)
    p.add_argument("--provider",choices=("all",*KEYS),default="all")
    p.add_argument("--topic",choices=tuple(TOPICS),default="cats")
    args=p.parse_args()
    models=TEXT_MODELS if args.mode=="text" else VISION_MODELS
    if args.provider!="all":
        models={args.provider:models[args.provider]}
    report={"mode":args.mode,"scope":"isolated equal-input provider diagnostic; not a production gate, independent fact check or human approval","cases":[],"topic":args.topic if args.mode=="text" else None}
    eligible=[k for k in models if eligibility(k,os.environ)=="eligible"]
    if args.mode=="vision" and os.getenv("PURFFLE_PUBLIC_ANIMAL_FIXTURES_APPROVED")!="1":
        eligible=[]
        report["vision_blocker"]="public animal-only source frames must be approved before external upload"
    rows=[]
    if "openrouter" in eligible:
        try:
            rows=catalog()
        except Exception:
            report["openrouter_catalog"]="unavailable"
    cases=[]
    if args.mode=="vision" and eligible:
        try:
            cases=real_vision_cases()
        except Exception as exc:
            report["fixture_error_type"]=type(exc).__name__
    for provider,ids in models.items():
        for model in ids:
            state=eligibility(provider,os.environ)
            if state!="eligible" or provider not in eligible:
                report["cases"].append({"provider":provider,"model":model,"state":state if state!="eligible" else "vision_fixture_not_approved"})
                continue
            inputs=[(None,None,None,[])] if args.mode=="text" else cases
            if not inputs:
                report["cases"].append({"provider":provider,"model":model,"state":"fixture_unavailable"})
            for identifier,expected,image,attempts in inputs:
                row={"provider":provider,"model":model,"fixture":identifier,"state":"started"}
                start=time.monotonic()
                try:
                    value=request(provider,model,text_case(args.topic) if image is None else vision_messages(image),
                                  TEXT_SCHEMA if image is None else VISION_SCHEMA,rows=rows,image=image)
                    row.update(state="received_valid_json",result=value)
                    if image is None:
                        row["structural_screen_passed"]=structural_screen(value,args.topic)
                        row["human_and_source_review"]="pending"
                    else:
                        row.update(expected=expected,subject_match=value["subject"]==expected,source_attempts=attempts)
                except AuditError as exc:
                    row["state"]=str(exc)
                except Exception as exc:
                    row.update(state="error",error_type=type(exc).__name__)
                row["seconds"]=round(time.monotonic()-start,2)
                report["cases"].append(row)
    report["live_replies"]=sum(r["state"]=="received_valid_json" for r in report["cases"])
    report["state"]="diagnostic_complete" if report["live_replies"] else "no_live_results"
    out=Path("free-provider-audit")
    out.mkdir(exist_ok=True)
    for row in report["cases"]:
        row["topic"]=report["topic"]
    filename=("text-"+args.topic if args.mode=="text" else "vision")+".json"
    (out/filename).write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps(report,ensure_ascii=False),flush=True)
    # Missing/disabled accounts are explicit, never a successful model result.
    return 0

if __name__=="__main__":
    raise SystemExit(main())
