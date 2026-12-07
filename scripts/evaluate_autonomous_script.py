"""Run the production writer/review path without TTS, visuals or uploads."""
import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace
from autonomous_shorts import research,draft
from cloud_model_router import Router
from batch import write_json

class LocalAdapter:
    def __init__(self):
        self.router=Router()
    def complete_json(self,system,user,schema):
        return json.loads(self.router.complete(
            [{"role":"system","content":system},{"role":"user","content":user}],
            schema=schema))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--topic",required=True)
    parser.add_argument("--language",default="en")
    args=parser.parse_args()
    if os.environ.get("PURFFLE_LOCAL_ONLY")!="1":
        raise RuntimeError("Script evaluation must use local inference only")
    from studio_runtime import install
    from purffle_shorts.config import Settings
    from dataclasses import replace
    install()
    settings=replace(Settings.from_env(),language=args.language)
    folder=Path("script-evaluation")
    folder.mkdir(exist_ok=True)
    llm=LocalAdapter()
    try:
        evidence,plan=research(args.topic,args.language,llm)
        screenplay,_,_=draft(SimpleNamespace(llm=llm),settings,args.topic,evidence,folder)
        report=json.loads((folder/"editorial-quality-report.json").read_text())
        result={"topic":args.topic,"language":args.language,"narration":str(screenplay.narration),
                "word_count":len(str(screenplay.narration).split()),"style_advisory":report["style_advisory"],
                "fact_review":report["fact_review"],"selected_attempt":report["selected_attempt"],
                "sources":[{"title":s.get("title"),"url":s.get("url")} for s in evidence.sources],
                "model_events":llm.router.events,"scope":"real local text evaluation only; no MP4 or audience data"}
        write_json(folder/"result.json",result)
        print("[SCRIPT EVALUATION RESULT]",json.dumps(result,ensure_ascii=False),flush=True)
    except Exception as exc:
        write_json(folder/"failure.json",{"topic":args.topic,"error":str(exc),"model_events":llm.router.events})
        raise

if __name__=="__main__":
    main()
