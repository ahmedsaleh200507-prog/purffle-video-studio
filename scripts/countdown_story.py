"""Original five-animal countdown planning and evidence-bound editorial review."""
import json
import re

RANKS=(5,4,3,2,1)
PILOT="Top 5 animals with surprising abilities"
PILOT_PLAN=[
    {"rank":5,"subject":"gecko","question":"Why do geckos stick to walls?"},
    {"rank":4,"subject":"dolphin","question":"Why do dolphins jump out of water?"},
    {"rank":3,"subject":"chameleon","question":"How do chameleons really change color?"},
    {"rank":2,"subject":"crow","question":"How do crows recognize human faces?"},
    {"rank":1,"subject":"hummingbird","question":"How do hummingbirds fly backwards?"},
]

def is_countdown(topic):
    return bool(re.match(r"^\s*(?:top\s+)?5\s+",str(topic),re.I))

def validate_plan(rows):
    from question_grounding import animal_subjects
    if not isinstance(rows,list) or len(rows)!=5:
        raise ValueError("countdown_requires_five_entries")
    seen=set()
    for rank,row in zip(RANKS,rows):
        if not isinstance(row,dict) or row.get("rank")!=rank:
            raise ValueError("countdown_rank_order_invalid")
        subject=str(row.get("subject","")).strip().casefold()
        question=str(row.get("question","")).strip()
        if (not subject or subject in seen or len(question)>180
                or animal_subjects(subject)!={subject}
                or animal_subjects(question)!={subject}):
            raise ValueError("countdown_requires_distinct_grounded_animals")
        seen.add(subject)
    return rows

def select_plan(llm,topic,language):
    if topic.casefold()==PILOT.casefold():
        return validate_plan([dict(x) for x in PILOT_PLAN])
    from cloud_model_router import model_role
    from topic_footage import ANIMAL_SUBJECTS
    schema={"type":"object","properties":{"entries":{"type":"array","minItems":5,"maxItems":5,
        "items":{"type":"object","properties":{"rank":{"type":"integer"},"subject":{"type":"string"},
            "question":{"type":"string"}},"required":["rank","subject","question"],"additionalProperties":False}}},
        "required":["entries"],"additionalProperties":False}
    with model_role("writer"):
        response=llm.complete_json(
            "Plan five distinct filmable animals for the exact requested wildlife theme. Rank 5 to 1 in editorial surprise order, not scientific ranking. Choose only animals from the supplied vocabulary. Each question must name only that animal and ask about its relevant feature. No factual answers, invented records or URLs. JSON only.",
            json.dumps({"theme":topic,"language":language,"allowed_subjects":sorted(ANIMAL_SUBJECTS)}),schema)
    return validate_plan(response["entries"])

def validated_narration(payload,plan,language):
    from simple_story import normalize_spoken_punctuation
    hook=normalize_spoken_punctuation(payload["hook"]).strip()
    if not 3<=len(hook.split())<=13:
        raise ValueError("countdown_hook_length")
    entries=payload.get("entries")
    if not isinstance(entries,list) or len(entries)!=5:
        raise ValueError("countdown_narration_requires_five_entries")
    labels=("Fünf.","Vier.","Drei.","Zwei.","Eins.") if language=="de" else (
        "Number five.","Number four.","Number three.","Number two.","Number one.")
    lines=[]
    for i,(entry,p) in enumerate(zip(entries,plan)):
        if entry.get("rank")!=p["rank"] or not isinstance(entry.get("narration"),str):
            raise ValueError("countdown_narration_rank_mismatch")
        fact=normalize_spoken_punctuation(entry["narration"]).strip()
        if not 8<=len(fact.split())<=29:
            raise ValueError("countdown_entry_length")
        if re.search(r"^(?:number\s+(?:five|four|three|two|one|[1-5])|#\s*[1-5]|platz\s*[1-5])\b",fact,re.I):
            raise ValueError("countdown_duplicate_rank_label")
        line=labels[i]+" "+fact
        lines.append((hook+" "+line) if i==0 else line)
    if not 65<=sum(len(x.split()) for x in lines)<=145:
        raise ValueError("countdown_total_word_budget")
    return lines

def check_review(review,plan,reference_rows):
    """Provenance is not entailment; the explicit full-block verdict is mandatory."""
    from editorial_quality import DIMENSIONS
    if not isinstance(review,dict) or review.get("hook_supported") is not True:
        return False
    scores=review.get("scores",{})
    if set(scores)!=set(DIMENSIONS) or any(type(x) is not int or not 1<=x<=10 for x in scores.values()):
        return False
    checks=review.get("checks")
    if not isinstance(checks,list) or len(checks)!=5:
        return False
    norm=lambda x: re.sub(r"\s+"," ",str(x)).strip().casefold()
    for p,c,refs in zip(plan,checks,reference_rows):
        if (not isinstance(c,dict) or c.get("rank")!=p["rank"]
                or c.get("supported") is not True or c.get("theme_match") is not True
                or not isinstance(c.get("reason"),str) or not c["reason"].strip()):
            return False
        excerpt=next((x["excerpt"] for x in refs if x["id"]==c.get("source_id")),"")
        quote=c.get("quote")
        if not isinstance(quote,str) or len(norm(quote))<20 or norm(quote) not in norm(excerpt):
            return False
    return True

def compact_passages(refs,question):
    """Select literal passages once. Send short IDs rather than copying quotes back."""
    from science_sources import relevant_extract
    passages={}
    for source in refs[:3]:
        excerpt=relevant_extract(str(source["excerpt"]),question,(question,),limit=1100)
        # Each candidate is a contiguous sentence; gaps introduced by extraction
        # are not source text. Preserve a whole literal span for provenance.
        for sentence in re.split(r"(?<=[.!?])\s+|\s*\[\.\.\.\]\s*",excerpt):
            sentence=sentence.strip()
            if 20<=len(sentence)<=700 and sentence in source["excerpt"]:
                key="p"+str(len(passages)+1)
                passages[key]={"source_id":source["id"],"quote":sentence}
                if len(passages)>=10:
                    return passages
    if not passages:
        for source in refs[:2]:
            quote=str(source["excerpt"])[:600].strip()
            if len(quote)>=20:
                passages["p"+str(len(passages)+1)]={"source_id":source["id"],"quote":quote}
    return passages

def _obj(props):
    return {"type":"object","properties":props,"required":list(props),"additionalProperties":False}

def entry_valid(entry,rank,refs):
    if not isinstance(entry,dict) or entry.get("rank")!=rank:
        return False
    text=entry.get("narration")
    check=entry.get("check",{})
    if not isinstance(text,str) or not 12<=len(text.split())<=23:
        return False
    if check.get("rank")!=rank or check.get("supported") is not True or check.get("theme_match") is not True:
        return False
    quote=check.get("quote")
    return isinstance(quote,str) and len(quote)>=20 and any(
        x["id"]==check.get("source_id") and quote in x["excerpt"] for x in refs)

def write_and_review(studio,topic,language,plan,refs,feedback="",*,store=None,report_path=None):
    """Independent recoverable microtasks: five short facts, then one style review.
    No model is asked to regenerate an already accepted fact due to another failure.
    """
    from cloud_model_router import model_role
    from editorial_quality import DIMENSIONS,audience_structure_feedback
    from production_checkpoint import safe_put
    from batch import write_json,publish_progress
    from simple_story import normalize_spoken_punctuation
    from pathlib import Path
    from types import SimpleNamespace
    from science_fact_guard import validate_unsourced_quantities
    from science_sources import Evidence
    from question_grounding import animal_subjects
    st={"type":"string"}; boolean={"type":"boolean"}
    ws=_obj({"narration":st})
    rs=_obj({"supported":boolean,"theme_match":boolean,"passage_id":st,"reason":st})
    rows=[]; attempts=[]
    def record(state):
        if report_path:
            write_json(Path(report_path),{"state":state,"format":"wildlife_countdown",
                       "completed_ranks":[r["rank"] for r in rows],"attempts":attempts,
                       "selected_attempt":None})
    for p,sources in zip(plan,refs):
        rank=p["rank"]; key="countdown-entry-"+str(rank)
        identity={"version":2,"topic":topic,"language":language,"entry":p,"sources":sources}
        cached=store.get(key,identity) if store else None
        if entry_valid(cached,rank,sources):
            rows.append(cached)
            attempts.append({"rank":rank,"state":"checkpoint_reused","narration":cached["narration"]})
            record("entries_in_progress")
            print("[COUNTDOWN CHECKPOINT] restored rank",rank,flush=True)
            continue
        passages=compact_passages(sources,p["question"])
        if not passages:
            record("failed")
            raise RuntimeError("science_sources_unavailable: no literal countdown passages")
        data={"theme":topic,"entry":p,"language":language,"passages":{k:v["quote"] for k,v in passages.items()}}
        error=feedback; accepted=None; unavailable=False
        for n in range(2):
            try:
                pending=store.get(key+"-pending",identity) if store else None
                if isinstance(pending,dict) and isinstance(pending.get("narration"),str):
                    fact=pending["narration"]
                    writer_models=pending.get("writer_models",[])
                else:
                    with model_role("writer",prefer="gemini-3.1-flash-lite") as writer:
                        draft=studio.llm.complete_json(
                            "Write ONE irresistibly interesting animal fact for a countdown. 16-21 words, simple natural speech, name the animal, one surprising supported detail, no rank label, no intro, no invented number. If it is the final rank, end with a vivid concrete reveal. Use only these passages; uncertainty stays uncertain. Return JSON.",
                            json.dumps({**data,"correction":error},ensure_ascii=False),ws)
                    fact=normalize_spoken_punctuation(draft["narration"]).strip()
                    writer_models=list(writer["accepted"])
                if not 12<=len(fact.split())<=23 or re.search(r"^(?:number\s+(?:one|two|three|four|five|[1-5])|#\s*[1-5]|platz\s*[1-5])\b",fact,re.I):
                    raise ValueError("entry_length_or_rank")
                if p["subject"] not in animal_subjects(fact):
                    raise ValueError("entry_subject_missing")
                validate_unsourced_quantities(SimpleNamespace(scenes=[SimpleNamespace(narration=fact)]),
                    p["question"],evidence=Evidence(p["question"],tuple(sources),"model_screened_reference"))
                safe_put(store,key+"-pending",identity,{"narration":fact,"writer_models":writer_models})
                publish_progress("coverage_first_story","editorial_review")
                with model_role("fact_reviewer",exclude=set(writer_models),allow_reuse=True) as editor:
                    verdict=studio.llm.complete_json(
                        "Review only this one short animal fact. Is EVERY material claim supported by the literal passages? Does it fit the requested theme? Return supported and theme_match, one passage_id that directly supports the main claim, and a short reason. False if unsupported or misleading. Do not copy quotations or rewrite the fact. JSON only.",
                        json.dumps({**data,"narration":fact},ensure_ascii=False),rs)
                passage=passages.get(verdict.get("passage_id"),{})
                check={"rank":rank,"supported":verdict.get("supported"),"theme_match":verdict.get("theme_match"),
                       "reason":str(verdict.get("reason","")),"source_id":passage.get("source_id"),
                       "quote":passage.get("quote")}
                candidate={"rank":rank,"narration":fact,"check":check,"writer_models":writer_models,
                           "editor_models":list(editor["accepted"])}
                if entry_valid(candidate,rank,sources) and check["reason"].strip():
                    accepted=candidate
                    safe_put(store,key,identity,accepted)
                    safe_put(store,key+"-pending",identity,{"state":"consumed"})
                    attempts.append({"rank":rank,"state":"passed","narration":fact,"check":check})
                    break
                error=str(verdict.get("reason",""))[:300]
                attempts.append({"rank":rank,"state":"revision_required","narration":fact,"check":check})
                safe_put(store,key+"-pending",identity,{"state":"rejected"})
            except (RuntimeError,ValueError,TypeError,KeyError,AttributeError) as exc:
                error=str(exc)[:300]
                unavailable="All configured text models unavailable" in error or "LLMError" in type(exc).__name__
                attempts.append({"rank":rank,"state":"unavailable" if unavailable else "invalid","reason":error})
                record("entries_in_progress")
                if unavailable:
                    # Preserve the exact pending draft on an outage.
                    break
                safe_put(store,key+"-pending",identity,{"state":"invalid"})
            finally:
                publish_progress("coverage_first_story","story")
        if accepted is None:
            record("failed")
            if unavailable:
                raise RuntimeError("science_review_unavailable: countdown rank "+str(rank)+" text service unavailable")
            raise RuntimeError("editorial_quality_rejected: countdown rank "+str(rank)+" unsupported or invalid")
        rows.append(accepted)
        record("entries_in_progress")
        print("[COUNTDOWN ENTRY]",rank,"approved",flush=True)
    # A separate tiny hook task, based on the exact accepted facts. No source
    # dump and no rewriting all five facts. Reviewer only judges this story.
    accepted_facts=[{"rank":x["rank"],"narration":x["narration"]} for x in rows]
    hook_identity={"version":2,"theme":topic,"language":language,"facts":accepted_facts}
    hs=_obj({"hook":st})
    score_schema=_obj({"hook_supported":boolean,"scores":_obj({k:{"type":"integer"} for k in DIMENSIONS}),"revision":st})
    hook_cached=store.get("countdown-hook",hook_identity) if store else None
    best=None
    from editorial_quality import audience_rank,priority_regressions
    for n in range(2):
        try:
            if n==0 and isinstance(hook_cached,dict):
                hook=hook_cached["hook"]
                writer_models=hook_cached["writer_models"]
            else:
                with model_role("writer") as writer:
                    hook=studio.llm.complete_json(
                        "Write ONLY an irresistible opening of 5-10 spoken words for this original five-animal countdown. Make a specific truthful promise based on these approved facts, not an invented number, ranking claim, or generic did-you-know. No new facts. JSON only.",
                        json.dumps({"theme":topic,"language":language,"facts":accepted_facts,"feedback":feedback},ensure_ascii=False),hs)["hook"]
                writer_models=list(writer["accepted"])
                safe_put(store,"countdown-hook",hook_identity,{"hook":hook,"writer_models":writer_models})
            payload={"hook":hook,"entries":accepted_facts}
            lines=validated_narration(payload,plan,language)
            with model_role("creative_reviewer",exclude=set(writer_models),allow_reuse=True) as editor:
                verdict=studio.llm.complete_json(
                    "Review the countdown's hook and storytelling using these already source-reviewed facts. The hook must be fully entailed by the facts and contain no extra claim. Score each audience dimension 1-10 independently; 10 is exceptional. Assess first three seconds, curiosity, simple natural speech and final reveal critically. Do not change any facts. JSON only.",
                    json.dumps({"theme":topic,"language":language,"hook":hook,"facts":accepted_facts},ensure_ascii=False),score_schema)
            review={**verdict,"checks":[r["check"] for r in rows]}
            accepted=check_review(review,plan,refs)
            for k in audience_structure_feedback(lines):
                if type(review.get("scores",{}).get(k)) is int:
                    review["scores"][k]=min(review["scores"][k],5)
            quality={"attempt":len(attempts)+1,"state":"passed" if accepted else "revision_required",
                "scores":review.get("scores",{}),"revision":review.get("revision",""),
                "narration":lines,"checks":review["checks"],
                "writer_models":writer_models,"editor_models":list(editor["accepted"]),
                "exact_question_answered":accepted,"no_unsupported_or_misleading_claims":accepted,
                "has_concrete_supported_surprise":accepted,
                "editorial_target_met":accepted and all(v==10 for v in review["scores"].values())
                    and not set(writer_models)&set(editor["accepted"])
                    and all(not set(r["writer_models"])&set(r["editor_models"]) for r in rows)}
            attempts.append(quality)
            record("hook_review")
            if accepted and (best is None or (not priority_regressions(best[1],quality) and audience_rank(quality)>audience_rank(best[1]))):
                best=(payload,quality,review)
            if accepted and min(quality["scores"].values())>=9:
                break
            feedback=str(review.get("revision",""))[:300]
        except (RuntimeError,ValueError,TypeError,KeyError,AttributeError) as exc:
            attempts.append({"state":"hook_review_unavailable_or_invalid","reason":str(exc)[:300]})
            record("hook_review")
            if best is not None:
                break
            if "All configured text models unavailable" in str(exc) or "LLMError" in type(exc).__name__:
                raise RuntimeError("science_review_unavailable: countdown hook review unavailable") from exc
    if best is None:
        record("failed")
        raise RuntimeError("editorial_quality_rejected: countdown hook not supported")
    return best[0],best[1],best[2],attempts
