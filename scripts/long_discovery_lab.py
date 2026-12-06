"""Discovery-first audience experiment, isolated from production and Shorts."""
import os
from pathlib import Path
import long_team as team
import long_whole_story as whole
import long_audience_lab as lab
from production_checkpoint import read,write,signature

OUT=Path("discovery-output")
ORIGIN_RUN="47646193358"
ORIGIN_SHA="3d3d20c625953a937ed725a9fc284aaaea016291"
OLD_DATA_SHA="9921061303f1e67dd11391e80e0ed0480648268a7f6b333514e642bfe48e7692"
OLD_REVIEW_SHA="13138be52ed9ce6d472739ff539b18e4992939aa5d8f97470d45db11240b71aa"
HOOKS=("contrast","observation","question")
PLANNER="gemma412b"
AUTHOR="qwen35_35b"

def plan_schema(refs):
    source=team.enum([r["id"] for r in refs])
    fact=team.obj({"source_id":source,"exact_quote":team.STR,"discovery":team.STR,"why_interesting":team.STR})
    beat=team.obj({"question":team.STR,"answer":team.STR,"next_question":team.STR,"source_id":source})
    return team.obj({"discoveries":team.arr(fact),
                     "hooks":team.obj({k:team.STR for k in HOOKS}),
                     "chosen_hook":team.enum(list(HOOKS)),
                     "curiosity_chain":team.arr(beat),
                     "payoff":team.STR})

def grounded_plan(raw,refs):
    """Keep creative ideas advisory; only exact quotes become evidence anchors."""
    source_map={r["id"]:r["excerpt"] for r in refs}
    norm=lambda x:" ".join(x.split())
    facts=[]
    warnings=[]
    for row in raw["discoveries"]:
        quote=norm(row["exact_quote"])
        if quote and quote in norm(source_map.get(row["source_id"],"")):
            facts.append(row)
        else:
            warnings.append({"type":"unmatched_quote","source_id":row["source_id"],"discovery":row["discovery"]})
    hooks=raw["hooks"]
    if len({norm(x).casefold() for x in hooks.values() if x.strip()})<2:
        warnings.append({"type":"hook_diversity"})
    if not raw["curiosity_chain"]:
        warnings.append({"type":"missing_curiosity_chain"})
    if not facts:
        warnings.append({"type":"no_exact_quote_matches"})
    return {"discoveries":facts,"hooks":hooks,"chosen_hook":raw["chosen_hook"],
            "curiosity_chain":raw["curiosity_chain"],"payoff":raw["payoff"],"advisories":warnings,
            "scope":"creative planning; exact quote anchors are not independent scientific approval"}

def restore_prior(scope):
    origin={**scope,"run_id":ORIGIN_RUN,"revision":ORIGIN_SHA}
    old=team.load_bundle(Path("previous-candidates")/"comparison-input.json",origin)
    if signature(old)!=OLD_DATA_SHA or signature(old["baseline"])!=old["baseline_sha256"] or signature(old["candidate"]["story"])!=old["candidate"]["story_sha256"]:
        raise ValueError("previous candidate provenance mismatch")
    return old

def plan():
    from local_llm import MODELS,local_model_id
    scope=lab.identity()
    old=restore_prior(scope)
    refs=old["references"]
    raw=whole.exact_whole_completion(PLANNER,
        "You are a documentary discovery producer, not the narrator. Read the actual excerpts before planning. "
        "Find the most unexpected concrete observations that answer the exact question, including distinct mechanisms, "
        "counterintuitive tradeoffs, real events and consequences. Do not copy generic encyclopedia introductions. "
        "For each useful discovery give its source ID, an exact continuous quotation from that excerpt, a short accessible explanation and why a viewer would care. "
        "Invent three genuinely different opening approaches: surprising contrast, concrete observation, and intriguing question. "
        "Choose the strongest truthful one. Build a linked curiosity chain: what would a curious viewer ask next, what does the evidence answer, "
        "and what new question or complication does that answer naturally create? Finish with a satisfying answer to the opening. "
        "Aim for about 6-10 distinct useful discoveries and enough linked beats for a substantial documentary, not a rigid outline. "
        "Keep planning notes concise. Do not write the final narration. Never invent facts or source quotations. "
        "Treat observations from specific places as local; distinguish a model prediction from an observed result. "
        "Use the requested language for creative notes; preserve source quotations verbatim.",
        {"topic":scope["topic"],"language":scope["language"],"references":refs},
        plan_schema(refs),max_tokens=2600,temperature=.4)
    write(OUT/"raw-discovery-plan.json",raw)
    prepared=grounded_plan(raw,refs)
    report={"scope":scope,"previous_data_sha256":signature(old),"plan":prepared,
            "raw_sha256":signature(raw),"planner":local_model_id(PLANNER),"model_sha256":MODELS[PLANNER][2],
            "references":refs,"baseline":old["baseline"],"previous_candidate":old["candidate"],
            "publication_ready":False}
    team.save_bundle(OUT/"prepared-story-input.json",report)
    write(OUT/"discovery-plan.json",prepared)
    print("[DISCOVERY] exact evidence anchors",len(prepared["discoveries"]),"curiosity beats",len(prepared["curiosity_chain"]),flush=True)

def author_payload(prepared):
    # The full source passages remain the factual authority. The creative
    # notes are kept concise to leave context space for substantial narration.
    p=prepared["plan"]
    compact=lambda x,n: str(x)[:n]
    return {"topic":prepared["scope"]["topic"],"language":prepared["scope"]["language"],
            "references":prepared["references"],
            "creative_preparation":{
                "discoveries":[{"source_id":d["source_id"],"discovery":compact(d["discovery"],240),
                                "why_interesting":compact(d["why_interesting"],120)}
                               for d in p["discoveries"][:12]],
                "hooks":{k:compact(v,200) for k,v in p["hooks"].items()},
                "chosen_hook":p["chosen_hook"],
                "curiosity_chain":[{k:compact(b[k],180) for k in ("question","answer","next_question","source_id")}
                                   for b in p["curiosity_chain"][:12]],
                "payoff":compact(p["payoff"],300)
            }}

def generate():
    from local_llm import MODELS,local_model_id
    from writer_preflight import preflight_issues
    scope=lab.identity()
    prepared=team.load_bundle(Path("discovery-input")/"prepared-story-input.json",scope)
    raw_plan=read(Path("discovery-input")/"raw-discovery-plan.json")
    if (prepared["previous_data_sha256"]!=OLD_DATA_SHA or prepared["raw_sha256"]!=signature(raw_plan)
        or prepared["plan"]!=grounded_plan(raw_plan,prepared["references"])
        or prepared["planner"]!=local_model_id(PLANNER) or prepared["model_sha256"]!=MODELS[PLANNER][2]):
        raise ValueError("discovery plan provenance mismatch")
    brief=(
        lab.AUTHOR_BRIEF+
        " You have a discovery producer's preparation: source-backed discoveries, alternative hooks, and a chain of natural questions and answers. "
        "Use it as creative guidance, not a list to recite. Start with the strongest hook or improve it. "
        "Develop each useful discovery with concrete cause, consequence and context, letting the answer lead naturally into the next curiosity. "
        "Don't reveal the entire answer in the opening, but reward attention immediately and frequently. "
        "Use continuous natural prose; no visible beat labels, headings, forced questions, or repeated suspense phrases. "
        "The source excerpts override planning notes if they disagree. Do not manufacture missing evidence. "
        "Aim near 1500-1750 words in English or 1450-1700 in German when the material supports it. "
        "Depth comes from explanation and real examples, not padding. Do not compress a developed story into a short summary. "
        "The word count is advisory, never a rejection threshold."
    )
    raw=whole.exact_whole_completion(AUTHOR,brief,author_payload(prepared),whole.SCHEMA,max_tokens=3500,temperature=.45)
    write(OUT/"raw-candidate.json",{"tier":AUTHOR,"raw":raw,"raw_sha256":signature(raw)})
    story=lab.story_text(raw)
    if story in (prepared["baseline"],prepared["previous_candidate"]["story"]):
        raise ValueError("new candidate is an exact copy")
    candidate={"story":story,"story_sha256":signature(story),"words":whole.count_words(story),
               "model":local_model_id(AUTHOR),"model_sha256":MODELS[AUTHOR][2],
               "preflight_advisories":preflight_issues({"title":scope["topic"],"narration":whole.sentences(story)},scope["language"])}
    (OUT/"candidate.txt").write_text(story+"\n",encoding="utf8")
    team.save_bundle(OUT/"comparison-input.json",{"scope":scope,"candidate":candidate,
        "baseline":prepared["baseline"],"previous_candidate":prepared["previous_candidate"],
        "references":prepared["references"],"prepared_sha256":signature(prepared),
        "previous_data_sha256":prepared["previous_data_sha256"],"publication_ready":False})
    print("[DISCOVERY AUTHOR]",candidate["words"],"words",flush=True)

def restore_review(story,key,previous,directory):
    old=previous["reviews"][key]
    sha=signature(story)
    raw=read(directory/f"review-raw-{sha}.json")
    units={str(i+1):s for i,s in enumerate(whole.sentences(story))}
    rebuilt={**lab.review_result(raw,units),"model":"local:gptoss20b","story_sha256":sha}
    if old!=rebuilt:
        raise ValueError("saved audience review does not match exact story")
    return rebuilt

def evaluate():
    scope=lab.identity()
    bundle=team.load_bundle(Path("discovery-input")/"comparison-input.json",scope)
    prior=restore_prior(scope)
    if (bundle["previous_data_sha256"]!=OLD_DATA_SHA or bundle["baseline"]!=prior["baseline"]
        or bundle["previous_candidate"]!=prior["candidate"] or bundle["references"]!=prior["references"]):
        raise ValueError("comparison inputs differ from prior experiment")
    directory=Path("previous-reviews")
    previous=read(directory/"audience-comparison.json")
    if signature(previous)!=OLD_REVIEW_SHA:
        raise ValueError("previous review provenance mismatch")
    candidate=bundle["candidate"]
    if signature(candidate["story"])!=candidate["story_sha256"]:
        raise ValueError("new story hash mismatch")
    reviews={"baseline":restore_review(prior["baseline"],"baseline",previous,directory),
             "previous_candidate":restore_review(prior["candidate"]["story"],"candidate",previous,directory)}
    report={"scope":scope,"reviews":reviews,"state":"advisory_text_review",
            "reused_review_origin_run":ORIGIN_RUN,"actual_viewer_retention":None,"publication_ready":False}
    write(OUT/"audience-comparison.json",report)
    try:
        # Keep the SAME reviewer, same four dimensions and same references.
        # Save its raw output in the discovery artifact directory as well.
        lab.OUT=OUT
        reviews["discovery_candidate"]=lab.review(team.Local(),candidate["story"],scope,bundle["references"])
        old,new=reviews["baseline"],reviews["discovery_candidate"]
        report["delta_vs_video_story"]={k:new["dimensions"][k]["score"]-old["dimensions"][k]["score"] for k in lab.DIMENSIONS}
        report["weighted_delta_vs_video_story"]=new["weighted_score"]-old["weighted_score"]
    except Exception as exc:
        report["error"]=type(exc).__name__+": "+str(exc)[:240]
        write(OUT/"audience-comparison.json",report)
        raise
    write(OUT/"audience-comparison.json",report)

if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    stage=os.environ["PURFFLE_DISCOVERY_STAGE"]
    {"plan":plan,"generate":generate,"evaluate":evaluate}[stage]()
