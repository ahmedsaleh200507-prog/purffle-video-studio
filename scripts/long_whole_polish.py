"""Resume the exact three complete narratives and repair real editorial weaknesses.

Only long-form code. The saved blind ranking and negative GPT-OSS verdicts
are revalidated, not regenerated or reinterpreted as approval. A complete,
source-aware author revision is evaluated by the same independent editor.
"""
import itertools
import os
from pathlib import Path
from production_checkpoint import read,write,signature

def restore_editor_checkpoint(whole,data,directory,prior_scope):
    from local_llm import MODELS,WRITER_TEAM,local_model_id
    folder=Path(directory)
    team=whole.team
    items={}
    styles={}
    reports=read(folder/"restored-writers.json")
    report=read(folder/"editorial-report.json")
    details=read(folder/"whole-blind-ranking.json")
    if not isinstance(reports,list) or len(reports)!=len(WRITER_TEAM) or not isinstance(report,dict):
        raise ValueError("missing prior whole editor checkpoint")
    by_tier={r["tier"]:r for r in reports}
    if set(by_tier)!=set(WRITER_TEAM):
        raise ValueError("prior writer coverage incomplete")
    for tier in WRITER_TEAM:
        root=folder/"restored"/tier
        candidate=team.load_bundle(root/"candidate.json",data["scope"])
        raw=team.load_bundle(root/"original-whole-draft.json",data["scope"])
        story=whole.validate_story(candidate["story"],data["scope"])
        proof=candidate["timing_proof"]
        entry=by_tier[tier]
        if (candidate.get("tier")!=tier or candidate.get("model")!=local_model_id(tier)
            or candidate.get("model_sha256")!=MODELS[tier][2]
            or candidate.get("writing_policy")!=whole.POLICY
            or candidate.get("research_sha256")!=signature(data)
            or candidate.get("writer_recovery_scope")!=prior_scope
            or candidate.get("story_sha256")!=signature(story)
            or candidate.get("original_draft_sha256")!=signature(raw)
            or raw.get("tier")!=tier or set(raw["raw"])!={"story"}
            or whole.canonical(raw["raw"]["story"])!=story
            or entry.get("state")!="restored" or entry.get("story_sha256")!=signature(story)
            or entry.get("timing_proof")!=proof or read(root/"measured-duration.json")!=proof):
            raise ValueError("prior whole draft identity mismatch")
        whole.validate_duration_proof(story,data["scope"],proof,require_duration=False)
        items[tier]=candidate
    ranking=report["ranking"]
    if ranking.get("method")!="complete_story_pairwise" or ranking.get("comparisons")!=details:
        raise ValueError("prior blind comparisons differ from report")
    if not isinstance(details,list) or len(details)!=3:
        raise ValueError("prior blind comparison coverage missing")
    ids={"1","2","3"}
    comparisons=set()
    score_lists={key:[] for key in ids}
    selectors=set()
    forbidden={local_model_id(t) for t in WRITER_TEAM}|{"local:gptoss20b"}
    for detail in details:
        pair=detail["anonymous_pair"]
        key=frozenset(pair)
        rows=detail["ranking"]
        models=set(detail["models"])
        if (len(pair)!=2 or not key<=ids or len(key)!=2 or key in comparisons
            or not models or models&forbidden or len(rows)!=2
            or {r["id"] for r in rows}!=key):
            raise ValueError("invalid prior anonymous comparison")
        comparisons.add(key)
        selectors.update(models)
        for row in rows:
            if not isinstance(row.get("reason"),str) or not row["reason"].strip():
                raise ValueError("missing prior comparison reason")
            score_lists[row["id"]].append(team.weighted_score(row["scores"]))
    if selectors!=set(ranking["selector_models"]) or comparisons!={frozenset(x) for x in itertools.combinations(ids,2)}:
        raise ValueError("prior selector coverage or identity invalid")
    entries=ranking["ranked"]
    model_tiers={v["model"]:k for k,v in items.items()}
    if len(entries)!=3 or {e["model"] for e in entries}!=set(model_tiers):
        raise ValueError("prior ranking writer coverage invalid")
    # The historical artifact did not separately persist the anonymous
    # ID mapping. The real ordered pair-score arrays uniquely identify it
    # in this run. Reject ambiguity rather than invent a correspondence.
    matches=[]
    for perm in itertools.permutations(sorted(ids)):
        if all(e["whole_comparison_scores"]==score_lists[k] for e,k in zip(entries,perm)):
            matches.append(perm)
    if len(matches)!=1:
        raise ValueError("prior anonymous score mapping is not unique")
    for e in entries:
        scores=e["whole_comparison_scores"]
        if e["mean_score"]!=round(sum(scores)/len(scores),2):
            raise ValueError("prior score arithmetic invalid")
    ranked=[model_tiers[e["model"]] for e in entries]
    if entries!=sorted(entries,key=lambda e:(e["mean_score"],min(e["whole_comparison_scores"])),reverse=True):
        raise ValueError("prior ranked order invalid")
    for attempt in report["attempts"]:
        tier=attempt["tier"]
        if tier not in items or tier in styles:
            raise ValueError("prior style coverage invalid")
        story=items[tier]["story"]
        style=attempt["style"]
        score=team.weighted_score(style["scores"])
        if (attempt.get("story")!=story or attempt.get("original_story_sha256")!=signature(story)
            or style.get("story_sha256")!=signature(story)
            or attempt.get("timing_proof")!=items[tier]["timing_proof"]
            or style.get("models")!=["local:gptoss20b"] or style.get("weighted_score")!=score
            or style.get("state")!="rejected"
            or (score>=85 and min(style["scores"].values())>=8 and style["has_concrete_surprise"])):
            raise ValueError("prior independent style verdict differs from exact draft")
        styles[tier]=style
    if set(styles)!=set(items):
        raise ValueError("missing prior negative style verdict")
    write(whole.OUT/"reused-editor-checkpoint.json",{"state":"validated_original_drafts_and_negative_reviews",
          "origin":prior_scope,"research_sha256":signature(data),"ranking":ranking,"styles":styles,
          "candidate_sha256":{k:signature(v) for k,v in items.items()}})
    return items,ranked,ranking,styles

def assemble_revisions(whole,story,raw):
    """Exact assembly only; intermediate output is never a release approval."""
    units=whole.sentences(story)
    rows=raw["revisions"]
    if not isinstance(rows,list) or not rows:
        raise ValueError("no historical revisions")
    changes=[]
    for row in rows:
        first,last=row["first_sentence"],row["last_sentence"]
        if not isinstance(first,str) or not isinstance(last,str) or not first.isdigit() or not last.isdigit():
            raise ValueError("invalid historical range identity")
        a,b=int(first)-1,int(last)
        if not 0<=a<b<=len(units):
            raise ValueError("historical range outside original story")
        replacement=whole.canonical(row["replacement"])
        if replacement==" ".join(units[a:b]):
            continue
        changes.append((a,b,replacement))
    changes.sort()
    if any(b>c for (a,b,_),(c,d,_) in zip(changes,changes[1:])):
        raise ValueError("historical ranges overlap")
    covered=sum(whole.count_words(" ".join(units[a:b])) for a,b,_ in changes)
    out=[]
    cursor=0
    for a,b,replacement in changes:
        out.extend(units[cursor:a])
        if replacement:
            out.append(replacement)
        cursor=b
    out.extend(units[cursor:])
    return " ".join(out),covered


def apply_revisions(whole,story,identity,raw):
    revised,covered=assemble_revisions(whole,story,raw)
    return validate_revised_story(whole,story,identity,{"story":revised}),covered


def validate_revised_story(whole,original,identity,raw):
    if set(raw)!={"story"}:
        raise ValueError("expected complete revised narration")
    revised=whole.validate_story(raw["story"],identity)
    if revised==whole.canonical(original):
        raise ValueError("polish did not change story")
    # Punctuation/case/whitespace-only changes are not editorial progress.
    import re
    tokens=lambda text: re.findall(r"\w+",text.casefold())
    if tokens(revised)==tokens(original):
        raise ValueError("polish did not change spoken words")
    return revised


def recover_prior_polish(whole,data,story,tier,style):
    """Recover exact earlier model output; never promote it as approval."""
    directory=os.getenv("PURFFLE_WHOLE_POLISH_RECOVERY")
    if not directory:
        return []
    folder=Path(directory)
    report=read(folder/"editorial-report.json")
    if not isinstance(report,dict):
        raise ValueError("missing prior polish report")
    entries=[r for r in report["attempts"] if r["tier"]==tier]
    if (len(entries)!=1 or entries[0]["original_story_sha256"]!=signature(story)
            or entries[0]["story"]!=story or entries[0]["style"]!=style):
        raise ValueError("prior polish does not match exact original and review")
    path=folder/f"whole-polish-{tier}.json"
    if not path.exists():
        return []
    saved=read(path)
    if not isinstance(saved,list) or not saved:
        raise ValueError("missing historical polish output")
    recovered=[]
    for item in saved:
        if item["original_story_sha256"]!=signature(story):
            raise ValueError("historical polish story identity mismatch")
        raw=item["raw"]
        row={"attempt":item["attempt"],"raw_sha256":signature(raw),"raw":raw}
        try:
            revised,covered=apply_revisions(whole,story,data["scope"],raw)
            row.update(state="reconstructed_unapproved",story=revised,story_sha256=signature(revised),
                       covered_original_words=covered)
        except (ValueError,TypeError,KeyError,AttributeError) as exc:
            row.update(state="not_reconstructable",reason=str(exc)[:240])
        recovered.append(row)
    write(whole.OUT/f"recovered-polish-{tier}.json",{
        "original_story_sha256":signature(story),"attempts":recovered,
        "state":"recovered_advisory_only_not_approved"})
    return recovered


def editorial_references(data,*,review=False):
    """Actual research passages only, with bounded long-context input."""
    from science_sources import relevant_extract
    focus=os.getenv("PURFFLE_WHOLE_EDITOR_FOCUS","")
    refs=[]
    for i,src in enumerate(data.get("sources",[])[:7]):
        limit=(2000 if i<2 else 1150) if review else (1400 if i<2 else 800)
        excerpt=src["excerpt"]
        text=excerpt if len(excerpt)<=limit else relevant_extract(
            excerpt,data["scope"]["topic"],(focus,) if focus else (),limit=limit)
        if text:
            refs.append({"id":src["id"],"title":src["title"],"excerpt":text})
    return refs


def recover_latest_revision(whole,data,original,tier,original_style):
    """Reuse the exact completed author revision, without accepting its score."""
    directory=os.getenv("PURFFLE_WHOLE_LATEST_RECOVERY")
    expected=os.getenv("PURFFLE_WHOLE_REVISION_BASE_SHA","")
    if not directory:
        if expected:
            raise ValueError("pinned revision base requires recovery artifact")
        return original,original_style,None
    folder=Path(directory)
    prior=read(folder/"reused-editor-checkpoint.json")
    current=read(whole.OUT/"reused-editor-checkpoint.json")
    report=read(folder/"editorial-report.json")
    if not isinstance(prior,dict) or prior!=current or not isinstance(report,dict) or report["ranking"]!=prior["ranking"]:
        raise ValueError("latest editor checkpoint does not match restored research and candidates")
    rows=[row for row in report["attempts"] if row["tier"]==tier]
    if len(rows)!=1 or rows[0]["original_story_sha256"]!=signature(original):
        raise ValueError("latest editor candidate identity mismatch")
    entry=rows[0]
    if "repair_story" not in entry:
        if expected:
            raise ValueError("pinned revision base has no completed author revision")
        if entry["story"]!=original or entry["style"]!=original_style or (folder/f"whole-polish-{tier}.json").exists():
            raise ValueError("unexpected incomplete latest revision")
        return original,original_style,None
    records=read(folder/f"whole-polish-{tier}.json")
    if not isinstance(records,list) or len(records)!=1:
        raise ValueError("missing exact latest author output")
    row=records[0]
    revised=validate_revised_story(whole,original,data["scope"],row["raw"])
    style=entry["repair_review"]
    if (row["state"]!="accepted_for_independent_review" or row["original_story_sha256"]!=signature(original)
        or row["revised_story"]!=revised or row["revised_story_sha256"]!=signature(revised)
        or entry["repair_story"]!=revised or entry["story"]!=revised or entry["style"]!=style
        or entry["original_style"]!=original_style or style["story_sha256"]!=signature(revised)
        or style["models"]!=["local:gptoss20b"] or style["weighted_score"]!=whole.team.weighted_score(style["scores"])
        or style["state"]!="rejected"):
        raise ValueError("latest revision or negative verdict identity mismatch")
    if expected and signature(revised)!=expected:
        raise ValueError("pinned revision base hash mismatch")
    write(whole.OUT/f"reused-latest-{tier}.json",{
        "state":"recovered_unapproved_revision","original_story_sha256":signature(original),
        "story_sha256":signature(revised),"story":revised,"previous_review":style,
        "raw_sha256":signature(row["raw"])})
    return revised,style,signature(row["raw"])


def focused_passage_payload(whole,story,payload,plan):
    """Build a patch-only author request for a known, pinned narrative.

    The author sees the entire story, but returns only new spoken passages.
    Unselected sentences are preserved by the assembler, not by prompting.
    No edit-count, change percentage, or per-passage word limit is imposed.
    """
    units=whole.sentences(story)
    if not isinstance(plan,list) or not plan:
        raise ValueError("missing focused passage plan")
    tasks={}
    spans=[]
    for row in plan:
        key=row["id"]
        a,b=row["first"],row["last"]
        if (not isinstance(key,str) or not key or key in tasks
            or type(a)!=int or type(b)!=int or not 1<=a<=b<=len(units)
            or not isinstance(row["goal"],str) or not row["goal"].strip()):
            raise ValueError("invalid focused passage plan")
        spans.append((a,b))
        tasks[key]={"first_sentence":str(a),"last_sentence":str(b),
                    "goal":row["goal"]}
    ordered=sorted(spans)
    if any(b>=c for (a,b),(c,d) in zip(ordered,ordered[1:])):
        raise ValueError("focused passage plan overlaps")
    request={k:v for k,v in payload.items() if k not in {
        "original_story","previous_author_proposals","duration_guidance","editorial_focus"}}
    request["story_sentences"]={str(i+1):s for i,s in enumerate(units)}
    request["passages_to_rewrite"]=tasks
    schema=whole.team.obj({key:whole.team.STR for key in tasks})
    return request,schema


def focused_passage_result(whole,story,identity,plan,raw):
    if set(raw)!={row["id"] for row in plan}:
        raise ValueError("focused author output missing passage keys")
    patches={"revisions":[{"first_sentence":str(row["first"]),
                           "last_sentence":str(row["last"]),
                           "replacement":raw[row["id"]]}
                          for row in plan]}
    revised,_=apply_revisions(whole,story,identity,patches)
    return {"story":revised}


def recover_short_passage_draft(whole,data,story,tier,plan,provenance,original,latest_sha):
    """Recover the exact successful Gemma generation, rejected for short length.

    Reconstruct for further writing only. Do not waive the final story,
    independent quality, factual, or renderer contracts.
    """
    import json
    folder=Path(os.environ["PURFFLE_WHOLE_SHORT_RECOVERY"])
    expected=os.environ["PURFFLE_WHOLE_SHORT_RAW_SHA"]
    prior=read(folder/"reused-editor-checkpoint.json")
    current=read(whole.OUT/"reused-editor-checkpoint.json")
    base=read(folder/f"reused-latest-{tier}.json")
    current_base=read(whole.OUT/f"reused-latest-{tier}.json")
    saved=read(folder/f"whole-polish-{tier}.json")
    patch=read(folder/f"whole-passage-output-{tier}.json")
    if (not isinstance(prior,dict) or prior!=current
        or not isinstance(base,dict) or base!=current_base
        or base.get("story")!=story or base.get("story_sha256")!=signature(story)
        or not isinstance(saved,list) or len(saved)!=1 or not isinstance(patch,dict)):
        raise ValueError("short draft recovery identity mismatch")
    row=saved[0]
    raw=patch["raw"]
    if (row.get("state")!="rejected"
        or not str(row.get("reason","")).startswith("whole story structural capacity ")
        or row.get("original_story_sha256")!=signature(original)
        or row.get("latest_author_raw_sha256")!=latest_sha
        or row.get("revision_base_sha256")!=signature(story)
        or patch.get("base_sha256")!=signature(story)
        or row.get("revision_author")!=provenance or patch.get("revision_author")!=provenance
        or row.get("passage_plan")!=plan or patch.get("plan")!=plan
        or row.get("raw_passage_replacements")!=raw or signature(raw)!=expected):
        raise ValueError("short draft recovery provenance mismatch")
    telemetry=[json.loads(line) for line in (folder/"model-attempts.jsonl").read_text().splitlines() if line.strip()]
    if not any(t.get("model")==provenance["creative_editor_tier"]
               and t.get("role")=="whole_documentary_writer" and t.get("status")=="accepted_json"
               and t.get("category")=="none" and t.get("wall_seconds",0)>0 for t in telemetry):
        raise ValueError("short draft lacks completed author telemetry")
    focused_passage_payload(whole,story,{},plan)
    if set(raw)!={row["id"] for row in plan}:
        raise ValueError("short draft passage coverage mismatch")
    revisions={"revisions":[{"first_sentence":str(row["first"]),"last_sentence":str(row["last"]),
                              "replacement":raw[row["id"]]} for row in plan]}
    draft,_=assemble_revisions(whole,story,revisions)
    words=whole.count_words(draft)
    if (draft==story or words>=whole.SPOKEN_TOTAL[data["scope"]["language"]][0]
        or not draft or not str(row["reason"]).endswith(f"actual={words}")):
        raise ValueError("short draft rejection does not match reconstructed narration")
    recovered={"state":"recovered_unapproved_short_draft","base_story_sha256":signature(story),
               "raw_sha256":expected,"story_sha256":signature(draft),"words":words,
               "revision_author":provenance,"raw_passage_replacements":raw,"story":draft}
    write(whole.OUT/f"recovered-short-{tier}.json",recovered)
    return recovered


def revision_author_tier(base_tier,*,verified_base=False,passage_plan=False):
    """Use a different existing pinned writer only for an explicit continuation."""
    from local_llm import WRITER_TEAM
    author=os.getenv("PURFFLE_WHOLE_CREATIVE_EDITOR_TIER","") or base_tier
    if author not in WRITER_TEAM:
        raise ValueError("creative revision author must be a pinned writer")
    if author!=base_tier and not (verified_base and passage_plan):
        raise ValueError("cross-author polish requires a verified passage continuation")
    return author


def polish_story(whole,data,story,tier,style):
    original=story
    story,style,latest_sha=recover_latest_revision(whole,data,story,tier,style)
    recovered=[]
    hints=[]
    # Latest full revisions already incorporate previous author proposals.
    # Avoid loading both complete versions into the finite local context.
    if latest_sha is None:
        recovered=recover_prior_polish(whole,data,original,tier,style)
        if recovered:
            raw=recovered[-1]["raw"]
            hints=[r.get("replacement","") for r in raw.get("revisions",[])
                   if isinstance(r,dict) and isinstance(r.get("replacement"),str)]
    payload={"topic":data["scope"]["topic"],"language":data["scope"]["language"],
             "original_story":story,"editor_feedback":style["revision"],
             "editor_dimension_reasons":style.get("dimension_reasons",{}),
             "previous_author_proposals":hints,"references":editorial_references(data),
             "editorial_focus":os.getenv("PURFFLE_WHOLE_EDITOR_FOCUS",""),
             "duration_guidance":whole.narration_target(data["scope"]["language"])}
    preserve=bool(os.getenv("PURFFLE_WHOLE_REVISION_BASE_SHA"))
    # Avoid competing or repetitive instructions and excessive context.
    # Keep the entire narration and real source passages. Only the focused
    # author continuation gets the short, audience-first revision brief.
    if preserve:
        payload.pop("previous_author_proposals",None)
        payload.pop("duration_guidance",None)
        payload["editor_dimension_reasons"]={k:v for k,v in payload["editor_dimension_reasons"].items()
                                              if style.get("scores",{}).get(k,10)<=8}
        system=(
            "Polish this existing documentary in its own voice. Your creative priority is to hook the listener immediately, "
            "sustain curiosity with surprising real discoveries, and deliver an earned, memorable ending. Keep the central question, "
            "strong passages, opening idea and natural narrative sequence; avoid a new story or unrelated tangents. "
            "Make only useful improvements to flow, repetition, clarity, and material factual errors. "
            "Use the supplied evidence and editorial notes; qualify observations and omit unsupported claims. "
            "Use natural spoken language and vivid faithful analogies, not academic exposition or spoken citations. "
            "Keep the complete substantive narrative; no fixed word count or edit count. "
            "Return only the full revised story in the requested language.")
    else:
        system=(
            "You are the original documentary author. Improve the entire continuous spoken story using the actual references "
            "and editorial feedback. Prioritize a compelling truthful hook, sustained curiosity, fresh discoveries, natural speech, "
            "a coherent exact answer and a memorable payoff. Remove filler, repetition, jargon and unsupported claims. "
            "Preserve strong passages; freely improve weak ones without a fixed structure, length or edit budget. "
            "Treat prior proposals as advice, not evidence. Qualify local observations and model predictions. "
            "Use real facts, accessible simplifications and faithful analogies, not spoken citations or technical headings. "
            "Return the COMPLETE revised story in the requested language.")
    import json
    plan_text=os.getenv("PURFFLE_WHOLE_PASSAGE_PLAN","")
    from local_llm import MODELS,local_model_id
    author=revision_author_tier(tier,verified_base=preserve and latest_sha is not None,
                                passage_plan=bool(plan_text))
    provenance={"base_writer":local_model_id(tier),"creative_editor":local_model_id(author),
                "creative_editor_tier":author,"creative_editor_model_sha256":MODELS[author][2],
                "base_story_sha256":signature(story)}
    record={"original_story_sha256":signature(original),"revision_base_sha256":signature(story),
            "latest_author_raw_sha256":latest_sha,"revision_author":provenance,
            "recovered_raw_sha256":[r["raw_sha256"] for r in recovered]}
    print("[WHOLE CREATIVE EDITOR]",provenance,flush=True)
    try:
        if os.getenv("PURFFLE_WHOLE_SHORT_RECOVERY"):
            if not preserve or latest_sha is None or not plan_text:
                raise ValueError("short draft recovery requires verified passage continuation")
            plan=json.loads(plan_text)
            short=recover_short_passage_draft(whole,data,story,tier,plan,provenance,original,latest_sha)
            record["recovered_short_draft"]={k:v for k,v in short.items()
                                              if k not in {"story","raw_passage_replacements"}}
            # Prior output is genuinely new narration but too compressed. Give
            # the author room to develop substantial new discoveries, not padding.
            # Keep both the factual references and the original question.
            request={"topic":payload["topic"],"language":payload["language"],
                     "short_documentary_draft":short["story"],
                     "references":editorial_references(data,review=True),
                     "editorial_focus":payload["editorial_focus"],
                     "duration_guidance":whole.narration_target(data["scope"]["language"])}
            system=(
                "You are a creative YouTube documentary storyteller. Develop this compressed draft into a full, immersive documentary "
                "that answers the exact question, hooks immediately and rewards curiosity with fresh discoveries. "
                "This draft is too short because useful detail was cut; restore depth through real hunting and survival examples "
                "from the references, not repetition, filler or unrelated ecology. Aim naturally for roughly 1500-1750 English words "
                "or 1450-1750 German words so the documentary has room to breathe; the duration target is advisory, not a writing quota. "
                "Preserve the opening contrast, central topic and strongest ideas; improve the pacing and use concrete spoken storytelling. "
                "Give the audience more of the actual hunt, including how prey size changes tactics, stalking versus group hunts, "
                "why splitting a pride matters, timing near waterholes, what happens after a kill, and male coalitions where supported. "
                "Make each development earn its place. Use local observations as local observations, models as predictions, "
                "and avoid invented certainty, anthropomorphism, generic morals or unsupported causal claims. "
                "End with one memorable answer to the opening. Return the entire new continuous spoken story in the requested language, "
                "without headings or commentary.")
            raw=whole.exact_whole_completion(author,system,request,whole.SCHEMA,max_tokens=3100,temperature=.4)
            record["raw"]=raw
            validate_revised_story(whole,short["story"],data["scope"],raw)
        elif plan_text:
            if not preserve or latest_sha is None:
                raise ValueError("focused passage plan requires verified revision base")
            plan=json.loads(plan_text)
            request,schema=focused_passage_payload(whole,story,payload,plan)
            system=(
                "You are a creative YouTube documentary editor, writing vivid NEW spoken narration for the requested passages. "
                "Use the supplied full story as continuity context, not text to copy. Lead with concrete discoveries, sustain curiosity, "
                "make the listener feel the stakes, and deliver an earned memorable ending. Keep the exact question central. "
                "Use the real references and each passage goal; correct material errors, remove repetition, and use natural spoken language. "
                "You may freely replace, expand or combine ideas inside the requested ranges. The surrounding narration stays intact automatically. "
                "Return only the requested keys, each containing its complete replacement passage in the requested language, not the original passage or an explanation.")
            record["passage_plan"]=plan
            patch=whole.exact_whole_completion(author,system,request,schema,max_tokens=3100,temperature=.4)
            # Save the actual model output even if assembly later rejects it.
            record["raw_passage_replacements"]=patch
            write(whole.OUT/f"whole-passage-output-{tier}.json",{
                "base_sha256":signature(story),"revision_author":provenance,"plan":plan,"raw":patch})
            raw=focused_passage_result(whole,story,data["scope"],plan,patch)
        else:
            raw=whole.exact_whole_completion(author,system,payload,whole.SCHEMA,max_tokens=3100,temperature=.35)
        record["raw"]=raw
        revised=validate_revised_story(whole,story,data["scope"],raw)
        # No return to the exact original wording to solicit another score.
        validate_revised_story(whole,original,data["scope"],raw)
    except (RuntimeError,ValueError,TypeError,KeyError,AttributeError) as exc:
        record.update(state="rejected",reason=str(exc)[:240])
        write(whole.OUT/f"whole-polish-{tier}.json",[record])
        raise
    # Record actual changes for inspection, not a rigid percentage gate.
    from difflib import SequenceMatcher
    before=whole.sentences(story)
    after=whole.sentences(revised)
    changes=[{"operation":op,"before":before[a:b],"after":after[c:d]}
             for op,a,b,c,d in SequenceMatcher(None,before,after,autojunk=False).get_opcodes() if op!="equal"]
    write(whole.OUT/f"whole-revision-diff-{tier}.json",{
        "base_sha256":signature(story),"revision_sha256":signature(revised),
        "focused":preserve,"base_words":whole.count_words(story),"revised_words":whole.count_words(revised),
        "changes":changes,"state":"diagnostic_only"})
    record.update(state="accepted_for_independent_review",revised_story_sha256=signature(revised),
                  revised_story=revised)
    write(whole.OUT/f"whole-polish-{tier}.json",[record])
    return revised
