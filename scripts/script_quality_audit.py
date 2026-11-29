"""Bounded live script-level audit, without video download, TTS or rendering.

Uses the existing factual dossier, production source-quote and storyboard gates,
and creative comparison. A model-screened script is not a human-approved script.
"""
import argparse
import json
import time
from pathlib import Path
from types import SimpleNamespace
from cloud_model_router import Router,model_role
from hybrid_studio import editorial_evidence
from science_sources import discover_evidence,evidence_prompt,screen_narration
from science_fact_guard import validate_unsourced_quantities
from retention_storyboard import curiosity_writer_brief,audit_storyboard
from media_first import VerifiedPalette,validate_narration_timing
from creative_director import choose

TOPICS={"en":"Why Do Cats Stare at Nothing?",
        "de":"Warum starren Katzen ins Leere?"}
SCHEMA={"type":"object","properties":{"scenes":{"type":"array","items":{
    "type":"object","properties":{"narration":{"type":"string"}},
    "required":["narration"],"additionalProperties":False}}},
    "required":["scenes"],"additionalProperties":False}

class Client:
    def __init__(self,router):
        self.router=router
    def complete_json(self,system,prompt,schema):
        return json.loads(self.router.complete([{"role":"system","content":system},
            {"role":"user","content":prompt}],schema=schema,max_tokens=1600,temperature=.1))

def run(language,out,router):
    topic=TOPICS[language]
    evidence=editorial_evidence(topic,language,discover_evidence(topic,language))
    llm=Client(router)
    # Duration fixture only: this audit makes no claim to have selected video.
    palette=VerifiedPalette(topic,[{},{}],[SimpleNamespace(duration=7.5) for _ in range(2)],set(),[])
    report={"scope":"live two-scene script audit using existing reviewed dossier, duration fixture only; no real footage, human approval or retention measurement",
            "topic":topic,"language":language,"attempts":[],"human_review":"pending","passed":False}
    accepted=[]
    authors=set()
    for index,prefer in enumerate(("gemini","groq"),1):
        row={"attempt":index,"state":"started"}
        report["attempts"].append(row)
        started=time.monotonic()
        try:
            with model_role("writer",prefer=prefer,exclude=authors) as author:
                raw=llm.complete_json("Write one engaging factual Shorts script. Return JSON only. "+curiosity_writer_brief(),
                    evidence_prompt(evidence)+"\nWrite exactly two connected scenes in "+("natural German" if language=="de" else "natural English")+
                    ". Each scene 7 to "+("12" if language=="de" else "14")+" words. Give a useful supported fact in the first scene and a satisfying answer in the second. Avoid unverified details. "+("Use a different hook, not a copy of the first draft." if index==2 else ""),SCHEMA)
            row["writer_models"]=author["accepted"]
            if not author["accepted"]:
                raise RuntimeError("untracked writer")
            authors.update(author["accepted"])
            screenplay=SimpleNamespace(scenes=[SimpleNamespace(narration=s["narration"]) for s in raw["scenes"]])
            row["narration"]=[s.narration for s in screenplay.scenes]
            validate_unsourced_quantities(screenplay,topic)
            audit_storyboard(topic,screenplay,language)
            validate_narration_timing(palette,screenplay,language)
            with model_role("fact_reviewer",exclude=author["accepted"]) as reviewer:
                screen_narration(screenplay,evidence,llm,path=out/f"science-{language}-{index}.json")
            row["fact_reviewer_models"]=reviewer["accepted"]
            if not reviewer["accepted"] or set(author["accepted"]) & set(reviewer["accepted"]):
                raise RuntimeError("untracked fact reviewer")
            row["state"]="source_screened"
            accepted.append((index,screenplay,set(author["accepted"])))
        except Exception as exc:
            row.update(state="rejected_or_unavailable",error_type=type(exc).__name__)
            if isinstance(exc,RuntimeError):
                row["error_category"]=str(exc).partition(":")[0][:80]
        finally:
            row["seconds"]=round(time.monotonic()-started,2)
            print(json.dumps(row,ensure_ascii=False),flush=True)
    if accepted:
        excluded=set().union(*(a[2] for a in accepted))
        with model_role("creative_reviewer",exclude=excluded) as editor:
            selection=choose(llm,topic,language,[a[1] for a in accepted])
        selection["editor_models"]=editor["accepted"]
        if selection["state"]=="compared" and not editor["accepted"]:
            selection.update(state="comparison_identity_unverified",selected=1)
        report["comparison"]=selection
        report["selected_attempt"]=accepted[selection["selected"]-1][0]
        report["passed"]=True
    report["events"]=router.events
    return report

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--language",choices=TOPICS,required=True)
    language=parser.parse_args().language
    out=Path("script-quality-audit")
    out.mkdir(exist_ok=True)
    report=run(language,out,Router())
    (out/f"{language}.json").write_text(json.dumps(report,indent=2,ensure_ascii=False))
    print(json.dumps(report,ensure_ascii=False),flush=True)
    return 0 if report["passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
