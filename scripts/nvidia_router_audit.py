"""Test the actual router NVIDIA endpoint and existing evidence validator.
No media, rendering, or production activation."""
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace
from cloud_model_router import Router,NVIDIA_MODEL,model_role
from science_sources import Evidence,screen_narration
from retention_storyboard import audit_storyboard
from science_fact_guard import validate_unsourced_quantities

SCHEMA={"type":"object","properties":{"scenes":{"type":"array","items":{"type":"object",
    "properties":{"narration":{"type":"string"}},"required":["narration"],"additionalProperties":False}}},
    "required":["scenes"],"additionalProperties":False}
FACT="Crows can recognize human faces associated with danger or care. Recognizing a human associated with danger can help a crow respond to a threat."
TOPIC="Why Do Crows Remember Human Faces?"

class Client:
    def __init__(self,router):
        self.router=router
    def complete_json(self,system,user,schema):
        return json.loads(self.router.complete([{"role":"system","content":system},
            {"role":"user","content":user}],schema=schema,max_tokens=2000,temperature=.1))

def main():
    out=Path("cloud-model-audit")
    out.mkdir(exist_ok=True)
    report={"scope":"live candidate router schema and literal prior-dossier evidence check; no human quality approval","passed":False,"cases":[]}
    env={**os.environ,"PURFFLE_RELIABLE_MODEL_PROFILE":"1","PURFFLE_NVIDIA_TRIAL_AUDIT":"1","PURFFLE_LOCAL_LLM":"0"}
    router=Router(env)
    llm=Client(router)
    start=time.monotonic()
    try:
        if not router.keys["nvidia"]:
            raise RuntimeError("missing_key_or_free_confirmation")
        for lang,title in (("en",TOPIC),("de","Warum merken sich Krähen menschliche Gesichter?")):
            row={"language":lang}
            report["cases"].append(row)
            row["attempts"]=[]
            evidence=Evidence(title,({"id":"editorial-1","title":"Prior reviewed crow factual brief","url":"https://www.washington.edu/news/2012/09/10/crows-react-to-threats-in-human-like-way/","excerpt":FACT},),"model_screened_editorial_dossier")
            for attempt in range(2):
                detail={"attempt":attempt+1}
                row["attempts"].append(detail)
                prompt=FACT+" Write in "+("German" if lang=="de" else "English")+". Answer: "+title+". Each scene must include a supported factual statement. Avoid invented examples. Preserve all qualifications, especially 'can' or 'may'; do not turn a possible benefit into a certainty. Use native everyday speech."
                if attempt:
                    prompt+=" Previous draft was rejected by the independent evidence gate. Write a genuinely revised draft, not a verbatim repeat. Previous draft and source check: "+json.dumps({"narration":row["attempts"][0]["narration"],"checks":row["attempts"][0].get("scene_checks",[])},ensure_ascii=False)
                with model_role("writer",prefer="nvidia") as author:
                    raw=llm.complete_json("Write two linked, concise, natural spoken scenes using only the supplied factual brief.",prompt,SCHEMA)
                detail.update(writer_models=author["accepted"],narration=[s["narration"] for s in raw["scenes"]])
                if author["accepted"]!=[NVIDIA_MODEL]:
                    raise RuntimeError("nvidia_writer_not_verified")
                if attempt and detail["narration"]==row["attempts"][0]["narration"]:
                    raise RuntimeError("unchanged_rejected_draft")
                script=SimpleNamespace(scenes=[SimpleNamespace(narration=s) for s in detail["narration"]])
                validate_unsourced_quantities(script,title)
                audit_storyboard(title,script,lang)
                review_path=out/("nvidia-science-"+lang+"-"+str(attempt+1)+".json")
                try:
                    with model_role("fact_reviewer",exclude=author["accepted"]) as reviewer:
                        try:
                            screen_narration(script,evidence,llm,path=review_path)
                        finally:
                            detail["fact_reviewer_models"]=reviewer["accepted"]
                            if review_path.exists():
                                diagnostic=json.loads(review_path.read_text())
                                detail["review_state"]=diagnostic.get("state")
                                detail["scene_checks"]=diagnostic.get("scene_checks",[])
                                detail["review_error"]=diagnostic.get("error","")
                    if not reviewer["accepted"] or NVIDIA_MODEL in reviewer["accepted"]:
                        raise RuntimeError("independent_review_unverified")
                    detail["state"]="source_screened"
                    row["state"]="source_screened"
                    break
                except RuntimeError as exc:
                    detail["state"]=str(exc).partition(":")[0]
                    if detail["state"]!="science_claim_unverified" or attempt:
                        raise
                    # Bounded rewrite after a rejected claim, not a retry
                    # until the same unchanged draft happens to pass.
            if row.get("state")!="source_screened":
                raise RuntimeError("source_screen_not_passed")
        report["passed"]=True
    except Exception as exc:
        report.update(error_type=type(exc).__name__,error_category=str(exc).partition(":")[0][:80])
    finally:
        report["seconds"]=round(time.monotonic()-start,2)
        report["events"]=router.events
        (out/"nvidia-router.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
        print(json.dumps(report,ensure_ascii=False),flush=True)
    return 0 if report["passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
