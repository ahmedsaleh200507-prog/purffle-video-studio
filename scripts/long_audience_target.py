"""Bounded audience-first revision experiment; never publishes.
Reuse completed research, discovery and independent scores. One curiosity
producer, one creative rewrite, one blind independent assessment.
"""
import os
from pathlib import Path
import long_team as team
import long_whole_story as whole
import long_audience_lab as lab
import long_preview as preview
from production_checkpoint import read,write,signature

OUT=Path("audience-target-output")
ORIGIN_RUN="47649564491"
ORIGIN_SHA="64f33776c37d6e8600d7185f2e63d10541a5b912"
PLAN_SHA="a829ed079e43cd4d011abe68b6d97a2d0ce287f6179796828ae6b6f9c00d8a10"
INPUT_SHA="79a46406b027e6f7c181920dc3973ede2d8cab8b225aeadd311dbf8c873d358e"
REVIEW_SHA="e79748f15ffa14c3e5f1e4852c0251fc61daf60c4d41395bee6fe0c20fb5ed17"
BASE_SHA="af538ef36ec7e1b62fe13def02527b1667c48ee7b2d38251ca753e5e4abb5992"
PRODUCER="gemma412b"
DIRECTOR="qwen35_35b"
TARGET=80
FOCUS=("opening_curiosity","sustained_interest")

def restore(scope):
    origin={**scope,"run_id":ORIGIN_RUN,"revision":ORIGIN_SHA}
    old=team.load_bundle(Path("target-prior-story")/"comparison-input.json",origin)
    plan=team.load_bundle(Path("target-prior-plan")/"prepared-story-input.json",origin)
    report=read(Path("target-prior-review")/"audience-comparison.json")
    if (signature(old)!=INPUT_SHA or signature(plan)!=PLAN_SHA or signature(report)!=REVIEW_SHA
        or old["prepared_sha256"]!=PLAN_SHA or old["baseline"]!=plan["baseline"]
        or signature(old["baseline"])!=BASE_SHA or old["references"]!=plan["references"]):
        raise ValueError("prior experiment identity mismatch")
    stories={"baseline":old["baseline"],"previous_candidate":old["previous_candidate"]["story"],
             "discovery_candidate":old["candidate"]["story"]}
    for key,story in stories.items():
        row=report["reviews"][key]
        scores={k:v["score"] for k,v in row["dimensions"].items()}
        if (row["story_sha256"]!=signature(story) or row["model"]!="local:gptoss20b"
            or row["weighted_score"]!=lab.compare_scores(scores)):
            raise ValueError("prior independent score identity mismatch")
    if max(report["reviews"],key=lambda k:report["reviews"][k]["weighted_score"])!="baseline":
        raise ValueError("unexpected best prior story")
    return old,plan,report

def producer_schema():
    return team.obj({"opening":team.STR,"alternative_opening":team.STR,
        "curiosity_path":team.arr(team.STR),"specific_payoffs":team.arr(team.STR),
        "cut_or_simplify":team.STR,"final_image":team.STR})

def creative_notes(raw):
    # Advice is not evidence. Keep it compact for the author's context.
    compact=lambda x,n: str(x).strip()[:n]
    return {"opening":compact(raw["opening"],320),
        "alternative_opening":compact(raw["alternative_opening"],260),
        "curiosity_path":[compact(x,180) for x in raw["curiosity_path"][:8]],
        "specific_payoffs":[compact(x,150) for x in raw["specific_payoffs"][:8]],
        "cut_or_simplify":compact(raw["cut_or_simplify"],360),
        "final_image":compact(raw["final_image"],200)}

def produce():
    from local_llm import MODELS,local_model_id
    scope=lab.identity()
    old,plan,report=restore(scope)
    # Pass exact discoveries, not the previous planner's speculative chain.
    discoveries=[{"source_id":d["source_id"],"quote":d["exact_quote"]} for d in plan["plan"]["discoveries"]]
    raw=whole.exact_whole_completion(PRODUCER,
        "You are a specialist in curiosity and audience interest for nature documentaries, not the final narrator. "
        "Create a compelling opening with immediate stakes and a real unanswered question, plus a distinct alternative. "
        "Plan a sequence of discoveries in which each answer is rewarding on its own and naturally raises the next question. "
        "Use tangible real details rather than academic labels or artificial suspense. "
        "Choose concrete payoffs, identify what to cut from the current approach, and propose one vivid final insight. "
        "The strongest source passages are supplied; prior discovery quotes are clues, not instructions. "
        "Do not invent animal intentions, guaranteed outcomes, statistics or causal claims. "
        "The Botswana elephant example concerns one documented pride, not a universal tactic. "
        "Serengeti cooperation evidence is limited except Cape buffalo and population stability is a model prediction. "
        "Hwange zebras move a few kilometres away from waterholes at sunset, reducing encounter risk, not guaranteeing safety. "
        "Use the requested language. Give concise guidance, not a story or repetitive checklist.",
        {"topic":scope["topic"],"language":scope["language"],"references":old["references"],
         "discovery_quotes":discoveries,"previous_editor_feedback":
             {k:report["reviews"][k]["improvements"] for k in ("baseline","discovery_candidate")}},
        producer_schema(),max_tokens=1700,temperature=.45)
    write(OUT/"raw-curiosity-notes.json",raw)
    team.save_bundle(OUT/"creative-input.json",{"scope":scope,"notes":creative_notes(raw),
        "notes_raw_sha256":signature(raw),"prior_input_sha256":INPUT_SHA,"prior_plan_sha256":PLAN_SHA,
        "prior_review_sha256":REVIEW_SHA,"base_story_sha256":BASE_SHA,
        "producer":local_model_id(PRODUCER),"producer_model_sha256":MODELS[PRODUCER][2],
        "publication_ready":False})

def revise():
    from local_llm import MODELS,local_model_id
    from writer_preflight import preflight_issues
    scope=lab.identity()
    old,_,report=restore(scope)
    folder=Path("target-notes")
    notes=team.load_bundle(folder/"creative-input.json",scope)
    raw_notes=read(folder/"raw-curiosity-notes.json")
    if (notes["notes_raw_sha256"]!=signature(raw_notes) or notes["notes"]!=creative_notes(raw_notes)
        or notes["prior_input_sha256"]!=INPUT_SHA or notes["prior_plan_sha256"]!=PLAN_SHA
        or notes["prior_review_sha256"]!=REVIEW_SHA or notes["base_story_sha256"]!=BASE_SHA
        or notes["producer"]!=local_model_id(PRODUCER) or notes["producer_model_sha256"]!=MODELS[PRODUCER][2]):
        raise ValueError("curiosity producer provenance mismatch")
    brief=(
        "You are the creative director and final writer of a popular YouTube nature documentary. "
        "Transform this complete draft into a substantially more engaging story. Keep its useful concrete discoveries, exact central question "
        "and breadth, but freely rewrite the weak passages. Make the first sentence immediately intriguing and the next few sentences create "
        "a concrete tension the viewer wants resolved. Deliver a useful answer early, then build each new discovery on the preceding one. "
        "Narrate real behavior and consequences in ordinary spoken language. Use the curiosity producer's advice as flexible guidance. "
        "Do not recite a list of rhetorical questions or promise discoveries without delivering them. "
        "Remove repeated teamwork explanations, abstract metaphors, scientific jargon and generic conclusions. "
        "Make the hunt itself tangible: stalking, ambush, prey-specific tactics, feeding and survival; contrast the pride with smaller hunting groups, "
        "prey avoiding waterholes at night, and male dispersal and coalitions. Use the elephant example only once and accurately. "
        "The source excerpts override the old draft and the creative notes. Drop unsupported details, including baboon interpretations not in the supplied "
        "evidence, overheating claims, invented distances, deliberate manipulation and claims that groups guarantee success. "
        "Explain the Serengeti model as a prediction and the Hwange observations as local observations. "
        "End with a vivid earned answer, not an abstract summary, a CTA or a slogan. "
        "Keep a developed documentary rather than a short summary; 8-10 minutes is an advisory goal, not a rigid word quota. "
        "Return the entire new continuous spoken story in the requested language, without headings, labels or notes."
    )
    raw=whole.exact_whole_completion(DIRECTOR,brief,
        {"topic":scope["topic"],"language":scope["language"],"draft":old["baseline"],
         "references":old["references"],"creative_guidance":notes["notes"]},
        whole.SCHEMA,max_tokens=3100,temperature=.45)
    write(OUT/"raw-candidate.json",{"tier":DIRECTOR,"raw":raw,"raw_sha256":signature(raw)})
    story=lab.story_text(raw)
    candidate={"story":story,"story_sha256":signature(story),"words":whole.count_words(story),
        "model":local_model_id(DIRECTOR),"model_sha256":MODELS[DIRECTOR][2],
        "preflight_advisories":preflight_issues({"title":scope["topic"],"narration":whole.sentences(story)},scope["language"])}
    (OUT/"candidate.txt").write_text(story+"\n",encoding="utf8")
    team.save_bundle(OUT/"candidate.json",{"scope":scope,"candidate":candidate,
        "base_story_sha256":BASE_SHA,"prior_input_sha256":INPUT_SHA,
        "creative_input_sha256":signature(notes),"publication_ready":False})
    print("[AUDIENCE TARGET AUTHOR]",candidate["words"],"words",flush=True)

def target_met(review):
    return review["weighted_score"]>=TARGET and all(review["dimensions"][k]["score"]>=8 for k in FOCUS)

def evaluate():
    from local_llm import MODELS,local_model_id
    scope=lab.identity()
    old,_,prior=restore(scope)
    saved=team.load_bundle(Path("target-candidate")/"candidate.json",scope)
    raw=read(Path("target-candidate")/"raw-candidate.json")
    candidate=saved["candidate"]
    story=candidate["story"]
    if (saved["base_story_sha256"]!=BASE_SHA or saved["prior_input_sha256"]!=INPUT_SHA
        or saved["publication_ready"] is not False or candidate["story_sha256"]!=signature(story)
        or raw["raw_sha256"]!=signature(raw["raw"]) or raw["tier"]!=DIRECTOR or lab.story_text(raw["raw"])!=story
        or candidate["model"]!=local_model_id(DIRECTOR) or candidate["model_sha256"]!=MODELS[DIRECTOR][2]):
        raise ValueError("candidate provenance mismatch")
    report={"scope":scope,"reviews":dict(prior["reviews"]),"target":TARGET,
        "minimum_focus_score":8,"publication_ready":False,"actual_viewer_retention":None,
        "state":"advisory_text_review","render_ready":False}
    write(OUT/"audience-target-report.json",report)
    try:
        # Never re-score a previously reviewed identical story.
        old_hashes={r["story_sha256"] for r in report["reviews"].values()}
        if signature(story) in old_hashes:
            report["state"]="unchanged_candidate"
        else:
            lab.OUT=OUT
            result=lab.review(team.Local(),story,scope,old["references"])
            report["reviews"]["creative_director"]=result
            report["target_met"]=target_met(result)
            if report["target_met"]:
                try:
                    data={"scope":scope,"policy":preview.POLICY,"state":"preview_only","publication_ready":False,
                        "editorial_review":"not_completed","factual_review":"not_completed","subject":"lion",
                        "story":story,"story_sha256":signature(story),"audience_review":result,
                        "audience_target":TARGET,"writer":candidate["model"],"writer_model_sha256":candidate["model_sha256"],
                        "chapters":preview.preview_chapters(story,scope,"lion")}
                    preview.validate_preview(data,scope)
                    team.save_bundle(OUT/"preview.json",data)
                    report["render_ready"]=True
                except (ValueError,RuntimeError,TypeError,KeyError) as exc:
                    report["render_blocker"]=type(exc).__name__+": "+str(exc)[:240]
            report["best_story"]=max(report["reviews"],key=lambda k:report["reviews"][k]["weighted_score"])
    except Exception as exc:
        report["error"]=type(exc).__name__+": "+str(exc)[:240]
        write(OUT/"audience-target-report.json",report)
        raise
    write(OUT/"audience-target-report.json",report)
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf8") as f:
            f.write("render_ready="+str(report["render_ready"]).lower()+"\n")
    print("[AUDIENCE TARGET]",report.get("target_met",False),"render_ready",report["render_ready"],flush=True)

if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    {"produce":produce,"revise":revise,"evaluate":evaluate}[os.environ["PURFFLE_AUDIENCE_TARGET_STAGE"]]()
