"""Opt-in three-documentary preview: unique licensed moving footage.
Provider ID and exact bytes are excluded across all videos. Multi-frame
perceptual comparisons catch likely re-encodes, not every possible edit.
No change to the ordinary long or Shorts path.
"""
import os
import re
from pathlib import Path
from production_checkpoint import read,write,signature

POLICY="unique-documentary-batch-v1"
TOPICS={
    "lion":"How do lions hunt and survive in the wild?",
    "space":"How do astronauts live and work in space?",
    "cars":"How does a car turn engine power into motion?",
}
SUBJECTS={"lion":"lion","space":"astronaut","cars":"car"}
ORDER=("lion","space","cars")

def enabled():
    return os.getenv("PURFFLE_LONG_UNIQUE_BATCH")=="1"

def relaxed():
    return enabled() and os.getenv("PURFFLE_LEARNED_BATCH")=="1" and os.getenv("PURFFLE_LONG_RELAXED_PREVIEW")=="1"

def fingerprint(frames):
    from PIL import Image
    out=[]
    for frame in frames:
        p=list(frame.convert("L").resize((9,8),Image.Resampling.LANCZOS).getdata())
        bits=0
        for y in range(8):
            for x in range(8):
                bits=(bits<<1)|int(p[y*9+x]>p[y*9+x+1])
        out.append(f"{bits:016x}")
    return tuple(out)

def similar(a,b):
    # Two distinct sampled frames must agree, not a single generic frame.
    if len(a)!=3 or len(b)!=3:
        return False
    pairs=[(i,j) for i,x in enumerate(a) for j,y in enumerate(b)
           if (int(x,16)^int(y,16)).bit_count()<=6]
    return any(i!=k and j!=l and a[i]!=a[k] and b[j]!=b[l]
               for i,j in pairs for k,l in pairs)

def collision(seen,source,id_,sha,fp):
    return ((str(source),str(id_)) in seen or ("sha256",sha) in seen
            or any(similar(fp,k[1]) for k in seen if k[0]=="frame_dhash"))

def remember(seen,c):
    seen.update(((str(c["source"]),str(c["id"])),("sha256",c["sha256"]),
                 ("frame_dhash",tuple(c["frame_dhash"]))))

def validate_credits(rows,prior=()):
    seen=set()
    for c in prior:
        remember(seen,c)
    own={}
    for c in rows:
        fp=c.get("frame_dhash",[])
        if (c.get("media_type")!="video" or c.get("visual_check")!="local_clip_screening"
            or ((c.get("reused") or c.get("preview_reuse")) and not relaxed())
            or not c.get("source") or c.get("id") is None
            or not re.fullmatch(r"[a-f0-9]{64}",str(c.get("sha256","")))
            or len(fp)!=3 or any(not re.fullmatch(r"[a-f0-9]{16}",str(x)) for x in fp)):
            raise ValueError("unique batch credit is incomplete or reused")
        key=(str(c["source"]),str(c["id"]))
        proof=(c["sha256"],tuple(fp))
        if collision(seen,c["source"],c["id"],c["sha256"],tuple(fp)):
            if not (relaxed() and c.get("reused") is True and own.get(key)==proof):
                raise ValueError("duplicate source, exact media, or likely repeated frames")
        elif c.get("reused") or c.get("preview_reuse"):
            raise ValueError("reuse has no earlier matching credit in this video")
        own[key]=proof
        remember(seen,c)
    return seen

def slot():
    s=os.environ["PURFFLE_BATCH_SLOT"]
    if s not in TOPICS:
        raise ValueError("unknown batch slot")
    return s

def previous():
    s=slot()
    path=Path(os.environ.get("PURFFLE_BATCH_PRIOR_LEDGER","batch-prior/ledger.json"))
    if s=="lion":
        if path.exists():
            raise ValueError("first video must begin with empty batch ledger")
        return {"policy":POLICY,"run_id":os.environ["GITHUB_RUN_ID"],
                "revision":os.environ["GITHUB_SHA"],"slots":[],"credits":[]}
    envelope=read(path)
    data=envelope["data"]
    if (signature(data)!=envelope["sha256"] or data["policy"]!=POLICY
        or data["run_id"]!=os.environ["GITHUB_RUN_ID"] or data["revision"]!=os.environ["GITHUB_SHA"]
        or data["slots"]!=list(ORDER[:ORDER.index(s)])):
        raise ValueError("previous batch ledger integrity or identity mismatch")
    validate_credits(data["credits"])
    return data

def export_ledger():
    old=previous()
    p=Path("long_video_output/result/credits.json")
    rows=read(p) if p.is_file() else []
    validate_credits(rows,old["credits"])
    # Carry all completed chapter selections even if a later chapter failed.
    keys=("source","id","sha256","frame_dhash","media_type","visual_check","reused")
    compact=[{**{k:c[k] for k in keys},"batch_slot":slot()} for c in rows if not c.get("reused")]
    data={**old,"slots":[*old["slots"],slot()],"credits":[*old["credits"],*compact]}
    write(Path("batch-ledger")/"ledger.json",{"sha256":signature(data),"data":data})
    print("[UNIQUE BATCH LEDGER]",slot(),len(rows),"new clips;",len(data["credits"]),"total",flush=True)

def metadata_ok(subject,text):
    if subject=="lion":
        return not re.search(r"\b(?:sea[ -]?lions?|mountain[ -]?lions?|pumas?|cougars?|leopards?|cheetahs?|jaguars?|statues?|sculptures?|toys?|zoos?|zoological|captive)\b",text,re.I)
    return not re.search(r"\b(?:cartoon|cgi|3d render|computer animation|animated illustration|toy model)\b",text,re.I)

def subject_guard(frames,subject,matcher):
    """Target the actual false positives seen in the lion preview."""
    if subject!="lion":
        return
    prompts=[
        "Real African lion Panthera leo with tawny fur, in natural wildlife camera footage.",
        "Real African lioness or male lion in the wild.",
        "A puma or cougar or mountain lion, not an African lion.",
        "A leopard, jaguar or cheetah with spotted fur.",
        "A sea lion or seal on ice or in water.",
        "A lion statue, sculpture, toy, drawing or zoo exhibit.",
    ]
    rows=matcher._similarities(frames,prompts)
    if len(rows)!=3 or sum(max(x[:2])>max(x[2:]) for x in rows)<2:
        raise ValueError("lion-specific frame comparison failed")

def themes(chapter,batch_slot):
    """Primary visible object plus relevant supporting B-roll; no unrelated filler."""
    narration=chapter["narration"].casefold()
    pairs=[(chapter["visual_subject"],chapter["visual_search_query"])]
    def add(subject,*queries):
        pairs.extend((subject,q) for q in queries)
    if batch_slot=="lion":
        if "zebra" in narration:
            add("zebra","zebra herd savanna","zebra walking grassland")
        if "buffalo" in narration:
            add("buffalo","african buffalo herd savanna")
        if "elephant" in narration:
            add("elephant","african elephant herd wild")
        if "pride" in narration or "cub" in narration:
            add("lion","lion pride savanna","lion cubs wild")
        if "hunt" in narration or "ambush" in narration or "stalk" in narration:
            add("lion","lion stalking wildlife","lioness hunting savanna")
        add("lion","african lion wildlife","lion walking savanna","lioness grassland",
            "wild lion close up","lion male mane","lion resting wild","lion roaring")
    elif batch_slot=="space":
        if "earth" in narration or "orbit" in narration or "window" in narration:
            add("earth","earth from space real footage","earth from space station")
        if "rocket" in narration or "launch" in narration or "return" in narration:
            add("rocket","real rocket launch","rocket liftoff NASA")
        if "station" in narration:
            add("space station","international space station exterior","space station orbit footage")
        add("astronaut","astronaut inside space station","astronaut floating microgravity",
            "astronaut exercise space station","astronaut spacewalk","astronaut working NASA",
            "astronaut eating space","astronaut")
    else:
        if "engine" in narration or "piston" in narration or "combustion" in narration:
            add("engine","car engine running","car engine under hood","automotive engine workshop")
        if "wheel" in narration or "tire" in narration or "tyre" in narration:
            add("car","car wheel driving close up","car tires road")
        if "gear" in narration or "transmission" in narration:
            add("car","car gear shift driver","car manual transmission")
        if "brak" in narration:
            add("car","car braking road","car brake workshop")
        add("car","car driving road","car interior driver","car on highway","car engine bay",
            "car mechanic workshop","car wheel close up","automobile driving")
    return list(dict.fromkeys(pairs))

def chapters(story,identity,batch_slot):
    import long_whole_story as whole
    if batch_slot not in TOPICS or identity["topic"]!=TOPICS[batch_slot] or identity["language"]!="en":
        raise ValueError("batch topic or language mismatch")
    if whole.canonical(story)!=story:
        raise ValueError("noncanonical narration")
    blocks=whole.partition_story(story,"en")
    result=[]
    for i,block in enumerate(blocks):
        seed={"visual_subject":SUBJECTS[batch_slot],"visual_search_query":{
            "lion":"african lion wildlife","space":"astronaut working space station",
            "cars":"car driving road"}[batch_slot],"narration":block}
        # Search the chapter's relevant details first, broad verified subject later.
        from long_batch_lessons import enabled as learned_enabled,extra_themes
        options=extra_themes(seed,batch_slot) if learned_enabled() else themes(seed,batch_slot)
        subject,query=options[0] if learned_enabled() else options[1] if len(options)>1 else options[0]
        result.append({"title":f"{batch_slot} footage {i+1}","visual_subject":subject,
                       "visual_search_query":query,"narration":block})
    return result

def prepare():
    import long_team as team
    import long_whole_story as whole
    import long_preview as preview
    import long_audience_lab as lab
    from local_llm import MODELS,local_model_id
    s=slot()
    identity=team.scope(TOPICS[s],"en")
    previous()  # Never begin without the required global exclusion ledger.
    out=Path("batch-preview")
    out.mkdir(exist_ok=True)
    from long_batch_lessons import enabled as learned_enabled,write_story
    if learned_enabled():
        story,provenance=write_story(s,identity,out)
    elif s=="lion":
        recovered=preview.prepare("long-preview-input",identity)
        story=recovered["story"]
        provenance={"source_run":recovered["source_run"],"story_sha256":signature(story),
                    "revision_author":recovered["revision_author"]}
    else:
        from science_sources import discover_evidence
        queries={
            "space":("International Space Station","Life aboard the International Space Station","Space food","Microgravity"),
            "cars":("Automobile engine","Internal combustion engine","Automotive transmission","Differential automotive","Tire"),
        }[s]
        refs=[]
        urls=set()
        for query in queries:
            try:
                evidence=discover_evidence(query,"en",live_only=True)
                for src in team.sources_from(evidence,"r-",3):
                    if src["url"] not in urls and len(src["excerpt"].strip())>=120:
                        urls.add(src["url"])
                        refs.append({**src,"id":f"ref-{len(refs)+1}","excerpt":src["excerpt"][:1400]})
            except (RuntimeError,ValueError,OSError) as exc:
                print("[BATCH RESEARCH]",query,type(exc).__name__,flush=True)
            if len(refs)>=5:
                break
        refs=refs[:5]
        if not refs:
            raise RuntimeError("no retrieved reference text for this topic")
        write(out/"research.json",refs)
        tier="qwen35_35b"
        raw=whole.exact_whole_completion(tier,
            "Write ONE engaging, original spoken YouTube documentary in English, not a lecture. "
            "Open on a specific surprising real observation or question and answer it early, then keep the viewer discovering new things. "
            "Use vivid examples, simple everyday language, meaningful consequences and natural transitions. "
            "Academic, formal, textbook-like and unnecessarily difficult narration is prohibited. Speak naturally to a curious viewer, not a specialist: use everyday words, short clear sentences, concrete examples, action and consequences. Do not recite definitions, research methods, citations, technical classifications or abstract explanations. If a necessary technical term cannot be avoided, immediately explain it in ordinary language through a concrete example. Simplify the wording, never distort the facts. Every passage should give the viewer a reason to keep listening. "
            "Avoid repetitive abstractions, academic jargon and padding. Use only supportable facts; do not invent statistics, quotes, events or guarantees. "
            "Answer the central question fully. Aim at roughly 1300-1600 words, but prioritize interest over exact length. "
            "Return the entire continuous narration in the story JSON string, no headings or notes.",
            {"topic":identity["topic"],"language":"en","references":refs},
            whole.SCHEMA,max_tokens=3500,temperature=.45)
        write(out/"raw-story.json",raw)
        story=lab.story_text(raw)
        provenance={"writer":local_model_id(tier),"writer_model_sha256":MODELS[tier][2],
                    "raw_sha256":signature(raw),"research_sha256":signature(refs)}
    data={"scope":identity,"policy":preview.POLICY,"state":"preview_only",
          "publication_ready":False,"editorial_review":"not_completed","factual_review":"not_completed",
          "subject":SUBJECTS[s],"story":story,"story_sha256":signature(story),
          "batch_policy":POLICY,"batch_slot":s,"narration_provenance":provenance,
          "chapters":chapters(story,identity,s)}
    (out/"narration.txt").write_text(story+"\n",encoding="utf8")
    preview.validate_preview(data,identity)
    team.save_bundle(out/"preview.json",data)
    print("[BATCH STORY]",s,whole.count_words(story),"words; no score veto",flush=True)

if __name__=="__main__":
    import sys
    {"prepare":prepare,"ledger":export_ledger}[sys.argv[1]]()
