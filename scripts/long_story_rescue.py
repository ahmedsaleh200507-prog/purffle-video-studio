"""Long-only source-led story recovery.

Keep the completed blind writer selection, but don't force the selected writer
to fit a repetitive planning outline. Seven story beats, fourteen technical
segments. Every segment is assigned a distinct real passage before revision.
No change to the Shorts policy, the 85/100 editorial gate, or final factual QA.
"""
import os
import re
from pathlib import Path
from production_checkpoint import read,write,signature

def recover_seed(team,directory,research_data,items,ranking,ranked):
    """Previous 81-point material is a draft, never an approval."""
    path=Path(directory)
    prior=read(path/"editor-resume.json")
    original={**research_data,"scope":research_data["research_origin"]}
    original.pop("research_origin",None)
    expected={tier:{"model":item["model"],"candidate_sha256":signature(item),"chapters":len(item["chapters"])}
              for tier,item in items.items()}
    if not prior or prior.get("origin")!=original["scope"] or prior.get("research_sha256")!=signature(original) or prior.get("restored_writers")!=expected:
        raise ValueError("long story seed provenance mismatch")
    report=read(path/"editorial-report.json")
    if not report or report.get("ranking")!=ranking:
        raise ValueError("long story seed ranking mismatch")
    choices=[]
    for entry in report.get("attempts",[]):
        tier=entry.get("tier")
        if tier not in items or not entry.get("chapters"):
            continue
        style=entry["style"]
        score=team.weighted_score(style["scores"])
        if style["models"]!=["local:gptoss20b"] or score!=style["weighted_score"] or style["state"]!="rejected":
            raise ValueError("unexpected previous story verdict")
        team.validate_script(entry["chapters"],research_data["outline"],research_data["scope"]["language"])
        if entry["chapters"]!=items[tier]["chapters"]:
            result=read(path/"style-revision-result.json")
            progress=read(path/"style-revision-progress.json")
            if not result or not progress or result.get("tier")!=tier or result.get("chapters")!=entry["chapters"] or result.get("revised")!=style or progress.get("chapters")!=entry["chapters"]:
                raise ValueError("long story revision evidence mismatch")
            changes=[i+1 for i,(old,new) in enumerate(zip(items[tier]["chapters"],entry["chapters"])) if old!=new]
            if changes!=progress.get("changed_chapters") or not set(changes)<=set(progress["target_chapters"]):
                raise ValueError("long story changes escaped recorded scope")
        choices.append((score,-ranked.index(tier),entry))
    if not choices:
        raise ValueError("no prior complete long story seed")
    seed=max(choices,key=lambda x:x[:2])[2]
    write(team.OUT/"story-seed.json",{"origin_run":os.environ.get("PURFFLE_LONG_STORY_ORIGIN_RUN"),"seed_sha256":signature(seed),"seed":seed,"state":"rejected_draft_only"})
    return seed

def source_pool(team,research_data):
    from question_grounding import animal_subjects
    from science_sources import Evidence,literal_source_passages
    topic=research_data["scope"]["topic"]
    view=team.editorial_reference_view(research_data)
    sources={}
    for group in view["groups"]:
        for source in group:
            title=source["title"]
            excerpt=source["excerpt"]
            if not team.documentary_reference_ok(topic,source):
                continue
            # The prior long report contained a mountain-lion study with a
            # title that did not mention the studied species at all.
            if animal_subjects(topic)=={"lion"} and re.search(r"\b(?:mountain lions?|Puma concolor|American lion|Panthera atrox)\b",title+" "+excerpt,re.I):
                continue
            sources.setdefault(source["id"],source)
    if len({s["url"] for s in sources.values()})<2:
        raise ValueError("insufficient independent story references")
    bundle=Evidence(topic,tuple(sources.values()),"long_story_retrieved_passages")
    catalog=literal_source_passages(bundle,include_pairs=False)
    passages={}
    seen=set()
    for key,(sid,quote) in catalog.items():
        norm=" ".join(quote.casefold().split())
        if norm in seen or len(quote)<35 or not re.search(r"[.!?]$",quote):
            continue
        if "[...]" in quote or re.search(r"regular hours|opening hours|cookie policy|sign up|all rights reserved",quote,re.I):
            continue
        seen.add(norm)
        passages[key]=(sid,quote)
    if len(passages)<14:
        raise ValueError("fewer than fourteen distinct retrieved story passages")
    return sources,passages

def validate_story_plan(team,raw,sources,passages):
    expected={f"beat_{i}" for i in range(1,8)}
    if not isinstance(raw,dict) or set(raw)!=expected:
        raise ValueError("seven explicit story beats required")
    segments=[]
    beat_names=set()
    anchors=set()
    focus_names=set()
    fields={"title","visual_subject","visual_search_query","passage_id","focus"}
    for i in range(1,8):
        beat=raw[f"beat_{i}"]
        if set(beat)!={"beat","first","second"} or not isinstance(beat["beat"],str):
            raise ValueError("invalid story beat fields")
        name=beat["beat"].strip()
        if not name or name.casefold() in beat_names:
            raise ValueError("repeated story beat")
        beat_names.add(name.casefold())
        for part in ("first","second"):
            row=beat[part]
            if set(row)!=fields or any(not isinstance(v,str) or not v.strip() for v in row.values()):
                raise ValueError("invalid story segment fields")
            key=row["passage_id"]
            focus=row["focus"].strip().casefold()
            if key not in passages or key in anchors or focus in focus_names:
                raise ValueError("each story segment needs its own real passage and contribution")
            sid,quote=passages[key]
            if sid not in sources:
                raise ValueError("unretrieved source")
            anchors.add(key)
            focus_names.add(focus)
            segments.append({**row,"beat":name,"source_id":sid,"quote":quote})
    if len({r["source_id"] for r in segments})<2:
        raise ValueError("story plan requires two distinct sources")
    outline=team.normalize_team_outline({"sections":[{k:r[k] for k in ("title","visual_subject","visual_search_query")} for r in segments]})
    for i,r in enumerate(segments):
        r.update(outline[i])
    return segments

def plan_story(team,llm,research_data,seed,sources,passages):
    from cloud_model_router import model_role
    segment=team.obj({"title":team.STR,"focus":team.STR,"passage_id":team.enum(list(passages)),
                    "visual_subject":team.STR,"visual_search_query":team.STR})
    schema=team.obj({f"beat_{i}":team.obj({"beat":team.STR,"first":segment,"second":segment}) for i in range(1,8)})
    payload={"topic":research_data["scope"]["topic"],"language":research_data["scope"]["language"],
             "old_editor_feedback":seed["style"]["revision"],
             "previous_plan":[c["title"] for c in seed["chapters"]],
             "references":[{"id":key,"source_id":sid,"title":sources[sid]["title"],"quote":quote} for key,(sid,quote) in passages.items()]}
    attempts=[]
    reason=""
    for attempt in range(2):
        with model_role("research_planner") as role:
            raw=llm.complete_json(
                "Plan ONE captivating, continuous 9-11 minute documentary about the EXACT user topic. "
                "Seven connected story beats, each with two internal production segments. "
                "Do not repeat the same tactic, fact or explanation under different titles. Each segment has a genuinely new useful contribution. "
                "Assign a different existing literal passage ID to each of the fourteen segments, based on the actual meaning of that passage. "
                "Do not treat editor feedback, old headings, speculation, or the name of a source as evidence. "
                "Keep one exceptional documented event exceptional; distinguish observations from universal behavior. "
                "Establish a specific unexpected hook in the first beat and a satisfying synthesis of the original question in the final beat. "
                "The title and focus are in the requested language, concise and unique. Focus explains the one new insight, not a vague theme. "
                "Use 1-3 simple ASCII English nouns for visual_subject, 3-35 characters, no verbs or action phrases. "
                "A stock video search query contains the visible subject plus simple visual descriptors, 2-9 words. "
                "Illustrative footage follows themes, not individual sentences or exceptional events. "
                "Return all seven named beats, each with first and second segments. No prose outside JSON. "
                +("Correct previous invalid result: "+reason if reason else ""),payload,schema,max_tokens=2600)
        record={"attempt":attempt+1,"models":role["accepted"],"returned":raw}
        try:
            segments=validate_story_plan(team,raw,sources,passages)
        except (ValueError,TypeError,KeyError) as exc:
            reason=str(exc)
            record.update(state="rejected",reason=reason)
            attempts.append(record)
            write(team.OUT/"source-story-plan-attempts.json",attempts)
            if attempt:
                raise
            continue
        record["state"]="passed"
        attempts.append(record)
        write(team.OUT/"source-story-plan-attempts.json",attempts)
        break
    outline=[{k:r[k] for k in ("title","visual_subject","visual_search_query")} for r in segments]
    groups=[]
    for i in range(0,14,2):
        chosen=list(dict.fromkeys(r["source_id"] for r in segments[i:i+2]))
        # The primary official references remain available for contextual
        # details. The specific anchor is used for the assigned contribution.
        chosen=list(dict.fromkeys(chosen+[k for k in sources if k.startswith("main-")]))
        groups.append([sources[k] for k in chosen])
    new={**research_data,"outline":outline,"groups":groups,
         "source_story_plan":segments,"original_research_sha256":signature(research_data)}
    team.validate_research(new)
    team.save_bundle(team.OUT/"source-story-research.json",new)
    return new

def write_story(team,llm,research,seed):
    from cloud_model_router import model_role
    from local_llm import local_model_id
    from science_sources import relevant_extract
    from topic_footage import words
    from writer_preflight import preflight_issues,units
    old=seed["chapters"]
    segments=research["source_story_plan"]
    outline=research["outline"]
    identity=research["scope"]
    written=[]
    attempts=[]
    unavailable=set()
    for i,segment in enumerate(segments):
        key="segment_"+str(i+1)
        theme=words(segment["title"]+" "+segment["focus"])
        nearest=max(old,key=lambda c:len(theme & words(c["title"]+" "+c["narration"][:180])))
        refs=[]
        for source in research["groups"][i//2]:
            excerpt=relevant_extract(source["excerpt"],segment["focus"],(segment["title"],identity["topic"]),limit=1150)
            if excerpt:
                refs.append({"id":source["id"],"title":source["title"],"excerpt":excerpt})
        payload={"topic":identity["topic"],"language":identity["language"],"segment_number":i+1,
                 "assigned_new_insight":segment["focus"],"literal_anchor":{"source_id":segment["source_id"],"quote":segment["quote"]},
                 "story_arc":[{"beat":r["beat"],"focus":r["focus"]} for r in segments],
                 "previous_ending":" ".join(units(written[-1]["narration"])[-2:]) if written else "",
                 "already_explained":[r["focus"] for r in segments[:i]],
                 "earlier_draft_for_possible_reuse":nearest["narration"],"references":refs}
        order=list(dict.fromkeys([seed["tier"],"qwen35_35b","gemma412b"]))
        success=False
        for tier in order:
            if tier in unavailable:
                continue
            reason=""
            for attempt in range(2):
                record={"segment":i+1,"model":local_model_id(tier),"attempt":attempt+1}
                try:
                    with model_role("writer",exact_tier=tier) as role:
                        result=llm.complete_json(
                            "Write ONE segment of a continuous entertaining wildlife/science documentary. "
                            "English: 110-125 words. German: 108-118 words. Do not speak the internal heading. "
                            "Make the assigned real insight vivid and meaningful; use ordinary speech, specific details and natural rhythm. "
                            "Open immediately with an intriguing grounded contrast or observation in segment 1, and give the early answer rather than delaying it. "
                            "Build on what has already been explained; do not restate it, repeat a stock simile or reset the introduction. "
                            "The final segment resolves the ORIGINAL user question, not a narrower invented question. "
                            "A short clear analogy is welcome, but do not add fictional events, unverified numbers, universal guarantees or invented facts. "
                            "The literal anchor and retrieved references are evidence. The earlier rejected draft is NOT evidence. "
                            "Preserve useful phrasing only if it supports the new contribution and is faithful to the sources. "
                            "Return only the requested single JSON key with the narration text. "
                            +("Correct previous invalid result: "+reason if reason else ""),
                            payload,team.obj({key:team.STR}),max_tokens=2200,temperature=.35)
                    if role["accepted"]!=[local_model_id(tier)] or set(result)!={key}:
                        raise ValueError("source-led writer identity mismatch")
                    row=team.validate_pair({"chapters":[{"title":outline[i]["title"],"narration":result[key]}]},[outline[i]],identity["language"])[0]
                    if preflight_issues({"title":outline[0]["title"],"narration":[c["narration"] for c in written+[row]]},identity["language"]):
                        raise ValueError("source-led story repeats sentences or mixes languages")
                    written.append(row)
                    record["state"]="accepted"
                    attempts.append(record)
                    success=True
                    break
                except (RuntimeError,ValueError,TypeError,KeyError) as exc:
                    reason=str(exc)[:180]
                    record.update(state="rejected",reason=reason)
                    attempts.append(record)
                    if isinstance(exc,RuntimeError) and "local_ranked" in reason:
                        unavailable.add(tier)
                        break
            if success:
                break
        team.save_bundle(team.OUT/"source-story-progress.json",{"scope":identity,"research_sha256":signature(research),"chapters":written,"attempts":attempts})
        if not success:
            raise RuntimeError("source-led story could not finish segment "+str(i+1))
        print("[LONG SOURCE STORY]",len(written),"/14",flush=True)
    team.validate_script(written,outline,identity["language"])
    return written

def run(team,llm,research_data,items,ranked,ranking,excluded,directory):
    seed=recover_seed(team,directory,research_data,items,ranking,ranked)
    sources,passages=source_pool(team,research_data)
    research=plan_story(team,llm,research_data,seed,sources,passages)
    chapters=write_story(team,llm,research,seed)
    team.save_bundle(team.OUT/"source-story-candidate.json",{"scope":research["scope"],"research_sha256":signature(research),"chapters":chapters,"seed_sha256":signature(seed)})
    style=team.style_review(llm,research["scope"],chapters,excluded)
    report={"tier":seed["tier"],"initial_style":seed["style"],"style":style,"chapters":chapters}
    team.write(team.OUT/"editorial-report.json",{"ranking":ranking,"attempts":[report],"policy":"source-led-seven-beat-story"})
    if style["state"]!="passed":
        raise RuntimeError("source-led story did not reach independent 85-point editorial gate")
    # Same independently screened facts as the ordinary long editor. Never
    # approve from passage selection or style scores alone.
    facts=team.audit_facts(llm,research,chapters,excluded|set(style["models"]))
    report["facts"]=facts
    team.write(team.OUT/"editorial-report.json",{"ranking":ranking,"attempts":[report],"policy":"source-led-seven-beat-story"})
    if any(row["state"]!="passed" for row in facts):
        bad={row["chapter"]:row["bad_sentences"] for f in facts for row in f["reviews"] if not row["supported"]}
        if 0<len(bad)<=5:
            try:
                revised=team.repair(llm,research,chapters,seed["tier"],bad,
                    [row["reason"] for f in facts for row in f["reviews"] if not row["supported"]])
                checked=team.style_review(llm,research["scope"],revised,excluded)
                if checked["state"]=="passed" and checked["weighted_score"]>=style["weighted_score"]-2 and all(checked["scores"][k]>=style["scores"][k]-1 for k in team.WEIGHTS):
                    updated=list(facts)
                    for offset in sorted({(int(c)-1)//2*2 for c in bad}):
                        updated[offset//2]=team.fact_pair(llm,research["scope"],revised[offset:offset+2],research["groups"][offset//2],offset,excluded|set(checked["models"]))
                    chapters,style,facts=revised,checked,updated
            except (RuntimeError,ValueError,TypeError,KeyError) as exc:
                print("[LONG SOURCE STORY FACT REPAIR REJECTED]",type(exc).__name__,flush=True)
    report.update(chapters=chapters,style=style,facts=facts)
    team.write(team.OUT/"editorial-report.json",{"ranking":ranking,"attempts":[report],"policy":"source-led-seven-beat-story"})
    if style["state"]!="passed" or any(row["state"]!="passed" for row in facts):
        raise RuntimeError("source-led long story did not pass independent factual review")
    approval={"scope":research["scope"],"research":research,"chapters":chapters,
              "selected_model":items[seed["tier"]]["model"],"writer_models":[v["model"] for v in items.values()],
              "ranking":ranking,"style":style,"facts":facts,"state":"approved",
              "editorial_policy":"source-led-seven-beat-story"}
    team.validate_approved(approval)
    team.save_bundle(team.OUT/"approved-long.json",approval)
    return approval
