"""Viewer-first re-rating of the four completed long documentary scripts.
No new generation, no render, no change to the original independent ratings.
"""
import os
from pathlib import Path
import long_team as team
import long_whole_story as whole
import long_audience_lab as lab
from production_checkpoint import read,write,signature

OUT=Path("viewer-review-output")
POLICY="viewer-first-v1"
WEIGHTS={"attention":30,"sustained_curiosity":30,"storytelling":25,"surprising_information":10,"memorable_payoff":5}
RUBRIC=(
    "Imagine choosing to watch a popular nature documentary on YouTube for enjoyment and discovery, not attending a lecture. "
    "attention: do the very first spoken words and the next roughly thirty seconds make you want to stay? A surprising true observation, "
    "a vivid event or an intriguing question can be equally effective. Do not demand a question format or a particular hook template. "
    "sustained_curiosity: after the opening, how often are there fresh, rewarding discoveries and natural reasons to keep listening? "
    "Does each answer create interest in the next development? Identify where interest drops, rather than counting rhetorical questions. "
    "storytelling: judge effortless spoken language, concrete action, real stakes, emotional engagement and natural transitions. "
    "Reward a story that can be followed by an ordinary curious viewer. Penalize lecture-like exposition, jargon, repetitive abstractions and padding "
    "when they harm the experience; do not penalize short or long stories merely for their length. "
    "surprising_information: judge how interesting and distinctive the actual relevant discoveries are, not the number of facts, technical terms or citations. "
    "Do not give credit for invented details or unsupported hype. "
    "memorable_payoff: does the ending deliver an earned, vivid, satisfying insight rather than a generic recap or slogan? "
    "Factual reliability is a separate concern to record, not an academic writing-style requirement. "
    "Do not reward citations, formal vocabulary, scientific-paper structure, or repeated qualifications for their own sake. "
    "Flag material factual concerns separately using the supplied excerpts; absence of spoken citations is not a defect. "
    "Assess the complete spoken story, not imagined visuals, sound, thumbnail, or actual retention. "
    "Score independently: 1-3 fundamentally weak, 4-5 substantial problems, 6-7 adequate but not consistently engaging, "
    "8 strong, 9 excellent, 10 exceptional. Do not force any score or consider a passing target. "
    "Give a short reason anchored to an actual sentence in every dimension; identify the opening and one real interest drop when present. "
    "Offer practical changes to make the story more gripping without rewriting it. Return only the requested JSON."
)
# Shared author guidance for future viewer-first writing experiments.
AUTHOR_BRIEF=(
    "Tell a story, do not teach a lesson. Begin with a concrete surprising real detail that the listener immediately wants to understand. "
    "Offer a satisfying answer early and let it naturally open another discovery. Build the narrative with vivid action, "
    "choices, consequences and interesting contrasts in everyday spoken language. Make discoveries rather than lists of information. "
    "Academic, formal, textbook-like and unnecessarily difficult narration is prohibited. Speak naturally to a curious viewer, not a specialist: use everyday words, short clear sentences, concrete examples, action and consequences. Do not recite definitions, research methods, citations, technical classifications or abstract explanations. If a necessary technical term cannot be avoided, immediately explain it in ordinary language through a concrete example. Simplify the wording, never distort the facts. Every passage should give the viewer a reason to keep listening. "
    "Use scientific evidence as the foundation, not a lecture format; never invent facts, numbers, animal intentions or guaranteed outcomes. "
    "No filler to hit a duration, no forced question template, no empty suspense, no redundant recap. Finish with one memorable insight."
)

def weighted_score(scores):
    if set(scores)!=set(WEIGHTS) or any(type(v) is not int or not 1<=v<=10 for v in scores.values()):
        raise ValueError("invalid viewer dimensions")
    return sum(WEIGHTS[k]*scores[k] for k in WEIGHTS)/10

def review_result(raw,units):
    if set(raw.get("dimensions",{}))!=set(WEIGHTS):
        raise ValueError("missing viewer dimensions")
    dimensions={}
    for key in WEIGHTS:
        row=raw["dimensions"][key]
        score=int(row["score"])
        anchor=row["sentence_id"]
        if anchor not in units or not 1<=score<=10 or not row["reason"].strip():
            raise ValueError("invalid grounded viewer rating")
        dimensions[key]={"score":score,"reason":row["reason"],"sentence_id":anchor,
                         "actual_sentence":units[anchor]}
    return {"dimensions":dimensions,"weighted_score":weighted_score({k:v["score"] for k,v in dimensions.items()}),
            "improvements":raw["improvements"],"factual_concerns":raw["factual_concerns"],
            "scope":"text-only editorial opinion; not measured retention or factual approval"}

def restore(scope):
    dscope={**scope,"run_id":"47649564491","revision":"64f33776c37d6e8600d7185f2e63d10541a5b912"}
    cscope={**scope,"run_id":"47653672983","revision":"50a24a2b5c92859ce1f5baea30c0231412238563"}
    old=team.load_bundle(Path("viewer-prior-discovery")/"comparison-input.json",dscope)
    latest=team.load_bundle(Path("viewer-prior-target")/"candidate.json",cscope)
    if signature(old)!="79a46406b027e6f7c181920dc3973ede2d8cab8b225aeadd311dbf8c873d358e" or signature(latest)!="d905c2743d6c9f4ec9221f4ed9eb7793fd99402d8a255aff26ac1a44ababf863":
        raise ValueError("pinned completed story bundle mismatch")
    stories={"baseline":old["baseline"],"gemma":old["previous_candidate"]["story"],
             "discovery":old["candidate"]["story"],"creative_director":latest["candidate"]["story"]}
    expected={"baseline":"af538ef36ec7e1b62fe13def02527b1667c48ee7b2d38251ca753e5e4abb5992",
              "gemma":"7bf2335bbf073f463689f508eda52a52e3f16b72c7d29aedec3725e54d24fc57",
              "discovery":"267d31168c19141220e1e2a7df1b40c4c48c69d380a0346df79820a57a9868c5",
              "creative_director":"c88af3dedd34b6f4881a10f794c873371562f66010f9b67466052a754309f923"}
    if {k:signature(v) for k,v in stories.items()}!=expected:
        raise ValueError("exact story hash mismatch")
    return stories,old["references"]

def review(llm,story,scope,refs):
    from cloud_model_router import model_role
    from local_llm import MODELS,local_model_id
    units={str(i+1):s for i,s in enumerate(whole.sentences(story))}
    dimension=team.obj({"score":team.enum([str(i) for i in range(1,11)]),
                       "sentence_id":team.enum(units),"reason":team.STR})
    schema=team.obj({"dimensions":team.obj({k:dimension for k in WEIGHTS}),
                    "improvements":team.STR,"factual_concerns":team.STR})
    with model_role("creative_reviewer",exclude={local_model_id(t) for t in MODELS if t!="gptoss20b"}) as role:
        raw=llm.complete_json(RUBRIC,{"topic":scope["topic"],"language":scope["language"],
                               "story_sentences":units,"references":refs},schema,max_tokens=1800)
    if role["accepted"]!=["local:gptoss20b"]:
        raise RuntimeError("independent local reviewer unavailable")
    write(OUT/("review-raw-"+signature(story)+".json"),raw)
    return {**review_result(raw,units),"model":"local:gptoss20b",
            "model_sha256":MODELS["gptoss20b"][2],"story_sha256":signature(story),
            "rubric":POLICY}

def main():
    OUT.mkdir(exist_ok=True)
    scope=lab.identity()
    stories,refs=restore(scope)
    report={"scope":scope,"policy":POLICY,"weights":WEIGHTS,"rubric":RUBRIC,
            "author_guidance":AUTHOR_BRIEF,"source_story_hashes":{k:signature(v) for k,v in stories.items()},
            "reviews":{},"errors":{},"publication_ready":False,"actual_viewer_retention":None,
            "state":"viewer_review_in_progress"}
    write(OUT/"viewer-comparison.json",report)
    for key,story in stories.items():
        try:
            report["reviews"][key]=review(team.Local(),story,scope,refs)
            print("[VIEWER SCORE]",key,report["reviews"][key]["weighted_score"],flush=True)
        except Exception as exc:
            report["errors"][key]=type(exc).__name__+": "+str(exc)[:240]
        write(OUT/"viewer-comparison.json",report)
    report["state"]="complete" if not report["errors"] else "partial_review"
    report["ranking"]=sorted(report["reviews"],key=lambda k:report["reviews"][k]["weighted_score"],reverse=True)
    report["target_80_met"]=[k for k in report["ranking"] if report["reviews"][k]["weighted_score"]>=80
                             and all(report["reviews"][k]["dimensions"][d]["score"]>=8
                                     for d in ("attention","sustained_curiosity"))]
    write(OUT/"viewer-comparison.json",report)
    if report["errors"]:
        raise RuntimeError("one or more ratings incomplete; completed ratings saved")

if __name__=="__main__":
    main()
