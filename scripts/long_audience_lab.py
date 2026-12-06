"""Isolated audience-first long-story experiment; never publishes or renders.

One fresh local author generation, followed by two independent same-rubric
reviews. Preserve the existing real-video narration and every new output
even if the advisory scores are low. No automatic rewriting loop.
"""
import json
import os
from pathlib import Path
import long_team as team
import long_whole_story as whole
from production_checkpoint import read,write,signature

OUT=Path("audience-lab-output")
DIMENSIONS={
    "opening_curiosity":30,
    "storytelling":25,
    "information_richness":20,
    "sustained_interest":25,
}
RUBRIC=(
    "opening_curiosity: Does the first spoken sentence immediately present a specific intriguing fact or tension? "
    "Does the first 30 seconds give a meaningful clue and a reason to keep listening, without hype? "
    "storytelling: Is the complete narration a natural, vivid, coherent story with stakes, causal transitions, "
    "accessible spoken language, and an earned final answer rather than a textbook lecture? "
    "information_richness: Does the story give distinct, concrete, relevant, surprising discoveries and real examples "
    "that explain the exact topic, with appropriate qualifications instead of generic claims? "
    "sustained_interest: Does each successive passage offer a fresh discovery, complication, question or payoff, "
    "resolve earlier curiosity naturally, avoid long abstract stretches and repeated points, and finish memorably?"
)
AUTHOR_BRIEF=(
    "Write one original, compelling spoken YouTube nature documentary answering the exact question. "
    "Begin immediately with a surprising concrete fact, observation or contradiction from the evidence; "
    "no 'you might assume', generic introduction, taxonomy or empty promise. Offer a useful clue early, "
    "then let each answer naturally open the next interesting question. Write for someone listening, not reading an article. "
    "Build tension through real choices and consequences, contrasting what an animal can do with what it must do to survive. "
    "Use vivid specific examples, accessible everyday words, varied sentence rhythm, and clear cause-and-effect. "
    "Every substantial passage should reveal something new that matters to the central question. "
    "Academic, formal, textbook-like and unnecessarily difficult narration is prohibited. Speak naturally to a curious viewer, not a specialist: use everyday words, short clear sentences, concrete examples, action and consequences. Do not recite definitions, research methods, citations, technical classifications or abstract explanations. If a necessary technical term cannot be avoided, immediately explain it in ordinary language through a concrete example. Simplify the wording, never distort the facts. Every passage should give the viewer a reason to keep listening. "
    "Explain unfamiliar scientific ideas simply without academic jargon. Avoid lists of unrelated facts, repeated metaphors, "
    "unnecessary conservation tangents, generic morals, artificial suspense or claims about an animal's hidden intentions. "
    "Use the supplied evidence; never invent numbers, events, or guarantees. Local studies are local and models are predictions. "
    "Keep the most relevant concrete discoveries and let the final answer resolve the opening tension with a new insight. "
    "Aim for a substantial roughly 8-10 minute documentary if the material warrants it; duration is advisory, never pad. "
    "Return only the full continuous narration in the requested language as the story JSON string, without headings or notes."
)

def story_text(raw):
    if not isinstance(raw,dict) or set(raw)!={"story"} or not isinstance(raw["story"],str):
        raise ValueError("missing complete story")
    story=whole.canonical(raw["story"])
    if not story or story[-1] not in '.!?\u201d\u2019"':
        raise ValueError("incomplete story")
    return story

def compare_scores(scores):
    if set(scores)!=set(DIMENSIONS) or any(type(v)!=int or not 1<=v<=10 for v in scores.values()):
        raise ValueError("invalid audience score")
    return sum(DIMENSIONS[k]*v for k,v in scores.items())/10

def review_result(raw,units):
    if set(raw.get("dimensions",{}))!=set(DIMENSIONS):
        raise ValueError("missing audience review dimensions")
    result={}
    for key in DIMENSIONS:
        row=raw["dimensions"][key]
        score=int(row["score"])
        anchor=row["sentence_id"]
        if anchor not in units or not 1<=score<=10 or not row["reason"].strip():
            raise ValueError("invalid grounded review")
        result[key]={"score":score,"reason":row["reason"],"sentence_id":anchor,
                     "actual_sentence":units[anchor]}
    return {"dimensions":result,"weighted_score":compare_scores({k:v["score"] for k,v in result.items()}),
            "improvements":raw["improvements"],"factual_concerns":raw["factual_concerns"],
            "scope":"text-only model opinion; not measured audience retention or factual approval"}

def review(llm,story,identity,refs):
    from cloud_model_router import model_role
    from local_llm import MODELS,local_model_id
    units={str(i+1):s for i,s in enumerate(whole.sentences(story))}
    dimension=team.obj({"score":team.enum([str(i) for i in range(1,11)]),
                        "sentence_id":team.enum(units),"reason":team.STR})
    schema=team.obj({"dimensions":team.obj({k:dimension for k in DIMENSIONS}),
                    "improvements":team.STR,"factual_concerns":team.STR})
    with model_role("creative_reviewer",exclude={local_model_id(t) for t in MODELS if t!="gptoss20b"}) as role:
        raw=llm.complete_json(
            "Independently assess the complete spoken story as a YouTube documentary audience editor. "
            +RUBRIC+
            " Score each dimension independently: 1-3 fundamentally weak, 4-5 substantial problems, "
            "6-7 adequate, 8 strong, 9 excellent, 10 exceptional. Do not inflate ratings or apply a passing target. "
            "Anchor each reason in an actual sentence ID and evaluate the full narrative, not just that one sentence. "
            "Give concrete improvement advice and identify possible factual concerns separately. "
            "Do not penalize absence of academic citations or assume an author's identity. "
            "No visual, audio or actual viewer-retention claims. This is editorial advice, not a complete factual audit.",
            {"topic":identity["topic"],"language":identity["language"],"story_sentences":units,
             "references":refs},schema,max_tokens=1600)
    if role["accepted"]!=["local:gptoss20b"]:
        raise RuntimeError("independent GPT-OSS review unavailable")
    write(OUT/("review-raw-"+signature(story)+".json"),raw)
    return {**review_result(raw,units),"model":"local:gptoss20b","story_sha256":signature(story)}

def identity():
    from long_batch_slot import parse_long_slot
    language,topic=parse_long_slot(os.environ["LONG_SLOT_TOPIC"])
    return team.scope(topic,language)

def generate():
    from local_llm import MODELS,local_model_id
    from long_preview import prepare
    from writer_preflight import preflight_issues
    scope=identity()
    origin={**scope,"run_id":"47518386657","revision":"390e1e21541acd532f69e3738050795eb202260f"}
    data=team.load_bundle(Path("long-stage-input")/"research.json",origin)
    if signature(data)!=os.environ["PURFFLE_AUDIENCE_RESEARCH_SHA"]:
        raise ValueError("research checkpoint hash mismatch")
    baseline=prepare(os.environ["PURFFLE_PREVIEW_RECOVERY"],scope)
    baseline_story=baseline["story"]
    write(OUT/"baseline.json",{"story":baseline_story,"story_sha256":signature(baseline_story),
                               "source_run":47604261533,"publication_ready":False})
    (OUT/"baseline.txt").write_text(baseline_story+"\n",encoding="utf8")
    payload=whole.writer_reference_payload(data)
    # This experiment explicitly uses the already retrieved lion evidence,
    # including the full local-observation qualifications when they matter.
    selected={"ref-1","ref-2","ref-4","ref-6"}
    payload["references"]=[{k:s[k] for k in ("id","title","excerpt")}
                           for s in data["sources"] if s["id"] in selected]
    if {s["id"] for s in payload["references"]}!=selected:
        raise ValueError("missing pinned research reference")
    payload["creative_direction"]=(
        "Use the speed-versus-patience tension as one possible hook, not mandatory wording. "
        "Make the hunt itself tangible: stalking, different prey tactics, the documented Botswana elephant calf example, "
        "pride social benefits, why Serengeti prides split into small hunting groups, and the surprising zebra timing near waterholes in Hwange. "
        "Also give the male coalition and dispersal challenge a human-accessible explanation. "
        "Ref-4: limited evidence of cooperative hunting in Serengeti outside Cape buffalo; stability is a model prediction. "
        "Ref-6: zebras move away from waterholes at sunset, reducing encounter risk, not guaranteeing safety. "
        "Do not generalize one pride's elephant behavior or make a claim of deliberate manipulation. "
        "Choose the strongest real discoveries and build a story, not a checklist."
    )
    tier="gemma412b"
    raw=whole.exact_whole_completion(tier,AUTHOR_BRIEF,payload,whole.SCHEMA,max_tokens=4100,temperature=.45)
    write(OUT/"raw-candidate.json",{"tier":tier,"raw":raw,"raw_sha256":signature(raw)})
    story=story_text(raw)
    if story==baseline_story:
        raise ValueError("candidate copied the old story")
    candidate={"story":story,"story_sha256":signature(story),"words":whole.count_words(story),
               "model":local_model_id(tier),"model_sha256":MODELS[tier][2],
               "preflight_advisories":preflight_issues({"title":scope["topic"],"narration":whole.sentences(story)},scope["language"])}
    (OUT/"candidate.txt").write_text(story+"\n",encoding="utf8")
    team.save_bundle(OUT/"comparison-input.json",{"scope":scope,"baseline":baseline_story,
        "baseline_sha256":signature(baseline_story),"candidate":candidate,"references":payload["references"],
        "research_sha256":signature(data),"state":"audience_experiment_only","publication_ready":False})
    print("[AUDIENCE AUTHOR] new complete story",candidate["words"],"words",flush=True)

def evaluate():
    scope=identity()
    bundle=team.load_bundle(Path("audience-lab-input")/"comparison-input.json",scope)
    candidate=bundle["candidate"]
    stories={"baseline":bundle["baseline"],"candidate":candidate["story"]}
    if (signature(stories["baseline"])!=bundle["baseline_sha256"]
        or signature(stories["candidate"])!=candidate["story_sha256"]
        or stories["baseline"]==stories["candidate"] or bundle.get("publication_ready") is not False):
        raise ValueError("comparison story identity mismatch")
    # Same reviewer, same rubric, independent requests with no candidate labels.
    # Preserve whichever review succeeds; no automatic regeneration.
    llm=team.Local()
    report={"scope":scope,"reviews":{},"errors":{},"publication_ready":False,
            "state":"advisory_text_review","actual_viewer_retention":None}
    refs=bundle["references"]
    for key,story in stories.items():
        try:
            report["reviews"][key]=review(llm,story,scope,refs)
        except (RuntimeError,ValueError,TypeError,KeyError,OSError) as exc:
            report["errors"][key]=type(exc).__name__+": "+str(exc)[:240]
        write(OUT/"audience-comparison.json",report)
    if set(report["reviews"])==set(stories):
        old,new=(report["reviews"][k] for k in ("baseline","candidate"))
        report["delta"]={k:new["dimensions"][k]["score"]-old["dimensions"][k]["score"] for k in DIMENSIONS}
        report["weighted_delta"]=new["weighted_score"]-old["weighted_score"]
    write(OUT/"audience-comparison.json",report)
    if report["errors"]:
        raise RuntimeError("audience comparison incomplete; author output remains saved")

if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    stage=os.environ["PURFFLE_AUDIENCE_STAGE"]
    if stage=="generate":
        generate()
    elif stage=="evaluate":
        evaluate()
    else:
        raise ValueError("unknown audience experiment stage")
