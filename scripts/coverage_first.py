"""Bounded real-picture + answer evidence preflight, then measured narration."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
import math
import re
import shutil
import tempfile
import threading
import time
from batch import write_json,publish_progress

MIN_COVERAGE=12.0
VISUAL_BUDGET=480
RESUME_VISUAL_BUDGET=210

class CoverageInputError(RuntimeError):
    pass

def initial_word_budget(seconds,language):
    if not math.isfinite(seconds) or seconds<MIN_COVERAGE:
        raise RuntimeError("coverage_insufficient: less than 12 verified picture seconds")
    return min(85,math.floor((seconds-1.6)*(2.15 if str(language).startswith("de") else 2.35)))

def prepare_inputs(studio,settings,topic,*,story_callback=None):
    from science_sources import plan_research_search,discover_answer_evidence
    from theme_story import use_theme
    from hybrid_visual import use_hybrid
    from theme_montage import prepare_theme_pool, usable_picture_pool
    from media_first import _grounded_candidates
    from question_grounding import animal_subjects,research_family
    from topic_footage import related_to_topic
    from production_checkpoint import production_store,evidence_from,evidence_data,safe_put,load_approved_story
    publish_progress("coverage_first_story","research")
    stage_cache=production_store(topic,settings)
    cached=stage_cache.get("research",str(topic)) if stage_cache else None
    evidence=None
    if cached:
        try:
            evidence=evidence_from(cached["evidence"])
            plan=(str(cached["plan"][0]),tuple(cached["plan"][1]))
            print("[CHECKPOINT RESUMED] retrieved sources and research plan",flush=True)
        except (ValueError,TypeError,KeyError,IndexError):
            evidence=None
    approved=load_approved_story(stage_cache,topic,settings)
    from shorts_source_preview import evidence_for
    from autonomous_shorts import enabled as autonomous_enabled
    curated_preview=None if autonomous_enabled() else evidence_for(topic,settings.language)
    if curated_preview is not None:
        evidence=curated_preview
        approved=None
        plan=(topic,())
    import os
    resume_only=os.getenv("PURFFLE_CHECKPOINT_ONLY_RETRY")=="1"
    if approved and evidence is None:
        evidence=approved[3]
        saved_plan=approved[4].get("plan")
        if saved_plan and len(saved_plan)==2:
            plan=(str(saved_plan[0]),tuple(saved_plan[1]))
        else:
            plan=(topic,())
    if resume_only and not approved:
        raise CoverageInputError("checkpoint_recovery_unavailable: no compatible fully approved story; no redrafting")
    if evidence is None:
        # English needs no translation; retrieve directly with existing
        # search vocabulary. Spend a planning call only if retrieval fails.
        from science_sources import _official_kind
        from topic_footage import deterministic_stock_shots
        from v916_quality import enabled as v916_enabled
        from audience_text import catalog_plan
        exact_plan=catalog_plan(topic) if v916_enabled() else None
        if exact_plan is not None:
            plan=exact_plan
        elif str(settings.language).startswith("en") or (_official_kind(topic) and deterministic_stock_shots(topic)):
            plan=(topic,())
        else:
            plan=plan_research_search(studio.llm,topic,settings.language)
    resume_total=None
    saved_voice=None
    if approved:
        from production_checkpoint import load_voice
        saved_voice=load_voice(stage_cache,approved[0],settings)
        if saved_voice:
            from purffle_shorts.pipeline import END_PAD
            resume_total=float(saved_voice.duration)+END_PAD
            if not 0<resume_total<60:
                resume_total=None
    visual_topic=plan[0] if str(settings.language).startswith("de") else topic
    # A translated search plan cannot replace an explicitly named species.
    original_animals=animal_subjects(topic)
    if original_animals and animal_subjects(visual_topic)!=original_animals:
        visual_topic=topic
    # Finish any visual vocabulary LLM call before parallel research. The
    # visual verifier only uses local vision models, not the shared router.
    with use_theme(),use_hybrid():
        plans=stage_cache.get("visual-plans",visual_topic) if stage_cache else None
        if not plans:
            plans=[p for p in _grounded_candidates(visual_topic) if related_to_topic(visual_topic,p['object'],p['visual_search_query'])]
            if not plans and not animal_subjects(visual_topic) and not research_family(visual_topic):
                plans=_grounded_candidates(visual_topic,studio.llm)
            if plans:
                safe_put(stage_cache,"visual-plans",visual_topic,plans)
    start=time.monotonic()
    stop=threading.Event()
    voice_target=[None]
    def collect_picture():
        from theme_delivery import enabled as theme_delivery
        with use_theme(),use_hybrid():
            return prepare_theme_pool(visual_topic,settings,None,None,
                coverage_first=True,budget_seconds=1200 if autonomous_enabled() else 900 if theme_delivery() or (curated_preview is not None and os.getenv("PURFFLE_SHORTS_VISUAL_RETRY")=="1") else RESUME_VISUAL_BUDGET if resume_only else VISUAL_BUDGET,candidate_plans=plans,
                stop=stop.is_set,allow_incomplete=story_callback is not None,
                stage_cache=stage_cache,resume_total=resume_total,measured_target=lambda:voice_target[0])
    # For the writer team, defer all visual inference until approved speech.
    # Other profiles retain their existing parallel footage preflight.
    serial=os.getenv("PURFFLE_WRITER_TEAM")=="1" and os.getenv("PURFFLE_LOCAL_ONLY")=="1"
    with ThreadPoolExecutor(max_workers=1,thread_name_prefix="theme-picture") as executor:
        future=None if serial else executor.submit(collect_picture)
        def get_palette(total=None):
            nonlocal future
            if serial and future is None:
                from local_llm import release_instance
                release_instance()
                print("[MEMORY PHASE] text finished; starting picture verification",flush=True)
            if total is not None:
                voice_target[0]=float(total)
            if future is None:
                future=executor.submit(collect_picture)
            try:
                palette=future.result()
            except Exception as exc:
                raise CoverageInputError(str(exc)) from exc
            if story_callback is None and not usable_picture_pool(palette.capacities):
                raise CoverageInputError("coverage_insufficient: initial search did not reach 12 verified seconds")
            print("[COVERAGE FIRST] Real clips:",len(palette.items),"available seconds:",round(sum(palette.capacities),3),
                  "preflight elapsed seconds:",round(time.monotonic()-start,2),flush=True)
            return palette
        try:
            research_started=time.monotonic()
            if evidence is None:
                # The combined editorial/material-fact review is the gate
                # for the actual narration. Do not separately gate retrieved
                # passages on another model's quote formatting.
                if autonomous_enabled():
                    from autonomous_shorts import research
                    evidence,actual_plan=research(topic,settings.language,studio.llm,plan)
                else:
                    evidence,actual_plan=discover_answer_evidence(topic,settings.language,studio.llm,search_plan=plan,screen=False)
                if stage_cache:
                    safe_put(stage_cache,"research",str(topic),{"evidence":evidence_data(evidence),"plan":actual_plan})
            else:
                actual_plan=plan
            import os
            if os.getenv("SCIENCE_REPORT"):
                from science_sources import _report
                _report(Path(os.environ["SCIENCE_REPORT"]),evidence,"retrieved_sources_pending_narration_review")
            print("[STAGE TIMING] research_and_source_review_seconds=",round(time.monotonic()-research_started,2),flush=True)
            if story_callback is not None:
                publish_progress("coverage_first_story","story")
                return story_callback(evidence,actual_plan,get_palette,(stage_cache,approved,saved_voice))
            return evidence,actual_plan,get_palette()
        finally:
            stop.set()

@dataclass
class PreparedVoice:
    speech: object
    narration: str
    language: str
    total: float
    directory: Path
    end_pad: float = .6

def fit_end_padding(speech_seconds,coverage,default_pad=.6):
    """Only unused end silence may shrink; no speech or captions are cut.
    Keep at least 0.25 s of breathing room plus a full 30-fps frame reserve.
    """
    speech_seconds=float(speech_seconds)
    coverage=float(coverage)
    if not all(math.isfinite(x) for x in (speech_seconds,coverage,default_pad)):
        return None
    available=math.floor((coverage-speech_seconds-1./30)*1000)/1000
    return min(default_pad,available) if available>=.25 else None

def measure_candidate(studio,settings,screenplay,directory,coverage,*,extend=None,on_speech=None,stage_cache=None,cached_speech=None):
    from purffle_shorts.pipeline import END_PAD
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    started=time.monotonic()
    from production_checkpoint import load_voice,save_voice
    speech=cached_speech if cached_speech is not None else load_voice(stage_cache,screenplay,settings)
    if speech is None:
        speech=studio._speak(screenplay,directory,settings)
        save_voice(stage_cache,speech,screenplay,settings)
    else:
        import os
        if os.getenv("VOICE_REPORT"):
            write_json(Path(os.environ["VOICE_REPORT"]),{"state":"ready","language":settings.language,
                "narrator_lock":True,"engine":"piper","voice":speech.voice,"timing":speech.timing,
                "duration":speech.duration,"word_count":len(speech.words),"provenance":speech.provenance,
                "attempts":[{"engine":"piper","status":"ok","checkpoint_reused":True}]})
    tts_seconds=round(time.monotonic()-started,3)
    extension_seconds=0.
    total=round(float(speech.duration)+END_PAD,3)
    if not math.isfinite(total) or total<=0:
        raise RuntimeError("coverage_story_unfit: invalid measured narration")
    from v9_quality import retention_enabled,retention_duration_ok
    if retention_enabled() and not retention_duration_ok(total):
        return {"state":"duration_outside_target","duration":total,"tts_seconds":tts_seconds,"picture_extension_seconds":0.0},None
    if on_speech is not None:
        on_speech(speech,screenplay,settings)
    count=len(re.findall(r"\b[\w'-]+\b",str(screenplay.narration)))
    end_pad=END_PAD
    if total>coverage and total<60 and extend is not None:
        started=time.monotonic()
        # The parallel pool may not have returned yet. Pass the original
        # target; the resolver can skip costly extension for a pad-only gap.
        coverage=max(coverage, float(extend(total)))
        extension_seconds=round(time.monotonic()-started,3)
    if total>coverage and total<60:
        shorter_pad=fit_end_padding(speech.duration,coverage,END_PAD)
        if shorter_pad is not None:
            end_pad=shorter_pad
            total=round(float(speech.duration)+end_pad,3)
            print("[COVERAGE FIT] preserved exact narration; end padding",END_PAD,"->",end_pad,flush=True)
    timing={"tts_seconds":tts_seconds,"picture_extension_seconds":extension_seconds,
            "end_pad_seconds":end_pad,"original_end_pad_seconds":END_PAD}
    if total<=coverage+1e-6 and total<60:
        return {"state":"fits","duration":total,**timing},PreparedVoice(speech,str(screenplay.narration),settings.language,total,directory,end_pad)
    limit=59. if total>=60 else min(coverage,59.)
    budget=max(0,math.floor(count*max(0.,limit-END_PAD-.65)/max(.1,total-END_PAD)))
    return {"state":"too_long","duration":total,"next_word_budget":budget,**timing},None

def preserve_approved_voice(speech,screenplay,settings,report_dir,*,stage_cache=None):
    """Checkpoint a reviewed narration before any further picture recovery.

    The audio is the real locked Piper output, not a new synthesis. A
    separate partial artifact never implies a validated final video.
    """
    # The validated Piper WAV is already saved with native word timing by
    # save_voice. Retain the original bytes for failure diagnostics, without
    # a second lossy export, probe, decode or separate MP3 requirement.
    folder=Path(report_dir)/"approved-narration"
    folder.mkdir(parents=True,exist_ok=True)
    import wave
    with wave.open(str(speech.audio),"rb") as wav:
        duration=wav.getnframes()/wav.getframerate()
        if abs(duration-float(speech.duration))>.05:
            raise ValueError("Approved PCM duration mismatch")
    temp_audio=folder/"narration.tmp.wav"
    shutil.copyfile(speech.audio,temp_audio)
    temp_audio.replace(folder/"narration.wav")
    proof={"state":"preserved_original","source":"approved dry Piper narration",
           "format":"wav","duration":duration,"bytes":(folder/"narration.wav").stat().st_size}
    text=str(screenplay.narration)
    temp=folder/"narration.tmp.txt"
    temp.write_text(text+"\n",encoding="utf-8")
    temp.replace(folder/"narration.txt")
    write_json(folder/"report.json",{"state":"approved_narration_only",
        "publication_ready":False,"language":settings.language,"narration":text,
        "audio":proof})
    return proof


def draft_for_coverage(studio,settings,topic,evidence,search_plan,palette,report_dir,*,checkpoint_context=None,recovery_context=None):
    import os
    from theme_story import draft_theme_story
    from simple_story import draft_story
    from visual_language_review import release_engines
    from production_checkpoint import production_store,load_approved_story
    # The parallel preflight already validated the exact story and WAV.
    # Reuse those objects rather than repeating normalization, hash and timing checks.
    if checkpoint_context is None:
        stage_cache=production_store(topic,settings)
        resumed=load_approved_story(stage_cache,topic,settings)
        saved_voice=None
    else:
        stage_cache,resumed,saved_voice=checkpoint_context
    saved_narration=str(resumed[0].narration) if resumed else None
    # Initial draft is independent of the picture budget. Only the actual
    # approved Piper audio may trigger extension and then a targeted edit.
    resolve_palette=palette if callable(palette) else lambda total=None,palette=palette:palette
    palette=None
    coverage=0.
    # Only measured Piper duration can introduce an approximate revision
    # word budget. Let the original story find its natural length.
    budget=None
    directory=Path(tempfile.mkdtemp(prefix="coverage-voice-",dir=str(Path(report_dir).resolve())))
    prepared=None
    measured=[]
    extension_attempted=False
    shortening_requested=False
    shortening_rounds=0
    story_started=time.monotonic()
    first_approved_seconds=None
    picture_wait_seconds=0.
    def try_extend(total):
        nonlocal coverage, extension_attempted
        if not extension_attempted and palette.extend is not None:
            extension_attempted=True
            palette.extend(total)
            coverage=sum(palette.capacities)
        return coverage
    def checkpoint(speech,screenplay,settings):
        from shorts_source_preview import METHOD
        if evidence.method in (METHOD,'autonomous_source_preview'):
            return  # Do not export unapproved narration as an approved checkpoint.
        try:
            preserve_approved_voice(speech,screenplay,settings,report_dir,stage_cache=stage_cache)
        except Exception as exc:
            # Failure diagnostics are not a production gate. The original
            # prepared audio and final MP4 validation remain independent.
            print("[APPROVED VOICE CHECKPOINT] failed:",type(exc).__name__,flush=True)
    def resolve_and_extend(total):
        nonlocal palette,coverage,picture_wait_seconds
        if __import__("os").getenv("PURFFLE_WRITER_TEAM")=="1":
            from local_llm import release_instance
            release_instance()
        if palette is None:
            started=time.monotonic()
            try:
                palette=resolve_palette(total)
                if recovery_context is not None:
                    recovery_context['palette']=palette
                coverage=sum(palette.capacities)
            finally:
                picture_wait_seconds+=round(time.monotonic()-started,3)
        try:
            # Preserve approved speech and use the existing picture recovery.
            from purffle_shorts.pipeline import END_PAD
            from v9_quality import retention_enabled,retention_pool_ready
            if retention_enabled() and not retention_pool_ready(palette.capacities,total):
                try_extend(total)
                if not retention_pool_ready(palette.capacities,total):
                    from v918_recovery import enabled as v918_enabled, picture_limit
                    limit=picture_limit(palette.capacities) if v918_enabled() else None
                    if limit is None:
                        raise CoverageInputError("v93_insufficient_distinct_verified_picture: insufficient independent verified clips at measured duration" if v918_enabled() else "v93_insufficient_distinct_verified_picture: 7–12 independent clips required at measured duration")
                    # Return only capped, independently verified seconds. The
                    # normal measure_candidate path will request a new script.
                    coverage=limit
                    print("[V918 PICTURE LIMIT]",round(limit,3),"seconds; compact independently reviewed script required",flush=True)
                    return coverage
                return coverage
            if total>coverage and fit_end_padding(total-END_PAD,coverage,END_PAD) is not None:
                return coverage
            return try_extend(total) if total>coverage else coverage
        finally:
            release_engines()
            if __import__('os').getenv('PURFFLE_WRITER_TEAM')=='1':
                from siglip_review import release_engine
                release_engine()
    def check(screenplay):
        nonlocal prepared,first_approved_seconds,shortening_requested,shortening_rounds
        publish_progress("coverage_first_story","voice_and_picture_fit")
        if first_approved_seconds is None:
            first_approved_seconds=round(time.monotonic()-story_started,3)
        trial=directory/str(len(measured)+1)
        # Piper and checkpoint export happen before waiting for a long
        # visual future. A picture exception cannot erase the approved audio.
        wait_before = picture_wait_seconds
        # A speculative shorter revision must not overwrite the original
        # approved story/WAV or its native timing unless it actually fits.
        revising=shortening_requested
        from delivery_recovery import enabled as recovery_enabled
        def preserve_for_recovery(speech,screenplay,settings):
            if recovery_context is not None and recovery_enabled() and not revising:
                recovery_context.update(speech=speech,screenplay=screenplay,evidence=evidence)
            if not revising:
                checkpoint(speech,screenplay,settings)
        result,prepared=measure_candidate(studio,settings,screenplay,trial,coverage,
            extend=resolve_and_extend,on_speech=preserve_for_recovery,
            stage_cache=None if revising else stage_cache,
            cached_speech=saved_voice if str(screenplay.narration)==saved_narration else None)
        if revising and prepared is not None:
            from production_checkpoint import save_voice
            save_voice(stage_cache,prepared.speech,screenplay,settings)
            checkpoint(prepared.speech,screenplay,settings)
        # The callback also waits for the initial parallel picture search.
        # Report that wait separately from genuine extension time.
        result["picture_extension_seconds"] = round(max(0., result["picture_extension_seconds"]
            - (picture_wait_seconds - wait_before)), 3)
        measured.append(result)
        print("[COVERAGE FIRST] Actual voice",result,"coverage",round(coverage,3),flush=True)
        # Autonomous mode can try a genuinely shorter source-reviewed story
        # before resorting to repeated footage. Preserve the original recovery
        # package until a replacement has measured voice coverage.
        if evidence.method=="autonomous_source_preview" and result["state"]!="fits":
            return result
        if recovery_enabled() and recovery_context is not None and result["state"]!="fits" and result["duration"]<60:
            raise CoverageInputError("coverage_insufficient: deliver verified moving-video reuse before rewriting narration")
        from shorts_source_preview import visual_retry
        if evidence.method=="source_linked_editor_preview" and visual_retry(topic):
            return result
        if result["state"]!="fits" and result["duration"]<60:
            # Measured speech is authoritative. A failed 108-word revision
            # must not discard 29 seconds of real footage (#62). Use a
            # conservative target, then allow one further measured correction.
            if shortening_rounds<2 and coverage>=MIN_COVERAGE and result["next_word_budget"]>=20:
                shortening_rounds+=1
                shortening_requested=True
                result["next_word_budget"]=min(result["next_word_budget"],
                    initial_word_budget(coverage,settings.language))
                print("[COVERAGE RECOVERY] Targeted shorter answer",shortening_rounds,
                      "word target",result["next_word_budget"],"; original WAV retained until fit",flush=True)
            else:
                raise CoverageInputError("coverage_insufficient: verified footage cannot cover the approved voice after recovery")
        if result["state"]!="fits":
            publish_progress("coverage_first_story","story")
        return result
    try:
        if resumed:
            screenplay,pick,writer,evidence,data=resumed
            from short_recovery import save_reviewed_script
            from science_sources import _report
            save_reviewed_script(screenplay,settings.language,topic)
            _report(Path(os.getenv("SCIENCE_REPORT",str(Path(report_dir)/"science-report.json"))),
                    evidence,"audience_editorial_review",checks=data["quality"]["claim_anchors"],claim_ledger=data["quality"]["independent_claim_review"].get("claim_ledger",[]))
            write_json(Path(report_dir)/"editorial-quality-report.json",{"state":"passed",
                "attempts":data["quality_attempts"]+[data["quality"]],
                "selected_attempt":data["quality"]["attempt"],"checkpoint_reused":True})
            print("[CHECKPOINT RESUMED] approved story without text-model calls",flush=True)
            result=check(screenplay)
            if result["state"]!="fits":
                if os.getenv("PURFFLE_PARALLEL_RENDER")=="1":
                    raise CoverageInputError("coverage_insufficient: preserve independently approved story and voice; no render-stage rewrite")
                if not shortening_requested and os.getenv("PURFFLE_CHECKPOINT_ONLY_RETRY")=="1":
                    raise CoverageInputError("coverage_insufficient: resumed approved narration exceeds format duration")
                budget=max(12,result["next_word_budget"])
                initial_duration_candidate=(screenplay,pick,writer)
                resumed=None
            else:
                initial_duration_candidate=None
        else:
            initial_duration_candidate=None
        from shorts_source_preview import METHOD,draft as preview_draft,record as preview_record
        from autonomous_shorts import METHOD as AUTONOMOUS_METHOD,draft as autonomous_draft,research as autonomous_research,merge_source_bundles
        if evidence.method==AUTONOMOUS_METHOD:
            from v9_quality import retention_enabled,probe_retention_voice,next_retention_word_target
            voice_probe=(lambda candidate:probe_retention_voice(studio,settings,candidate,directory)) if retention_enabled() else None
            try:
                screenplay,pick,writer=autonomous_draft(studio,settings,topic,evidence,report_dir,measure_voice=voice_probe)
            except RuntimeError as error:
                if not str(error).startswith('autonomous_story_unavailable:'):
                    raise
                # A failed draft is not proof that its sources are useless.
                # Preserve them and enrich the pool with additional references.
                try:
                    fresh,search_plan=autonomous_research(topic,settings.language,studio.llm,search_plan,
                        exclude_urls=tuple(s['url'] for s in evidence.sources))
                    evidence=merge_source_bundles(evidence,fresh)
                except RuntimeError as research_error:
                    print("[AUTONOMOUS SOURCE REFRESH]",str(research_error)[:180],flush=True)
                screenplay,pick,writer=autonomous_draft(studio,settings,topic,evidence,report_dir,
                    feedback="Prefer one directly supported central finding. Check the exact citation for each claim.",measure_voice=voice_probe)
            result=check(screenplay)
            from v9_quality import retention_enabled,retention_duration_ok,retention_pool_ready
            if retention_enabled() and result["state"]=="duration_outside_target":
                words=len(str(screenplay.narration).split())
                target_words=next_retention_word_target(words,result["duration"])
                screenplay,pick,writer=autonomous_draft(studio,settings,topic,evidence,report_dir,
                    feedback="The measured voice was outside 25–45 seconds. Write the new word target; keep a strong hook, supported cause and payoff.",
                    word_limit=target_words,measure_voice=voice_probe)
                result=check(screenplay)
            from v918_recovery import enabled as v918_enabled, picture_limit, compact_word_target
            if (v918_enabled() and retention_enabled() and result["state"]=="too_long"
                    and palette is not None and (limit:=picture_limit(palette.capacities)) is not None):
                # Full new factual/language review and measured native Piper
                # audio. Never truncate the original or reuse its captions.
                shortening_requested=True
                original_screenplay,original_pick,original_writer=screenplay,pick,writer
                report_paths={Path(report_dir)/"editorial-quality-report.json",
                    Path(os.getenv("SCIENCE_REPORT",str(Path(report_dir)/"science-report.json"))),
                    Path(os.getenv("PURFFLE_REVIEWED_SCRIPT",str(Path(report_dir)/"reviewed-script.json")))}
                if os.getenv("VOICE_REPORT"):
                    report_paths.add(Path(os.environ["VOICE_REPORT"]))
                snapshots={p:p.read_bytes() if p.is_file() else None for p in report_paths}
                words=compact_word_target(len(str(screenplay.narration).split()),result["duration"],limit)
                try:
                    screenplay,pick,writer=autonomous_draft(studio,settings,topic,evidence,report_dir,
                        feedback="Use one directly supported reason. Rewrite the whole story concisely for the measured picture limit.",
                        word_limit=words,measure_voice=voice_probe,picture_limit=limit)
                    result=check(screenplay)
                except (RuntimeError,ValueError) as exc:
                    print("[V918 COMPACT RECOVERY] failed",str(exc)[:180],flush=True)
                if result["state"]!="fits":
                    screenplay,pick,writer=original_screenplay,original_pick,original_writer
                    for path,previous in snapshots.items():
                        if previous is None:
                            path.unlink(missing_ok=True)
                        else:
                            path.write_bytes(previous)
                    raise CoverageInputError("v918_compact_story_could_not_fit_verified_picture")
                if recovery_context is not None:
                    recovery_context.update(speech=prepared.speech,screenplay=screenplay,evidence=evidence)
                print("[V918 COMPACT RECOVERY] reviewed native voice",prepared.total,"seconds",flush=True)
            if not retention_enabled() and result['state']!='fits' and (result['duration']>=60 or result.get('next_word_budget',0)>=12):
                # Do not cut speech/captions or fill with unrelated material.
                # Ask for fewer verified claims, then measure the new WAV.
                shortening_requested=True
                compact_budget=max(12,min(25,result.get('next_word_budget',25)))
                original_screenplay=screenplay
                original_pick,original_writer=pick,writer
                # A failed shorter draft must not relabel the original
                # recovery narration with a different source or voice report.
                report_paths={Path(report_dir)/"editorial-quality-report.json",
                    Path(os.getenv("SCIENCE_REPORT",str(Path(report_dir)/"science-report.json"))),
                    Path(os.getenv("PURFFLE_REVIEWED_SCRIPT",str(Path(report_dir)/"reviewed-script.json")))}
                if os.getenv("VOICE_REPORT"):
                    report_paths.add(Path(os.environ["VOICE_REPORT"]))
                snapshots={p:p.read_bytes() if p.is_file() else None for p in report_paths}
                try:
                    screenplay,pick,writer=autonomous_draft(studio,settings,topic,evidence,report_dir,
                        feedback='Explain only the central supported fact in two short sentences. Match the available footage duration.',
                        word_limit=compact_budget)
                    result=check(screenplay)
                except (RuntimeError,ValueError) as exc:
                    print("[AUTONOMOUS COMPACT RECOVERY] failed:",str(exc)[:180],flush=True)
                    screenplay=original_screenplay
                if result['state']!='fits':
                    screenplay,pick,writer=original_screenplay,original_pick,original_writer
                    for path,previous in snapshots.items():
                        if previous is None:
                            path.unlink(missing_ok=True)
                        else:
                            path.write_bytes(previous)
                if result['state']=='fits' and recovery_context is not None:
                    recovery_context.update(speech=prepared.speech,screenplay=screenplay,evidence=evidence)
            if result['state']!='fits':
                raise CoverageInputError('autonomous preview cannot fit measured verified footage')
            if retention_enabled() and (not retention_duration_ok(prepared.total) or not retention_pool_ready(palette.capacities,prepared.total)):
                raise CoverageInputError('v93_retention_profile_not_met')
        elif evidence.method==METHOD:
            screenplay,pick,writer=preview_draft(topic,settings.language,evidence)
            preview_record(screenplay,topic,settings.language,evidence,report_dir)
            from science_fact_guard import validate_unsourced_quantities
            validate_unsourced_quantities(screenplay,topic,evidence=evidence)
            result=check(screenplay)
            from shorts_source_preview import visual_retry,COMPACT,topic_key
            if result["state"]!="fits" and visual_retry(topic) and coverage>=5.0 and topic_key(topic) in COMPACT:
                screenplay,pick,writer=preview_draft(topic,settings.language,evidence,compact=True)
                validate_unsourced_quantities(screenplay,topic,evidence=evidence)
                print("[SOURCE PREVIEW] exact compact fallback for verified footage shortage",flush=True)
                result=check(screenplay)
                if result["state"]=="fits":
                    preview_record(screenplay,topic,settings.language,evidence,report_dir)
            if result["state"]!="fits":
                raise CoverageInputError("source preview cannot fit measured verified footage")
        elif not resumed:
            _,screenplay,pick,writer,evidence=draft_theme_story(
                studio,settings,topic,evidence,script_only=True,draft_writer=draft_story,
                audience_first=True,search_plan=search_plan,word_budget=budget,duration_check=check,
                stage_cache=stage_cache,initial_duration_candidate=initial_duration_candidate)
        if prepared is None or prepared.narration!=str(screenplay.narration):
            raise RuntimeError("coverage_story_unfit: no measured accepted narration")
        palette.extend=None
        prepared.directory=directory
        write_json(Path(report_dir)/"coverage-first-report.json",{
            "state":"ready","verified_picture_seconds":round(coverage,3),
            "initial_word_budget":budget,"measured_voice_with_pad_seconds":prepared.total,
            "unique_clips":len(palette.items),"extension_attempted":extension_attempted,"measurements":measured,
            "first_editorially_approved_seconds":first_approved_seconds,"picture_wait_seconds":picture_wait_seconds})
        return palette,screenplay,pick,writer,evidence,prepared
    except Exception as exc:
        # Keep the latest independently approved speech trial and its
        # reviewed script for diagnostics; never label it a final MP3/MP4.
        trials=sorted(directory.iterdir(),key=lambda p:int(p.name) if p.name.isdigit() else -1)
        for old in trials[:-1]:
            if old.is_dir():
                shutil.rmtree(old,ignore_errors=True)
        write_json(Path(report_dir)/"coverage-first-report.json",{
            "state":"failed","error":str(exc)[:400],"verified_picture_seconds":round(coverage,3),
            "extension_attempted":extension_attempted,"measurements":measured,
            "first_editorially_approved_seconds":first_approved_seconds,"picture_wait_seconds":picture_wait_seconds,
            "diagnostic_voice_directory":str(trials[-1]) if trials else None})
        if not trials:
            shutil.rmtree(directory,ignore_errors=True)
        raise

@contextmanager
def use_prepared_voice(studio,prepared,*,keep=False):
    if prepared is None:
        yield
        return
    from importlib import import_module
    pipeline=import_module("purffle_shorts.pipeline")
    original=studio._speak
    original_pad=pipeline.END_PAD
    # The pinned renderer computes its actual timeline from this constant.
    # Scoped to this single worker render; audio and native timing unchanged.
    pipeline.END_PAD=prepared.end_pad
    consumed=False
    def speak(screenplay,work,settings):
        nonlocal consumed
        if consumed or str(screenplay.narration)!=prepared.narration or settings.language!=prepared.language or settings.tts_engine!="piper":
            raise RuntimeError("coverage_voice_mismatch: refusing to render a different narration or voice")
        consumed=True
        audio=Path(prepared.speech.audio)
        target=Path(work)/("prepared-voice"+audio.suffix)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(audio,target)
        return replace(prepared.speech,audio=target)
    studio._speak=speak
    try:
        yield
    finally:
        studio._speak=original
        pipeline.END_PAD=original_pad
        if not keep:
            shutil.rmtree(prepared.directory,ignore_errors=True)
