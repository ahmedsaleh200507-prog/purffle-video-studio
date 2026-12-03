"""Countdown mode: five independently verified subject pools, one locked renderer."""
from pathlib import Path
from contextlib import contextmanager
import os
import tempfile
from countdown_story import RANKS,is_countdown,validate_plan,select_plan,validated_narration,check_review,write_and_review

def allocate_entry_durations(timeline,capacities,groups,total):
    from theme_montage import allocate_durations
    if len(timeline)!=5 or len(groups)!=5:
        raise RuntimeError("countdown_timing_requires_five_entries")
    durations=[]; records=[]; offset=0
    for i,(tm,g) in enumerate(zip(timeline,groups)):
        if tm.index!=i or g["rank"]!=RANKS[i]:
            raise RuntimeError("countdown_timing_order_mismatch")
        start,end=float(tm.start),float(tm.end)
        count=g["clip_count"]
        if end-start<1.2 or type(count) is not int or count<1 or offset+count>len(capacities):
            raise RuntimeError("countdown_missing_entry_footage")
        lengths=allocate_durations(end-start,capacities[offset:offset+count])
        durations.extend(lengths)
        records.append({"rank":g["rank"],"subject":g["subject"],"question":g["question"],
                        "start":round(start,3),"end":round(end,3),
                        "shot_indices":list(range(offset+1,offset+count+1))})
        offset+=count
    if offset!=len(capacities) or abs(sum(durations)-total)>.003:
        raise RuntimeError("countdown_total_timing_mismatch")
    return durations,records

def validate_final_timeline(report):
    from question_grounding import animal_subjects
    entries=report.get("countdown_entries",[])
    scenes=report.get("scenes",[])
    timeline=report.get("visual_timeline",[])
    validate_plan([{"rank":g["rank"],"subject":g["subject"],"question":g["question"]} for g in entries])
    if len(scenes)!=len(timeline):
        raise RuntimeError("countdown_missing_rendered_shot")
    covered=[]
    for group in entries:
        indices=group.get("shot_indices",[])
        if not indices or any(type(i) is not int or not 1<=i<=len(scenes) for i in indices):
            raise RuntimeError("countdown_missing_entry_footage")
        covered.extend(indices)
        if abs(timeline[indices[0]-1]["start"]-group["start"])>.003 or abs(timeline[indices[-1]-1]["end"]-group["end"])>.003:
            raise RuntimeError("countdown_shot_boundary_mismatch")
        for idx in indices:
            row=scenes[idx-1]
            timing=timeline[idx-1]
            if (row.get("countdown_rank")!=group["rank"] or timing.get("rank")!=group["rank"]
                    or row.get("countdown_subject_topic")!=group["question"]
                    or animal_subjects(row.get("plan",{}).get("object",""))!={group["subject"]}):
                raise RuntimeError("countdown_cross_entry_footage_mismatch")
    if covered!=list(range(1,len(scenes)+1)):
        raise RuntimeError("countdown_shots_missing_or_repeated")
    return True

@contextmanager
def entry_reports(folder):
    folder.mkdir(parents=True,exist_ok=True)
    names={"FOOTAGE_REPORT":"footage-report.json","MEDIA_FIRST_REPORT":"media-first-plan.json"}
    old={k:os.environ.get(k) for k in names}
    try:
        for k,name in names.items():
            os.environ[k]=str(folder/name)
        yield
    finally:
        for k,value in old.items():
            if value is None:
                os.environ.pop(k,None)
            else:
                os.environ[k]=value

def prepare_countdown(studio,settings,topic,report_dir):
    from batch import write_json,publish_progress
    from production_checkpoint import production_store,safe_put,evidence_data,evidence_from,load_voice
    from science_sources import Evidence,discover_answer_evidence,_report
    from purffle_shorts.script import Script,Scene
    from purffle_shorts.topics import Topic
    from purffle_shorts.timing import scene_timeline
    from coverage_first import measure_candidate,preserve_approved_voice,CoverageInputError
    from theme_montage import ThemePalette,prepare_theme_pool,usable_picture_pool
    from theme_story import use_theme
    from hybrid_visual import use_hybrid
    from studio_runtime import StrictVisuals
    from visual_language_review import release_engines
    from short_recovery import save_reviewed_script
    from question_grounding import reference_relevant
    from science_fact_guard import validate_unsourced_quantities
    root=Path(report_dir)
    store=production_store(topic,settings)
    progress={"format":"wildlife_countdown","topic":topic,"state":"research","entries":[]}
    def report_progress():
        write_json(root/"countdown-report.json",progress)
    report_progress()
    publish_progress("coverage_first_story","research")
    saved_plan=store.get("countdown-plan",topic) if store else None
    plan=validate_plan(saved_plan) if saved_plan else select_plan(studio.llm,topic,settings.language)
    safe_put(store,"countdown-plan",topic,plan)
    refs=[]; bundles=[]; entry_stores=[]
    for p in plan:
        substore=production_store(topic+" | "+p["question"],settings)
        entry_stores.append(substore)
        cached=substore.get("research",p["question"]) if substore else None
        bundle=evidence_from(cached) if cached else discover_answer_evidence(
            p["question"],"en",studio.llm,search_plan=(p["question"],()),screen=False)[0]
        safe_put(substore,"research",p["question"],evidence_data(bundle))
        sources=[{**x,"id":str(p["rank"])+"-"+str(x["id"])} for x in bundle.sources
                 if x.get("excerpt") and reference_relevant(p["question"],str(x.get("title","")),str(x["excerpt"]))]
        if not sources:
            raise RuntimeError("science_sources_unavailable: countdown rank "+str(p["rank"]))
        sources=sources[:3]
        refs.append(sources)
        bundles.append(Evidence(p["question"],tuple(sources),"model_screened_reference"))
        progress["entries"].append({**p,"state":"sources_retrieved","source_count":len(sources)})
        report_progress()
    evidence=Evidence(topic,tuple(s for rs in refs for s in rs),"model_screened_reference")
    _report(Path(os.environ["SCIENCE_REPORT"]),evidence,"countdown_sources_retrieved")
    publish_progress("coverage_first_story","story")
    identity={"topic":topic,"plan":plan,"sources":refs}
    cached=store.get("countdown-approved",identity) if store else None
    if cached and check_review(cached.get("review"),plan,refs):
        payload,quality,review,attempts=(cached[k] for k in ("payload","quality","review","attempts"))
        print("[COUNTDOWN CHECKPOINT] exact reviewed narration reused",flush=True)
    else:
        if os.getenv("PURFFLE_CHECKPOINT_ONLY_RETRY")=="1":
            raise CoverageInputError("checkpoint_recovery_unavailable: no reviewed countdown")
        payload,quality,review,attempts=write_and_review(studio,topic,settings.language,plan,refs,
            store=store,report_path=root/"editorial-quality-report.json")
        safe_put(store,"countdown-approved",identity,{"payload":payload,"quality":quality,"review":review,"attempts":attempts})
    lines=validated_narration(payload,plan,settings.language)
    scenes=[Scene(narration=line,search_query=p["subject"]) for line,p in zip(lines,plan)]
    for sc,p in zip(scenes,plan):
        sc.object=p["subject"]
        sc.visual_search_query=p["subject"]
    screenplay=Script(topic=topic,title=topic,hook_text=topic,scenes=scenes,description=topic,
                      hashtags=["#shorts"],category="pets",style="facts",language=settings.language,cast=["Narrator"])
    from types import SimpleNamespace
    for sc,p,bundle in zip(scenes,plan,bundles):
        validate_unsourced_quantities(SimpleNamespace(scenes=[sc]),p["question"],evidence=bundle)
    write_json(root/"editorial-quality-report.json",{"state":"passed","format":"wildlife_countdown",
        "attempts":attempts,"selected_attempt":quality["attempt"]})
    _report(Path(os.environ["SCIENCE_REPORT"]),evidence,"countdown_material_claim_review_passed",checks=review["checks"])
    save_reviewed_script(screenplay,settings.language,topic)
    publish_progress("coverage_first_story","voice_and_picture_fit")
    directory=Path(tempfile.mkdtemp(prefix="countdown-voice-",dir=root))
    _,voice=measure_candidate(studio,settings,screenplay,directory,59.9,stage_cache=store,
                              cached_speech=load_voice(store,screenplay,settings))
    if voice is None:
        raise CoverageInputError("coverage_story_unfit: countdown exceeds 59.9 seconds")
    preserve_approved_voice(voice.speech,screenplay,settings,root)
    timeline=scene_timeline(lines,voice.speech.words,voice.total,settings.language,starts=getattr(voice.speech,"line_starts",None),min_len=1.2)
    if len(timeline)!=5:
        raise CoverageInputError("countdown_timing_requires_five_entries")
    progress.update(state="footage",measured_seconds=voice.total,preferred_duration_met=50<=voice.total<60)
    report_progress()
    combined=ThemePalette(topic,[],[],set(),[],[],voice.total)
    combined.countdown_groups=[]
    rows=[]; opening=None
    registry=matcher=downloader=quality_validator=None
    for i,(p,tm,substore) in enumerate(zip(plan,timeline,entry_stores)):
        need=float(tm.duration)+.08
        with entry_reports(root/("rank-"+str(p["rank"]))),use_theme(),use_hybrid():
            visuals=StrictVisuals(settings,registry=registry,matcher=matcher,downloader=downloader,quality=quality_validator)
            registry,matcher,downloader,quality_validator=visuals.registry,visuals.matcher,visuals.downloader,visuals.quality
            visuals._finish_candidate_budget=True
            pool=prepare_theme_pool(p["question"],settings,None,None,visuals=visuals,
                budget_seconds=210,coverage_first=True,allow_incomplete=True,
                stage_cache=substore,resume_total=need)
            if not usable_picture_pool(pool.capacities,need):
                pool.extend(need)
            if not usable_picture_pool(pool.capacities,need):
                progress["entries"][i].update(state="footage_incomplete",verified_seconds=round(sum(pool.capacities),3))
                report_progress()
                raise CoverageInputError("coverage_insufficient: countdown rank "+str(p["rank"]))
            pool.finalize(need)
            report=visuals.report
            if i==0:
                opening=report["opening_review"]
            selected=report["scenes"]
            if len(selected)!=len(pool.items):
                raise CoverageInputError("countdown_entry_report_mismatch")
            for row in selected:
                rows.append({**row,"index":len(rows)+1,"countdown_rank":p["rank"],"countdown_subject_topic":p["question"]})
            combined.items.extend(pool.items)
            combined.plans.extend(pool.plans)
            combined.capacities.extend(pool.capacities)
            combined.credits.update(pool.credits)
            combined.attempts.extend(pool.attempts)
            combined.countdown_groups.append({**p,"clip_count":len(pool.items)})
            progress["entries"][i].update(state="footage_ready",verified_seconds=round(sum(pool.capacities),3),
                                          clip_count=len(pool.items))
            report_progress()
    release_engines()
    if len({r["sha256"] for r in rows})!=len(rows):
        raise CoverageInputError("countdown_duplicate_footage")
    write_json(Path(os.environ["FOOTAGE_REPORT"]),{"strategy":"theme_montage","format":"wildlife_countdown",
        "state":"footage_ready","visual_topic":topic,"scenes":rows,"opening_review":opening,
        "verified_total_seconds":round(sum(combined.capacities),3),"independent_visual_timeline":True})
    write_json(Path(os.environ["MEDIA_FIRST_REPORT"]),{"strategy":"theme_montage","format":"wildlife_countdown",
        "topic":topic,"state":"footage_ready","entries":progress["entries"],"verified_clips":len(rows)})
    progress.update(state="ready_for_render",verified_clip_count=len(rows))
    report_progress()
    return combined,screenplay,Topic(topic,"manual"),"source_reviewed_wildlife_countdown",evidence,voice
