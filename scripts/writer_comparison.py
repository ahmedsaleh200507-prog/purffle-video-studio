"""Controlled local writer comparison. No inference APIs or automatic winner."""
import argparse
import hashlib
import json
import re
import time
from pathlib import Path
from local_llm import MODELS, LocalQwen
from simple_story import COMPACT_SYSTEM, COMPACT_SCHEMA
from jsonschema import Draft202012Validator

# Fixed paraphrased facts (not generated evidence). The same English facts
# are supplied to every model, including the German cases.
TOPICS = (
    ("lion", "Why do lions roar?", "Warum brüllen Löwen?",
     "https://animals.sandiegozoo.org/animals/lion",
     "Both male and female lions roar. Roaring communicates individual identity, helps maintain social bonds within the pride, and announces the pride's territory to other lions. One lion's roar can prompt others in the group to roar. A roar may be audible up to 4.8 kilometers away."),
    ("aurora", "How do northern lights form?", "Wie entstehen Nordlichter?",
     "https://science.nasa.gov/sun/auroras/",
     "Auroras occur when energetic charged particles, commonly electrons, travel along Earth's magnetic field toward polar regions and interact with atmospheric gases. The collisions transfer energy to the gases, which then emit light. Oxygen can produce green and red light; nitrogen can produce blue and pink light. The colors depend on the gas and the energy of the interaction."),
)
CASES = [(f"{key}-{lang}", en if lang=="en" else de, lang, url, facts)
         for key,en,de,url,facts in TOPICS for lang in ("en","de")]
RUBRIC = {
    "factual_accuracy": 25, "exact_answer": 15, "hook": 20,
    "curiosity_and_story": 20, "native_spoken_language": 10, "payoff": 10,
}
def blind_id(tier):
    return hashlib.sha256(("purffle-writer-benchmark-v1:"+tier).encode()).hexdigest()[:12]

def make_messages(question,lang,facts):
    return [
        {"role":"system","content":COMPACT_SYSTEM},
        {"role":"user","content":json.dumps({
            "question":question,"language":lang,
            "references":[{"id":"fixed","excerpt":facts}],
            "writing_task":"Write a 20–35 second spoken short, about 35–55 words. Use only the supplied facts. Return title and 2–4 connected narration blocks. No new facts or CTA."
        },ensure_ascii=False,separators=(",",":"))}
    ]

def review_checks(result):
    Draft202012Validator(COMPACT_SCHEMA).validate(result)
    if not result["title"].strip() or any(not x.strip() for x in result["narration"]):
        raise ValueError("empty text")
    words=len(re.findall(r"\b[\w'-]+\b"," ".join(result["narration"])))
    return {"words":words,"target_length":35<=words<=55}

def run(tier,out):
    out.mkdir(parents=True,exist_ok=True)
    report={"tier":tier,"model":MODELS[tier][0],"blind_id":blind_id(tier),
            "context":2048,"max_output_tokens":512,"temperature":0.2,"cases":[]}
    def save():
        (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    save()
    worker=LocalQwen(tier)
    # Identical context and request budget; no adaptive fallback or selection
    # bias. Native model-specific chat/reasoning settings are retained.
    worker.context=2048
    try:
        started=time.monotonic()
        try:
            worker.start(started+900)
            report["startup_seconds"]=round(time.monotonic()-started,2)
        except Exception as exc:
            report["startup_error"]=type(exc).__name__+": "+str(exc)[:180]
            report["cases"]=[{"case":c[0],"status":"not_run_startup_failure"} for c in CASES]
            return
        for key,question,lang,url,facts in CASES:
            started=time.monotonic()
            row={"case":key,"question":question,"language":lang,"source":url}
            try:
                raw=worker.complete(make_messages(question,lang,facts),schema=COMPACT_SCHEMA,
                                    max_tokens=512,temperature=.2,deadline=started+480)
                result=json.loads(raw)
                row["result"]=result
                row.update(review_checks(result))
                row["status"]="generated"
            except Exception as exc:
                row.update(status="failed",error=type(exc).__name__+": "+str(exc)[:180])
            row["generation_seconds"]=round(time.monotonic()-started,2)
            report["cases"].append(row)
            save()
    finally:
        worker.close()
        save()

def aggregate(root,out):
    out.mkdir(parents=True,exist_ok=True)
    reports=[]
    for p in root.rglob("report.json"):
        reports.append(json.loads(p.read_text(encoding="utf-8")))
    by_tier={r["tier"]:r for r in reports}
    blind=[]
    status=[]
    for tier in MODELS:
        r=by_tier.get(tier,{})
        rows=r.get("cases",[])
        status.append({"tier":tier,"model":MODELS[tier][0],"blind_id":blind_id(tier),
                       "generated":sum(x.get("status")=="generated" for x in rows),
                       "expected":len(CASES),"startup_seconds":r.get("startup_seconds"),
                       "startup_error":r.get("startup_error"),"report_present":bool(r),
                       "cases":[{k:v for k,v in x.items() if k!="result"} for x in rows]})
        for row in rows:
            if row.get("status")=="generated":
                blind.append({"blind_id":blind_id(tier),"case":row["case"],"result":row["result"]})
    blind.sort(key=lambda x:(x["case"],x["blind_id"]))
    (out/"blind-scripts.json").write_text(json.dumps(blind,ensure_ascii=False,indent=2),encoding="utf-8")
    (out/"model-results.json").write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding="utf-8")
    (out/"evaluation.json").write_text(json.dumps({
        "cases":[{"case":c[0],"question":c[1],"language":c[2],"source":c[3],"facts":c[4]} for c in CASES],
        "rubric":RUBRIC,"scale":"0 to 10 per dimension, weighted to 100",
        "eligibility":"All four cases generated, language correct, no unsupported material facts, complete answer. A human or independent blind evaluator must verify these; length and JSON are not quality scores.",
        "decision":"Compare average weighted scores across all four cases. Break near ties with weakest-case score then generation time. Do not select solely on rank or timing. No automatic production promotion.",
        "expected_models":len(MODELS),"reports_received":len(by_tier),"generated_scripts":len(blind)
    },ensure_ascii=False,indent=2),encoding="utf-8")
    print("Reports",len(by_tier),"of",len(MODELS),"scripts",len(blind),"of",len(MODELS)*len(CASES))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--tier",choices=MODELS)
    parser.add_argument("--aggregate",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if args.aggregate is not None:
        aggregate(args.aggregate,args.out)
    elif args.tier:
        run(args.tier,args.out)
    else:
        parser.error("Choose --tier or --aggregate")
