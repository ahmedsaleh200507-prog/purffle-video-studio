"""A real footage montage independent of speech blocks.

Search the visible topic once, gather individually screened moving clips, and
allocate their verified intervals against the actual narrated duration. No
narration rewrites, images, unverified loops or repeated footage.
"""
from contextvars import ContextVar
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import json
import math
import os
import re
import time

COVERAGE_SHOT_BUDGET = 180
THEME_COMPARE_SECONDS = 210.
THEME_COMPARE_MIN_QUERIES = 2
THEME_PREFERRED_MAX_CUT = 6.5

def preferred_theme_cuts(total):
    from v9_quality import retention_enabled,retention_preferred_cuts
    if retention_enabled():
        return retention_preferred_cuts(total)
    return max(1,min(10,math.ceil(float(total)/4.8)))

def balanced_picture_pool(capacities,total):
    """Soft pacing goal; never reduce verified capacity for delivery."""
    from v9_quality import retention_enabled,retention_pool_ready
    if retention_enabled():
        return retention_pool_ready(capacities,total)
    return (len(capacities)>=min(10,preferred_theme_cuts(total)) and
            sum(min(float(c),THEME_PREFERRED_MAX_CUT) for c in capacities)+1e-6>=float(total))

def compatible_baseline_store(store, directory):
    """Read-only access to the prior successful visual checkpoint.

    Enabled exclusively by the explicit validation workflow after checking
    that all changes since its successful render are montage-planner-only.
    The existing restore gate still checks freshness, hashes, source policy,
    license, region and technical quality; the earlier semantic proof is
    retained because the semantic/technical validators have not changed.
    """
    from copy import copy
    if store is None or not directory:
        return None
    root=Path(directory)
    if not root.is_dir() or root.is_symlink() or root.resolve()==store.root.resolve():
        return None
    previous=copy(store)
    previous.root=root
    previous._stage_roots={}
    return previous

def comparison_slice(remaining, distinct_attempts):
    """Reserve time for other angles instead of giving one alias the pool budget."""
    slots=max(1,THEME_COMPARE_MIN_QUERIES-int(distinct_attempts))
    return max(0.,min(120.,float(remaining)/slots))

def prepare_visual_engines(visuals, item, plan):
    """Warm the same existing verifier engines on one real baseline frame.
    No candidate is approved by warmup. Keep CPU/model startup out of the
    per-query search clock; the normal gates still inspect every new clip.
    """
    from media_validation import SceneMatcher
    if not isinstance(visuals.matcher,SceneMatcher):
        return {}
    from opening_impact import _first_frames
    report={}
    started=time.monotonic()
    try:
        frames=_first_frames(item.path,focus=float(item.extra.get("match",{}).get("crop_focus_x",.5)),seconds=(.15,))
        if len(frames)!=1:
            raise RuntimeError("baseline sample unavailable")
    except (OSError,ValueError,TypeError,RuntimeError) as exc:
        return {"frame":{"state":"unavailable","error_type":type(exc).__name__}}
    subject=plan["object"]
    def run(name,call):
        start=time.monotonic()
        try:
            call()
            state={"state":"ready"}
        except Exception as exc:
            state={"state":"unavailable","error_type":type(exc).__name__}
        report[name]={**state,"wall_seconds":round(time.monotonic()-start,3)}
    run("clip",lambda:visuals.matcher._similarities(frames,[f"A real photo of {subject}."]))
    if os.getenv("PURFFLE_SIGLIP_REVIEW")=="1":
        from siglip_review import score
        run("siglip",lambda:score(frames,[f"A real photo of {subject}."]))
    from object_framing import detect,enabled
    if enabled():
        run("grounding_dino",lambda:detect(frames[0],subject))
    report["wall_seconds"]=round(time.monotonic()-started,3)
    print("[THEME VERIFIER WARMUP]",json.dumps(report),flush=True)
    return report

def theme_search_requests(candidates, need):
    """Offer each grounded thematic composition before retrying aliases."""
    rows=list(candidates)
    from v9_quality import retention_enabled
    for seconds in ((4.8,4.,3.5,5.5) if retention_enabled() else (min(6.5,max(4.5,float(need))),4.5,9.,3.5)):
        for row in rows:
            yield row,seconds

def choose_best_theme_indices(total, capacities, scores, queries, opening_indices):
    """Bounded best-of montage, with measured capacity and verified opening.
    The preferred cut length/count are soft pacing goals, not new rejection
    gates. Never manufacture seconds, repeat footage, or edit the narration.
    """
    from itertools import combinations
    n=len(capacities)
    if not 1<=n<=12 or len(scores)!=n or len(queries)!=n:
        raise ValueError("invalid bounded theme candidate pool")
    openings=set(opening_indices)
    if not openings or not openings<=set(range(n)):
        raise ValueError("theme montage requires a verified opening")
    from v9_quality import retention_enabled,SHORT_MAX_CUT,retention_min_shots
    retention=retention_enabled()
    total=float(total)
    preferred=preferred_theme_cuts(total)
    best=None
    for count in range(retention_min_shots() if retention else 1,n+1):
        for indices in combinations(range(n),count):
            if not openings.intersection(indices) or sum(capacities[i] for i in indices)+1e-6<total:
                continue
            try:
                durations=allocate_durations(total,[capacities[i] for i in indices])
            except (ValueError,RuntimeError):
                continue
            excess=max(0.,max(durations)-(SHORT_MAX_CUT if retention else THEME_PREFERRED_MAX_CUT))
            # Favor good pacing first; then the desired number of shots, then
            # actual-frame editorial merit and distinct grounded search angles.
            unique=len({str(queries[i]).casefold() for i in indices})
            average=sum(float(scores[i]) for i in indices)/count
            quality=average+8.*unique/count
            from theme_delivery import enabled as theme_delivery
            rank=(-round(excess,3),-abs(count-preferred),round(quality,4),
                  min(float(scores[i]) for i in indices),tuple(-i for i in indices)) if theme_delivery() else (
                  -round(excess,3),-abs(count-preferred),round(quality,4),
                  min(float(scores[i]) for i in indices),tuple(-i for i in indices))
            if retention and isinstance(opening_indices,dict):
                rank=(rank[0],rank[1],max(float(opening_indices[i].get("chosen_score",0)) for i in indices if i in openings),*rank[2:])
            if best is None or rank>best[0]:
                best=(rank,list(indices))
    if best is None:
        raise RuntimeError("theme_montage_insufficient_verified_seconds")
    return best[1]


def coverage_extension_budget(gap, resume_only=False):
    # Spend more time only while required coverage is missing. A small gap
    # still needs a genuine verified clip, not just another API response.
    if 0 < gap <= 1.5:
        return 90
    return 180 if resume_only else 210

_OPENING_FALLBACK = ContextVar("thematic_opening_fallback", default=False)

def opening_fallback():
    return _OPENING_FALLBACK.get()

@contextmanager
def allow_subject_opening(value):
    token = _OPENING_FALLBACK.set(bool(value))
    try:
        yield
    finally:
        _OPENING_FALLBACK.reset(token)

def total_target(script, language):
    count = len(re.findall(r"\b[\w'-]+\b", " ".join(str(s.narration) for s in getattr(script,"scenes",()))))
    return min(59.0, count / (2.0 if str(language).startswith("de") else 2.25) + 2.0)

def allocate_durations(total, capacities):
    """Balance cut lengths, redistribute time when one verified clip is short."""
    from v9_quality import retention_enabled,retention_spans
    if retention_enabled():
        spans=retention_spans(total,capacities)
        if spans is None:
            raise RuntimeError("v93_retention_pacing_insufficient")
        return spans
    total = float(total)
    limits = [float(x) for x in capacities]
    if not math.isfinite(total) or total <= 0 or not limits or any(
            not math.isfinite(c) or c <= 0 for c in limits):
        raise ValueError("theme_montage_invalid_duration")
    if sum(limits) + 1e-6 < total:
        raise RuntimeError("theme_montage_insufficient_verified_seconds: actual narration exceeds verified footage")
    durations = [0.0] * len(limits)
    remaining = total
    active = list(range(len(limits)))
    while active:
        share = remaining / len(active)
        short = [i for i in active if limits[i] < share]
        if not short:
            for i in active:
                durations[i] = share
            break
        for i in short:
            durations[i] = limits[i]
            remaining -= limits[i]
            active.remove(i)
    if min(durations) < 1.0:
        raise RuntimeError("theme_montage_shots_too_short_for_safe_cuts")
    return durations

@dataclass
class ThemePalette:
    topic: str
    plans: list
    items: list
    credits: set
    attempts: list
    capacities: list
    target_seconds: float
    planned_seconds: int | None = None
    independent_visual_timeline: bool = True
    extend: object = None
    finalize: object = None
    start: object = None
    replace_rejected: object = None

    @property
    def media_map(self):
        return {(i, 0): item for i, item in enumerate(self.items)}

def _write_plan(data):
    from batch import write_json
    write_json(Path(os.getenv("MEDIA_FIRST_REPORT", "media-first-plan.json")), data)

def interval_requests(candidates, normal_need):
    """Interleave short intervals early; never exhaust a whole long-only round."""
    candidates=list(candidates)
    for i,row in enumerate(candidates):
        yield row, normal_need if i==0 else min(7.,normal_need)
        yield row, 4.5
    for need in (9.,5.5,3.5):
        for i,row in enumerate(candidates):
            if need not in (normal_need if i==0 else min(7.,normal_need),4.5):
                yield row, need


def rotate_failed_query(requests, failed_query):
    """Try another grounded subject alias before repeating a failed one."""
    rows=list(requests)
    return iter([r for r in rows if r[0]["visual_search_query"]!=failed_query]+
                [r for r in rows if r[0]["visual_search_query"]==failed_query])


def usable_picture_pool(capacities, minimum=12.):
    """Actual verified seconds, not the number of cuts, determine coverage.

    The default 12s is a search target. When the measured, independently
    approved narration is known, the caller supplies its actual duration.
    """
    from v9_quality import retention_enabled,retention_pool_ready,retention_min_seconds
    if retention_enabled() and float(minimum)>=retention_min_seconds():
        return retention_pool_ready(capacities,minimum)
    return bool(capacities) and all(math.isfinite(c) and c>0 for c in capacities) and sum(capacities)+1e-6>=minimum


def verified_capacity(duration, interval, fps=None):
    """Actual screened interval minus two source/output frames of reserve."""
    try:
        rate=float(fps or 0)
    except (TypeError,ValueError):
        rate=0.
    reserve=max(.07,2./rate) if math.isfinite(rate) and rate>0 else .12
    return min(float(duration),float(interval))-reserve


def candidate_interval(requested, reported_duration):
    """Short known clips can compete immediately; the real probe still decides."""
    try:
        reported=float(reported_duration or 0)
    except (ValueError,TypeError):
        reported=0.
    # A long preferred first take must not exclude unknown-duration stock.
    # Known 3.25–3.75s clips can supply a real three-second cut with padding;
    # rejecting them as nine-second clips wastes valid short footage.
    if math.isfinite(reported) and reported>=3.25:
        return min(float(requested),reported-.25)
    return min(float(requested),9.)


def extend_verified_take(topic, visuals, item, row, requested):
    """Expand a real local take only after fresh checks of its added interval."""
    from copy import deepcopy
    from media_validation import SceneMatcher, SceneSpec
    from opening_impact import _first_frames, _semantic_subject_screen
    from crop_subject_policy import verify_crop_subject
    from visual_crop_integrity import assess_portrait_pillarbox
    from hybrid_subject_guard import profile_for, contrast_review
    from topic_footage import opening_subject_prompts
    from staged_visual_review import review_shortlisted
    if not isinstance(getattr(visuals,"matcher",None),SceneMatcher) or not getattr(item,"extra",{}).get("strict_validated"):
        return None
    prior=float(row["required_seconds"])
    requested=min(float(requested),float(item.duration)-.25)
    if requested-prior<.25:
        return None
    try:
        # Exact byte stream and existing crop, no download, speed change,
        # interpolation, repeated frames or synthetic extension.
        path=Path(item.path)
        quality=visuals.quality.validate(path,need=requested)
        spec=SceneSpec.from_dict(row["plan"])
        match=deepcopy(row["match"])
        measured=visuals.matcher.match(path,spec,metadata=row.get("metadata_text",""),duration=requested)
        for key in ("visual_score","object_score","visual_margin","sample_scores","matching_moments"):
            if key in measured:
                match[key]=measured[key]
        gap=requested-prior
        times=(.15,prior+gap*.25,prior+gap*.85)
        frames=_first_frames(path,focus=float(match.get("crop_focus_x",.5)),seconds=times)
        integrity=assess_portrait_pillarbox(frames) if len(frames)==3 else {}
        if not integrity.get("verified"):
            return None
        proof=verify_crop_subject(frames,spec,visuals.matcher)
        # Both new tail samples must contain the subject.
        if proof.get("matching_frames",0)!=3:
            return None
        sig=proof.get("siglip_shadow_review",{})
        from theme_delivery import enabled as theme_delivery
        if sig.get("state")!="observed" or sig.get("matching_frames",0)!=3:
            if not theme_delivery() or (sig.get("state")=="observed" and sig.get("matching_frames",0)==0):
                return None
        match["crop_subject_proof"]=proof
        match["portrait_integrity"]=integrity
        profile=profile_for(topic,theme_only=True)
        if profile:
            guard=contrast_review(profile,frames,visuals.matcher._similarities)
            if guard["state"]!="corroborated" or guard.get("contradicting_frames",0):
                return None
            match["hybrid_subject_guard"]=guard
        subject=opening_subject_prompts(topic,theme_only=True)
        if subject:
            result=_semantic_subject_screen(frames,subject,scorer=visuals.matcher._similarities,
                                            require_all_frames=True,minimum_margin=.012)
            if not result["verified"]:
                return None
            match["subject_screen"]=result
        verdict=review_shortlisted(topic,spec,path,requested,match,opening=False,frames=frames,matcher=visuals.matcher)
        if verdict.get("state")!="reviewed" or match.get("stable_visual_evidence",{}).get("state")!="passed":
            return None
        verdict["sample_times"]=list(times)
        match["shortlist_review"]=verdict
        match["verified_interval_seconds"]=requested
        match["coverage_extension"]={"prior_seconds":prior,"new_seconds":requested,"sample_times":list(times)}
        cap=verified_capacity(quality["duration"],requested,quality.get("fps"))
        if cap<=float(row.get("verified_seconds",prior-.12)):
            return None
        # Screen the entire expanded crop, not just its three sample frames.
        from output_qa import validate_source_black_interval
        match["source_interval_qa"]=validate_source_black_interval(path,requested,float(match.get("crop_focus_x",.5)))
        # Commit only after every new proof passed.
        row.update(required_seconds=requested,verified_seconds=round(cap,3),
                   quality={**row["quality"],**quality},match=match)
        item.extra["match"]=match
        item.extra["quality"]=row["quality"]
        return cap
    except (RuntimeError,ValueError,TypeError,KeyError,OSError,AttributeError):
        return None


def prepare_theme_pool(topic, settings, llm, script, *, visuals=None, budget_seconds=520, defer_until_voice=False, coverage_first=False, candidate_plans=(), stop=lambda:False, allow_incomplete=False, stage_cache=None, resume_total=None, measured_target=lambda:None):
    from media_first import _grounded_candidates
    from topic_footage import deterministic_stock_shots, related_to_topic, fallback_subject_plans,soccer_curve_topic,human_running_topic,camera_only_subject
    from studio_runtime import StrictVisuals, _scene_data
    from hybrid_visual import synthetic_metadata
    from question_grounding import research_family, animal_subjects
    from opening_impact import prioritize_opening
    visuals = visuals if visuals is not None else StrictVisuals(settings)
    if (defer_until_voice or coverage_first) and isinstance(visuals,StrictVisuals):
        from footage_search import TopicCandidateCatalog
        visuals._topic_catalog=TopicCandidateCatalog(visuals.registry,topic)
    from shorts_source_preview import visual_retry,visual_plans
    retry=coverage_first and visual_retry(topic)
    from theme_delivery import enabled as theme_delivery
    delivery=coverage_first and theme_delivery()
    family = research_family(topic)
    seeds = deterministic_stock_shots(topic)
    animals = animal_subjects(topic)
    from geography_policy import primary_region
    region=primary_region(topic)
    if soccer_curve_topic(topic) or human_running_topic(topic):
        common=list(seeds)
    elif region and not animals:
        # The named place itself is the observable subject. A climate label
        # (desert etc.) must not replace it with an unrelated landform.
        common=[dict(object=region,visual_search_query=q,action="ambient")
                for q in (region,region+" landscape",region+" aerial footage",region+" nature")]
        seeds=[]
    elif family=="elephant_bees":
        common=[dict(object=obj,visual_search_query=q,action="ambient") for obj,q in (
            ("elephant","elephant herd"),("elephant","elephant close up"),("elephant","african elephant walking"),("bee","honey bee swarm"),("bee","honeybee close up"))]
    elif len(animals) == 1 and family not in {"mantis_light"}:
        # One named animal is the whole visual theme. Search it directly;
        # don't spend provider quota on anatomy, invisible processes, or
        # scenery merely mentioned in the spoken explanation.
        animal = next(iter(animals))
        common = [dict(object=animal, visual_search_query=q, action="ambient")
                  for q in (animal, animal+" close up", animal+" wildlife", animal+" moving")]
        seeds = [row for row in seeds if row.get("object") == animal]
        if animal=="lion" and re.search(r"roar|brüll",topic,re.I):
            common=[dict(object=animal,visual_search_query=q,action="ambient") for q in (
                "male lion roaring","lion face close up","lion pride walking",
                "lion male mane close up","lion walking","lion yawning","lion family")]+common
        if animal=="peacock" and re.search(r"feather|shimmer|colou?r|feder|farbe",topic,re.I):
            common=[dict(object=animal,visual_search_query=q,action="ambient") for q in (
                "peacock displaying feathers","peacock feathers close up","peacock spreading tail",
                "peacock iridescent plumage","peacock walking")]+common
        if animal=="firefly":
            common=[dict(object=animal,visual_search_query=q,action="ambient") for q in (
                "firefly","firefly at night","lightning bug","lampyridae","firefly macro","fireflies glowing","glowworm")]+common[1:]
        if animal=="seal":
            # Species-specific aliases are search hints, not visual proof.
            # Do not broaden true seals to sea lions or other pinnipeds.
            common=[dict(object=animal,visual_search_query=q,action="ambient") for q in (
                "seal","harbor seal","grey seal","true seal swimming","harbour seal underwater","seal close up")]+common[1:]
        if animal=="dolphin":
            # Specific real footage search terms before generic wildlife aliases.
            common=[dict(object=animal,visual_search_query=q,action="ambient") for q in
                    ("dolphin","dolphins swimming underwater","dolphin jumping","bottlenose dolphin","dolphin swimming","dolphins ocean")]+common[1:]
    else:
        common = list(candidate_plans) or _grounded_candidates(topic)
        if not common and not seeds and llm is not None:
            common = _grounded_candidates(topic, llm)
    # A special posture or behaviour is desirable, not a prerequisite for
    # an opening. The real, recognizable main subject is sufficient.
    seen = set()
    candidates = []
    # Try simple main-subject searches before specialized behaviours.
    # Approved script hints are useful for previously unseen topics, but must
    # pass the same grounding and real-frame validation as every other query.
    hints = [] if len(animals) == 1 else [
        {"object": getattr(scene, "object", ""),
         "visual_search_query": getattr(scene, "visual_search_query", "")}
        for scene in getattr(script,"scenes",())]
    # Prefer directly filmable qualifier-specific seeds when the topic has one.
    ordered = visual_plans(topic) if retry else list(seeds)+list(common)+hints if family=="autumn_leaf_color" else list(common)+list(seeds)+hints
    from autonomous_shorts import enabled as autonomous_enabled
    if autonomous_enabled() and not animals and not region:
        from topic_footage import physical_component_plans
        # Put precise physical objects and spelling aliases before generic
        # technician/scene suggestions. Search is not approval.
        ordered=physical_component_plans(topic)+list(ordered)
    from autonomous_visual_focus import family as focus_family,plans as focus_plans,allowed_plan
    focused=autonomous_enabled() and bool(focus_family(topic))
    if focused:
        ordered=focus_plans(topic)+list(ordered)
    if os.getenv("PURFFLE_V9_PILOT")=="1":
        from v9_quality import retry_short_plans
        ordered=retry_short_plans(topic)+list(ordered)
    for row in ordered:
        obj, query = str(row.get("object", "")), str(row.get("visual_search_query", ""))
        from geography_policy import named_regions
        place_match=bool(region and not animals and region in named_regions(obj) and region in named_regions(query))
        if (not obj.strip() or camera_only_subject(obj) or not query.strip() or query.casefold() in seen or
                not (place_match or related_to_topic(topic, obj, query)) or synthetic_metadata(obj + " " + query)):
            continue
        seen.add(query.casefold())
        # Only the visible subject and simple query are required. Never let a
        # partial provider/legacy plan overwrite the optional blank fields.
        candidates.append(_scene_data(dict(main_character="", location="", time="",
                                           object=obj.strip(), visual_search_query=query.strip(),
                                           action="ambient")))
    if not candidates:
        for row in fallback_subject_plans(topic):
            obj,query=row["object"],row["visual_search_query"]
            if (query.casefold() not in seen and related_to_topic(topic,obj,query)
                    and not synthetic_metadata(obj+" "+query)):
                seen.add(query.casefold())
                candidates.append(_scene_data(row))
    # Search literal topic phrases even when the static stock vocabulary has
    # never seen the subject. They remain unverified search candidates.
    from autonomous_shorts import enabled as autonomous_enabled
    if autonomous_enabled() and not animals and not region:
        from topic_footage import literal_topic_plans
        for row in literal_topic_plans(topic):
            obj,query=row["object"],row["visual_search_query"]
            if query.casefold() not in seen and not synthetic_metadata(obj+" "+query):
                seen.add(query.casefold())
                candidates.append(_scene_data(row))
    if not candidates:
        raise RuntimeError("theme_montage_no_grounded_queries: no safe visible subject survived deterministic and planned search")
    desired = float(resume_total) if resume_total is not None else 30.0 if coverage_first else total_target(script, settings.language)
    # Three to five shots preferred; more short real shots are allowed if
    # necessary. This target is based on total speech, never scene count.
    best_of=coverage_first and os.getenv("PURFFLE_THEME_BEST_OF")=="1"
    preferred = preferred_theme_cuts(desired) if best_of else max(3, min(5, math.ceil(desired / 8)))
    # Longer screened intervals give the montage usable flexibility without
    # requiring every clip to match a spoken block.
    normal_need = min(9.0, max(6.0, desired / preferred + 1.0))
    dest = Path(os.getenv("MEDIA_FIRST_WORK_DIR", "media_cache/v3_preflight"))
    dest.mkdir(parents=True, exist_ok=True)
    items, plans, capacities, rows, attempts = [], [], [], [], []
    deadline = time.monotonic() + max(30, min(1200 if autonomous_enabled() else 900 if retry or delivery else 600, float(budget_seconds)))
    # The opening must not spend its whole budget proving a 20s take.
    # Normal cuts first; a long distinct source remains a coverage fallback.
    if best_of:
        # Broad subject vocabulary first, then varied compositions. A query
        # label is not a requirement to prove the exact narrated action.
        if not focused:
            candidates.sort(key=lambda p: p["visual_search_query"].casefold()!=p["object"].casefold())
    pending = iter(theme_search_requests(candidates,normal_need) if best_of else interval_requests(candidates, normal_need))
    palette = ThemePalette(str(topic), plans, items, set(), attempts, capacities, desired)
    initial_recovery_attempted=False
    repairing=False
    spare_pool=[]
    if coverage_first and stage_cache is not None:
        from production_checkpoint import restored_clips,restore_visual_rejections
        restore_visual_rejections(stage_cache,topic,visuals)
        baseline=compatible_baseline_store(stage_cache,os.getenv("PURFFLE_THEME_BASELINE_CLIPS")) if best_of else None
        def verified_sources():
            yield from ((item,plan,row,cap,opening,False)
                        for item,plan,row,cap,opening in restored_clips(stage_cache,topic,visuals))
            if baseline is not None:
                yield from ((item,plan,row,cap,opening,True)
                            for item,plan,row,cap,opening in restored_clips(baseline,topic,visuals))
        for item,plan,row,cap,opening,from_baseline in verified_sources():
            if len(items)>=12:
                break
            if not items and opening.get("state")!="selected":
                # Only a previously verified first shot may resume as opening.
                try:
                    opening=prioritize_opening(topic,[item],[plan],[row],theme_only=True)
                except RuntimeError:
                    continue
                if opening.get("state")!="selected":
                    continue
            row["index"]=len(items)+1
            if not items:
                visuals.report["opening_review"]=opening
            visuals.used.add(item.key)
            visuals.used_hashes.update((row["sha256"],row["original_sha256"]))
            visuals.credits.add(row["license"].get("attribution") or item.credit)
            visuals.report["scenes"].append(row)
            items.append(item)
            plans.append(plan)
            rows.append(row)
            capacities.append(cap)
            attempts.append({"query":plan["visual_search_query"],"status":"baseline_checkpoint_reused" if from_baseline else "checkpoint_reused",
                             "requested_seconds":float(row["required_seconds"]),
                             "verified_seconds":cap,"source":item.source,"id":item.id})
            if from_baseline:
                from production_checkpoint import save_clip
                # Preserve the exact bytes/provenance inside the current
                # visual checkpoint for a failed render or subsequent retry.
                save_clip(stage_cache,topic,item,plan,row,cap,visuals.report.get("opening_review",{}))
        if items:
            print("[CHECKPOINT RESUMED]",len(items),"verified clips",round(sum(capacities),2),"seconds",flush=True)
            visuals._save()

    if best_of and items and not stop():
        # Warmup is outside the search allocation but inside the existing
        # enclosing render job timeout. Do not increase the candidate budget.
        visuals.report["verifier_warmup"]=prepare_visual_engines(visuals,items[0],plans[0])
        deadline=time.monotonic()+max(30,min(900 if retry or delivery else 600,float(budget_seconds)))
        visuals._save()

    def collect(target, *, final=False, allow_partial=False, measured=False):
        nonlocal pending
        # A long candidate search must not consume the entire budget while
        # other grounded queries remain untried. No validated clip is lost.
        # Track the current worker's strategy decisions in the actual report.
        strategy=visuals.report.setdefault("search_strategy",[])
        attempted_here=set()
        stagnant_turns=0
        # Keep existing verified clips and speech. At the actual TTS boundary,
        # only extend the picture pool if the measured duration needs it.
        coverage_at=None
        variety_until=None
        while time.monotonic() < deadline and (repairing or not stop()):
            actual=measured_target() if coverage_first and not measured else None
            known_target=measured or (actual is not None and 0<actual<60)
            # Five is a variety preference, not a coverage ceiling when
            # actual speech requires more short genuine clips.
            if len(items)>=(12 if known_target or not coverage_first else 5):
                break
            if best_of and known_target:
                if not measured:
                    target=float(actual)
                preferred_count=preferred_theme_cuts(target)
                if usable_picture_pool(capacities,target):
                    # Compare surplus distinct, verified clips after coverage
                    # has been reached. Bounded extra work; a valid first pool
                    # remains intact if alternatives are unavailable.
                    balanced=balanced_picture_pool(capacities,target)
                    from v9_quality import retention_enabled,reserve_picture_ready
                    if retention_enabled() and not repairing:
                        if reserve_picture_ready(capacities,target):
                            break
                        # Keep a bounded extra search window for already verified
                        # replacement candidates, not a weaker acceptance gate.
                        variety_until=variety_until or min(deadline,time.monotonic()+180.)
                    else:
                        if delivery and (os.getenv("PURFFLE_NO_FOOTAGE_REUSE")!="1" or balanced):
                            break
                        if balanced and len(items)>=min(12,preferred_count+1):
                            break
                        variety_until=variety_until or min(deadline,time.monotonic()+ (120. if delivery else THEME_COMPARE_SECONDS))
                    if time.monotonic()>=variety_until:
                        break
            if coverage_first and not measured and not (best_of and known_target):
                if actual is not None and 0<actual<60:
                    target=float(actual)
                    available=sum(capacities)
                    if usable_picture_pool(capacities,target):
                        # Prefer a third distinct take, but spend at most a
                        # short remaining window on variety, not another full search.
                        if len(items)>=min(3,preferred) or target<12.:
                            break
                        variety_until=variety_until or min(deadline,time.monotonic()+25)
                        if time.monotonic()>=variety_until:
                            break
                    elif available>=12. and 0<target-available<=1.5:
                        break
            if measured and not best_of and usable_picture_pool(capacities,target):
                if not coverage_first or len(items)>=4 or max(allocate_durations(target,capacities))<=max(12.,target/2):
                    break
                variety_until=variety_until or min(deadline,time.monotonic()+25)
                if time.monotonic()>=variety_until:
                    break
            if coverage_first and not known_target and variety_until is None and len(items)>=2 and sum(capacities)>=14.0:
                coverage_at=coverage_at or time.monotonic()
                if sum(capacities)>=target or time.monotonic()-coverage_at>=90:
                    break
            if not known_target and variety_until is None and sum(capacities) >= target and len(items)>=2:
                if len(items) >= (preferred if defer_until_voice else 2 if final else preferred):
                    break
                if defer_until_voice:
                    coverage_at=coverage_at or time.monotonic()
                    if time.monotonic()-coverage_at>=45:
                        break
            if known_target:
                coverage_at=None
            try:
                plan, need = next(pending)
            except StopIteration:
                break
            query = plan["visual_search_query"]
            if best_of and known_target and variety_until is None:
                # The actual voice duration determines pacing, not the
                # number or semantics of spoken sentences.
                from v9_quality import retention_enabled
                need=(min(need,4.8) if retention_enabled() else min(need,max(3.5 if autonomous_enabled() else 4.5,min(6.5,target/preferred_theme_cuts(target)+.5))))
            if coverage_first and not best_of and not measured and variety_until is None and need>4.5:
                actual=measured_target()
                if actual is not None and 0<actual<60 and sum(capacities)<actual:
                    # Divide the measured gap among the remaining preferred
                    # shots rather than demanding the entire missing duration.
                    slots=max(1,preferred-len(items))
                    need=max(need,min(12.,(actual-sum(capacities))/slots+.25))
            if variety_until is not None:
                if not best_of and query in {p["visual_search_query"] for p in plans}:
                    continue
                if best_of and query in attempted_here:
                    continue
                # A different verified source can come from the same
                # thematic query. Prefer short footage for diverse edits.
                need=min(need,5.5)
            if (not best_of and variety_until is None and coverage_first and need == 4.5 and attempts and attempts[-1]["query"] == query
                    and attempts[-1]["status"] == "selected"):
                # After the first successful take, prefer ordinary cuts.
                # A 20-second remaining gap is not a requirement for each
                # subsequent asset. Short real footage adds useful coverage.
                need = min(7.,max(need,target-sum(capacities)+.25))
            idx = len(items)
            # First give different compositions a fair chance; when even
            # verified duration is missing, permit similar genuine shots as
            # an explicitly recorded quality shortfall, never false variety.
            visuals._prefer_visual_diversity=bool(coverage_first and idx>0 and
                (not measured or usable_picture_pool(capacities,target)))
            fresh_queries={p["visual_search_query"] for p in candidates}-attempted_here
            # Give initial alternative searches a real opportunity before
            # revisiting a failed alias. Retain the full budget if footage is
            # already available or there is no remaining distinct strategy.
            shot_budget=(COVERAGE_SHOT_BUDGET if coverage_first else 75 if defer_until_voice else 45)
            if coverage_first and not items and len(fresh_queries-{query})>=2 and not getattr(visuals,"_finish_candidate_budget",False):
                # 95 seconds repeatedly expired during actual CPU review.
                # Preserve the enclosing pool deadline while allowing a full
                # candidate verification plus source/interval QA.
                shot_budget=min(shot_budget,150)
            if best_of and variety_until is not None:
                shot_budget=min(shot_budget,comparison_slice(min(deadline,variety_until)-time.monotonic(),len(attempted_here)))
                if shot_budget<12.:
                    break
            attempted_here.add(query)
            search_started=time.monotonic()
            visuals._shot_deadline = min(deadline, search_started + shot_budget,
                                         coverage_at+(90 if coverage_first else 45) if coverage_at is not None else float("inf"),
                                         variety_until if variety_until is not None else float("inf"))
            start = len(visuals.report["scenes"])
            catalog=getattr(visuals,"_topic_catalog",None)
            before=(catalog.searches,len(catalog.attempted_scopes)) if catalog is not None else None
            try:
                from media_validation import use_media_deadline
                # All child decoders, transfers and generative visual checks
                # share the enclosing preflight/extension deadline.
                with allow_subject_opening(idx == 0), use_media_deadline(visuals._shot_deadline):
                    item = visuals.for_scene(idx, query, json.dumps(plan), topic, need, dest)
            except RuntimeError as exc:
                if "No suitable verified REAL VIDEO" not in str(exc):
                    raise
                attempts.append({"query":query,"status":"rejected","requested_seconds":need,
                                 "opening":idx==0,"reason":str(exc)[:220],
                                 "search_seconds":round(time.monotonic()-search_started,3),
                                 "search_budget_seconds":round(shot_budget,3)})
                if coverage_first:
                    pending=rotate_failed_query(pending,query)
                    strategy.append({"action":"rotate_grounded_search","failed_query":query,
                                     "visible_subject":plan["object"],"verified_seconds":round(sum(capacities),3)})
                if before is not None:
                    after=(catalog.searches,len(catalog.attempted_scopes))
                    stagnant_turns=stagnant_turns+1 if after==before else 0
                    # Only stop after all grounded queries had a chance in
                    # this window; fresh provider searches or actual new
                    # validation scopes reset the no-progress counter.
                    if stagnant_turns>=2 and not ({p["visual_search_query"] for p in candidates}-attempted_here):
                        strategy.append({"action":"stop_no_new_candidates","verified_seconds":round(sum(capacities),3)})
                        break
                continue
            selected = [r for r in visuals.report["scenes"][start:] if r.get("status") == "selected"]
            if len(selected) != 1:
                raise RuntimeError("theme_montage_inconsistent_selection")
            stagnant_turns=0
            row = selected[0]
            cap = verified_capacity(item.duration,row.get("required_seconds",need),
                                    row.get("quality",{}).get("fps"))
            if not math.isfinite(cap) or cap <= 0:
                raise RuntimeError("theme_montage_invalid_verified_interval")
            from v9_quality import retention_enabled
            if retention_enabled() and cap<1.5:
                attempts.append({"query":query,"status":"rejected","requested_seconds":need,"reason":"v93_shot_too_short"})
                continue
            if idx == 0:
                row["opening_policy"] = "recognizable_theme_subject"
            row.update(verified_seconds=round(cap,3), visual_mode="theme_montage",
                       illustrative_not_exact_event=True,visual_policy="theme_subject_not_narration_action")
            raw = row.get("plan") or {}
            plans.append(_scene_data({**plan, **{k:v for k,v in raw.items()
                                                 if isinstance(v,str)}}))
            items.append(item)
            capacities.append(cap)
            rows.append(row)
            attempts.append({"query":query,"status":"selected","requested_seconds":need,
                             "verified_seconds":round(cap,3),"source":item.source,"id":item.id,
                             "search_seconds":round(time.monotonic()-search_started,3),
                             "search_budget_seconds":round(shot_budget,3)})
            if coverage_first:
                pending=rotate_failed_query(pending,query)
            if stage_cache is not None:
                from production_checkpoint import save_clip
                save_clip(stage_cache,topic,item,plans[-1],row,cap,visuals.report.get("opening_review",{}))
        palette.credits.update(visuals.credits)
        if stage_cache is not None:
            from production_checkpoint import save_visual_rejections
            save_visual_rejections(stage_cache,topic,visuals)
        word_count = len(re.findall(r"\b[\w'-]+\b", " ".join(str(s.narration) for s in getattr(script,"scenes",()))))
        minimum = target if measured else 12.0 if coverage_first else target if final else word_count / 3.0 + .6
        # Initial coverage is provisional: actual speech may be substantially
        # shorter than the conservative word estimate. The exact TTS boundary
        # must still extend or fail closed before any MP4 is rendered.
        ready = (usable_picture_pool(capacities,minimum) if coverage_first else
                 len(items)>=2 and (sum(capacities)+1e-6>=minimum or not final))
        opening = (visuals.report.get("opening_review") or
                   prioritize_opening(topic,items[:1],plans[:1],rows[:1],theme_only=True)) if ready else {
            "state":"not_selected_incomplete_pool"}
        if ready and opening.get("state") != "selected":
            opening = prioritize_opening(topic,items[:1],plans[:1],rows[:1],theme_only=True)
        visuals.report.update(strategy="theme_montage",visual_topic=topic,state="footage_ready" if ready else "failed",
                              preflight_attempts=attempts,opening_review=opening,
                              independent_visual_timeline=True,estimated_narration_seconds=round(desired,3),
                              verified_total_seconds=round(sum(capacities),3),narration_blocks=len(getattr(script,"scenes",())),
                              provisional_picture_coverage=not final and sum(capacities)<minimum,
                              initial_coverage_recovery=initial_recovery_attempted)
        if ready:
            visuals.report["scenes"] = list(rows)
            visuals.report.pop("error", None)
        else:
            visuals.report["error"] = "theme_montage_insufficient_verified_seconds: not enough genuine topic footage"
        catalog=getattr(visuals,"_topic_catalog",None)
        if catalog is not None:
            visuals.report["topic_catalog"]=catalog.stats()
        visuals._save()
        _write_plan({"strategy":"theme_montage","topic":topic,"state":visuals.report["state"],
                     "narration_blocks":len(getattr(script,"scenes",())),"verified_clips":len(items),
                     "estimated_narration_seconds":round(desired,3),
                     "verified_total_seconds":round(sum(capacities),3),
                     "opening_review":opening,"attempts":attempts,
                     "initial_coverage_recovery":initial_recovery_attempted})
        if not ready and not allow_partial:
            raise RuntimeError(visuals.report["error"])
        print(f"[THEME MONTAGE] {len(items)} verified clips, {sum(capacities):.1f}s of independent picture coverage",flush=True)

    def extend(total):
        # TTS runs after the initial context has exited. Re-enter exactly the
        # same theme-only picture policy, never the legacy sentence director.
        nonlocal deadline, pending
        from itertools import chain
        from theme_story import use_theme
        from hybrid_visual import use_hybrid
        now = time.monotonic()
        # Recovery must try new subject searches, not spend the extra time
        # replaying the long initial queue. No eligibility rule is weakened.
        if coverage_first:
            # One bounded extension of the same pool, using the remaining
            # interval queue and cached candidates, never a new search pipeline.
            # A tiny gap still needs a fully screened real clip. Earlier
            # 25/60/90-second limits interrupted actual verification.
            from v9_quality import retention_enabled,retry_extension_seconds
            extension=retry_extension_seconds(retention_enabled(),repairing,delivery,retry)
            deadline = now + (extension if extension is not None else coverage_extension_budget(
                total-sum(capacities),os.getenv("PURFFLE_CHECKPOINT_ONLY_RETRY")=="1"))
            # Before another provider search, use verified long source files
            # already available locally. Raw source duration is not proof.
            from media_validation import use_media_deadline
            def extend_existing():
                with use_theme(),use_hybrid():
                    extend_long_takes()
            def extend_long_takes():
                for i in sorted(range(len(items)),key=lambda i:float(items[i].duration)-capacities[i],reverse=True):
                    missing=total-sum(capacities)
                    if missing<=1e-6 or time.monotonic()>=deadline:
                        break
                    if not getattr(items[i],"extra",{}).get("strict_validated"):
                        continue
                    available=float(items[i].duration)-float(rows[i]["required_seconds"])-.25
                    if available<.3:
                        continue
                    old=float(rows[i]["required_seconds"])
                    gain=min(available,missing+.15)
                    for add in dict.fromkeys((gain,min(gain,4.0))):
                        if add<.25 or time.monotonic()>=deadline:
                            break
                        with use_media_deadline(min(deadline,time.monotonic()+65)):
                            cap=extend_verified_take(topic,visuals,items[i],rows[i],old+add)
                        if cap is not None:
                            capacities[i]=cap
                            print("[VERIFIED TAKE EXTENDED]",items[i].id,round(cap,3),flush=True)
                            if stage_cache is not None:
                                from production_checkpoint import save_clip
                                save_clip(stage_cache,topic,items[i],plans[i],rows[i],cap,visuals.report.get("opening_review",{}))
                            break
                visuals._save()
            if not best_of or ((retry or delivery) and os.getenv("PURFFLE_NO_FOOTAGE_REUSE")!="1"):
                extend_existing()
            catalog=getattr(visuals,"_topic_catalog",None)
            retry_transient=catalog.begin_recovery() if catalog is not None else 0
            attempted={(a["query"],round(float(a["requested_seconds"]),3)) for a in attempts
                       if a["status"]!="rejected" or not retry_transient}
            # Transient candidate retries do not make an already tried
            # query fresh. Keep distinct alias history even after a timeout.
            used_queries={a["query"] for a in attempts}
            fresh=[row for row in candidates if row["visual_search_query"] not in used_queries]
            # Ask for the missing measured interval before spending a search
            # window on another short cut. Each source is still probed and
            # screened for exactly the interval it can actually supply.
            from v9_quality import retention_enabled,SHORT_MAX_CUT
            retention=retention_enabled()
            usable_seconds=sum(min(c,SHORT_MAX_CUT) for c in capacities) if retention else sum(capacities)
            gap = max(3.5, total - usable_seconds + .25)
            used = [row for row in candidates if row["visual_search_query"] in used_queries]
            # Do not let a 27-second gap turn every candidate into a
            # 27-second validation request. Try ordinary cuts first, then
            # retain the long-source fallback when variety is unavailable.
            ordered=(*fresh,*used)
            regular=min(4.8 if retention else 6.5 if best_of else 12.,gap)
            remaining=((row,regular) for row in ordered)
            short_fallback=((row,min(5.5,regular)) for row in ordered)
            long_fallback=((row,gap) for row in ordered if gap>regular and not retention)
            # Never spend this bounded recovery on the exact same query and
            # requested interval. The catalog also retains candidate failures.
            def untried(requests):
                seen=set(attempted)
                for row,need in requests:
                    key=(row["visual_search_query"],round(float(need),3))
                    if key not in seen:
                        seen.add(key)
                        yield row,need
            # First establish a usable subject clip across distinct aliases.
            # A 26-second missing pool must not demand a 26-second first clip.
            # Long verified takes are still a fallback after ordinary cuts.
            pending=untried(chain(remaining,short_fallback,pending,
                long_fallback,interval_requests(candidates,normal_need)))
            if best_of:
                # Reserve a portion of the existing bounded extension for
                # a safe long-take fallback, rather than stretching shot 1
                # before searching for a fresh thematic composition.
                full_deadline=deadline
                deadline=max(time.monotonic(),full_deadline-60.)
                with use_theme(),use_hybrid():
                    collect(total,final=True,allow_partial=True,measured=True)
                deadline=full_deadline
                if not usable_picture_pool(capacities,total):
                    if not retention:
                        extend_existing()
                    with use_theme(),use_hybrid():
                        collect(total,final=True,allow_partial=True,measured=True)
            else:
                with use_theme(), use_hybrid():
                    collect(total, final=True, allow_partial=True, measured=True)
            return
        deadline = now + 300
        attempted={a["query"] for a in attempts}
        fresh=[row for row in candidates if row["visual_search_query"] not in attempted]
        old=[row for row in candidates if row["visual_search_query"] in attempted]
        pending = chain(((row,need) for row in fresh for need in (6.5,3.5)),
                        ((row,need) for row in old for need in (3.5,6.5)),pending)
        with use_theme(), use_hybrid():
            collect(total, final=True)

    def finalize(total):
        # The estimate is not the final cut. Discard low-ranked surplus shots
        # only when the exact measured voice still has enough verified seconds.
        from autonomous_visual_focus import behavior_bonus
        scores = [float(row.get("match",{}).get("editorial_rank",{}).get("score",0))
                  + behavior_bonus(topic,row.get("match",{}))
                  - (25 if row.get("match",{}).get("visual_diversity",{}).get("state")=="similar" else 0)
                  for row in rows]
        if best_of:
            # Independently inspect the actual first seconds of every
            # verified candidate; no query label is proof of an action.
            openings={}
            for i,(item,plan,row) in enumerate(zip(items,plans,rows)):
                try:
                    proof=prioritize_opening(topic,[item],[plan],[row],theme_only=True)
                    if proof.get("state")=="selected":
                        openings[i]=proof
                except RuntimeError:
                    pass
            if not openings:
                raise RuntimeError("opening_quality_unverified: no verified theme candidate can open")
            queries=[p["visual_search_query"] for p in plans]
            keep=choose_best_theme_indices(total,capacities,scores,queries,openings)
            first=max((i for i in keep if i in openings),
                      key=lambda i:(behavior_bonus(topic,rows[i].get("match",{})),openings[i]["chosen_score"],scores[i],-i))
            # Order the remaining real clips by actual editorial merit,
            # preferring a different grounded query to the preceding shot.
            order=[first]
            pending_indices=set(keep)-{first}
            while pending_indices:
                i=max(pending_indices,key=lambda i:(queries[i]!=queries[order[-1]],scores[i],-i))
                order.append(i)
                pending_indices.remove(i)
            durations=allocate_durations(total,[capacities[i] for i in order])
            from v9_quality import retention_enabled,SHORT_MAX_CUT
            cut_limit=SHORT_MAX_CUT if retention_enabled() else THEME_PREFERRED_MAX_CUT
            comparison={"policy":"bounded_verified_theme_combination",
                "candidate_count":len(items),"preferred_shots":preferred_theme_cuts(total),
                "preferred_max_cut_seconds":cut_limit,
                "selected_count":len(order),"longest_cut_seconds":round(max(durations),3),
                "pacing_fallback":max(durations)>cut_limit+1e-6 or len(order)<preferred_theme_cuts(total),
                "selection_scope":"verified candidates actually found within bounded search, not entire footage catalog",
                "candidates":[{"source":item.source,"id":item.id,"query":queries[i],
                    "rank":scores[i],"verified_seconds":round(capacities[i],3),
                    "opening_score":openings[i]["chosen_score"] if i in openings else None,
                    "selected":i in order} for i,item in enumerate(items)],
                "selected_ids":[items[i].id for i in order]}
            if retention_enabled():
                spare_pool.extend((items[i],plans[i],capacities[i],rows[i]) for i in range(len(items)) if i not in order)
                comparison["verified_spare_count"]=len(spare_pool)
                print("[V98 VERIFIED SPARES]",len(spare_pool),flush=True)
            for group in (items,plans,capacities,rows):
                group[:]=[group[i] for i in order]
            opening=openings[first]
            for i,row in enumerate(rows,1):
                row["index"]=i
            visuals.report.update(scenes=list(rows),opening_review=opening,state="footage_ready",
                                  verified_total_seconds=round(sum(capacities),3),
                                  montage_comparison=comparison)
            visuals.report.pop("error",None)
            visuals._save()
            _write_plan({"strategy":"theme_montage","topic":topic,"state":"footage_ready",
                         "verified_clips":len(items),"verified_total_seconds":round(sum(capacities),3),
                         "opening_review":opening,"attempts":attempts,
                         "actual_narration_seconds":round(total,3),"montage_comparison":comparison})
            return
        keep = choose_montage_indices(total, capacities, scores)
        for group in (items,plans,capacities,rows):
            group[:] = [group[i] for i in keep]
        # Prefer the highest-ranked verified shot as the opening, but only
        # if the existing opening proof also passes for that exact shot.
        challenger = max(range(len(rows)), key=lambda i: float(
            rows[i].get("match",{}).get("editorial_rank",{}).get("score",0)))
        opening = visuals.report.get("opening_review",{})
        if opening.get("state")!="selected":
            opening=prioritize_opening(topic,items[:1],plans[:1],rows[:1],theme_only=True)
        if challenger:
            try:
                better = prioritize_opening(topic,[items[challenger]],[plans[challenger]],[rows[challenger]],theme_only=True)
                if better.get("state") == "selected":
                    for group in (items,plans,capacities,rows):
                        group.insert(0,group.pop(challenger))
                    opening = better
            except RuntimeError:
                pass  # The previously verified opening remains valid.
        # If the original opening was removed, establish proof for the new
        # first clip instead of carrying stale proof from the discarded shot.
        if keep[0] != 0 and not challenger:
            opening = prioritize_opening(topic,items[:1],plans[:1],rows[:1],theme_only=True)
        for i,row in enumerate(rows,1):
            row["index"] = i
        visuals.report.update(scenes=list(rows),opening_review=opening,state="footage_ready",
                              verified_total_seconds=round(sum(capacities),3))
        visuals.report.pop("error",None)
        visuals._save()
        _write_plan({"strategy":"theme_montage","topic":topic,"state":"footage_ready",
                     "narration_blocks":len(getattr(script,"scenes",())),"verified_clips":len(items),
                     "estimated_narration_seconds":round(desired,3),
                     "verified_total_seconds":round(sum(capacities),3),
                     "opening_review":opening,"attempts":attempts,
                     "actual_narration_seconds":round(total,3)})

    def start(total):
        # Called at the pinned renderer's post-TTS/pre-media boundary, once.
        # All visual work uses the measured audio duration, not a word guess.
        nonlocal deadline, pending, desired, preferred
        from theme_story import use_theme
        from hybrid_visual import use_hybrid
        if items:
            raise RuntimeError("theme_montage_started_twice")
        desired=float(total)
        palette.target_seconds=desired
        preferred=max(3,min(5,math.ceil(desired/7)))
        normal=min(10.,max(4.5,desired/preferred+1.))
        pending=iter(interval_requests(candidates,normal))
        deadline=time.monotonic()+max(30,min(780,float(budget_seconds)+120))
        with use_theme(),use_hybrid():
            collect(desired,final=True,allow_partial=True)

    def replace_rejected(indices,total):
        # The completed preflight's stop event is set. Only this bounded
        # render repair may resume its existing catalog and valid clips.
        nonlocal repairing
        from v9_quality import retained_indices
        keep=retained_indices(len(items),indices)
        if len(keep)==len(items):
            return False
        rejected={rows[i].get("sha256") for i in range(len(rows)) if i not in keep}
        if stage_cache is not None:
            from production_checkpoint import invalidate_clips
            invalidate_clips(stage_cache,topic,rejected)
        for group in (items,plans,capacities,rows):
            group[:]=[group[i] for i in keep]
        # Unselected candidates were already fully screened; do not throw
        # away that work and restart search when actual output rejects a cut.
        restored=0
        while spare_pool and len(items)<12:
            item,plan,cap,row=spare_pool.pop(0)
            if row.get("sha256") in rejected or any(r.get("sha256")==row.get("sha256") for r in rows):
                continue
            items.append(item); plans.append(plan); capacities.append(cap); rows.append(row)
            restored+=1
        print("[V98 SPARES RESTORED]",restored,flush=True)
        for i,row in enumerate(rows,1):
            row["index"]=i
        # Keep used source IDs/hashes reserved; never reselect failed bytes.
        visuals.report.update(scenes=list(rows),opening_review={})
        repairing=True
        try:
            if not usable_picture_pool(capacities,total):
                extend(total)
            if not usable_picture_pool(capacities,total):
                return False
            finalize(total)
            return True
        finally:
            repairing=False
    palette.replace_rejected = replace_rejected
    palette.extend = extend
    palette.finalize = finalize
    if coverage_first:
        # Preserve verified shots when the first search window is exhausted.
        # One bounded recovery prioritizes untried subject queries and shorter
        # intervals; every clip must pass the identical verification gates.
        collect(desired,final=True,allow_partial=True,measured=resume_total is not None)
        if not usable_picture_pool(capacities) and not allow_incomplete:
            if not stop():
                initial_recovery_attempted=True
                attempted={a["query"] for a in attempts}
                fresh=[row for row in candidates if row["visual_search_query"] not in attempted]
                old=[row for row in candidates if row["visual_search_query"] in attempted]
                from itertools import chain
                pending=chain(((row,5.5) for row in fresh),
                              ((row,3.5) for row in old),pending)
                deadline=time.monotonic()+120
                print("[THEME MONTAGE RECOVERY] preserving",len(items),"verified clips; searching fresh subject variants",flush=True)
            # If research failed, stop() prevents any more work, and the
            # original fail-closed report is retained.
            collect(desired,final=True)
        palette.target_seconds=sum(capacities)
    elif defer_until_voice:
        palette.start=start
    else:
        collect(desired)
    return palette

def choose_montage_indices(total, capacities, scores):
    """Retain the opening plus the strongest clips that cover measured speech."""
    if len(capacities)!=len(scores) or not capacities:
        raise ValueError("invalid montage candidates")
    keep = list(range(len(capacities)))
    preferred = min(len(keep),max(2,min(5,math.ceil(float(total)/7))))
    remaining = sum(capacities)
    for i in sorted(keep[1:],key=lambda i:(scores[i],i)):
        if len(keep)>preferred and remaining-capacities[i]+1e-6>=total:
            keep.remove(i)
            remaining-=capacities[i]
    return keep


@contextmanager
def use_independent_montage(palette, media_map=None):
    """Adapt the pinned renderer's SHOT timing only. Speech, its line starts,
    captions, original script and metadata still use the unchanged narration.
    Each worker is single-process and the patch is restored in finally.
    """
    if not getattr(palette,"independent_visual_timeline",False):
        yield
        return
    from purffle_shorts import pipeline
    original = pipeline.split_shots
    def independent(timeline, words, max_seconds):
        total = float(timeline[-1].end)
        if not 0 < total < 60:
            raise RuntimeError("short_duration_invalid: actual speech must be under 60 seconds")
        if getattr(palette,"start",None) is not None:
            begin=palette.start
            palette.start=None
            begin(total)
        if not usable_picture_pool(palette.capacities,total) and palette.extend is not None:
            # The pinned renderer calls split_shots after voice synthesis and
            # before consuming media_map. Extend in place, not via a second TTS.
            palette.extend(total)
        if not usable_picture_pool(palette.capacities,total):
            raise RuntimeError("theme_montage_insufficient_verified_seconds: actual narration exceeds usable verified footage")
        if palette.finalize is not None:
            palette.finalize(total)
        if os.getenv("PURFFLE_VLM_REUSE")=="1":
            from visual_language_review import release_engines
            release_engines()
        if media_map is not None:
            media_map.clear()
            media_map.update(palette.media_map)
        entry_groups=getattr(palette,"countdown_groups",None)
        if entry_groups is not None:
            from countdown import allocate_entry_durations
            durations,entry_timing=allocate_entry_durations(timeline,palette.capacities,entry_groups,total)
        else:
            durations = allocate_durations(total,palette.capacities)
            entry_timing=None
        shots = []
        start = 0.0
        for i,duration in enumerate(durations):
            end = total if i == len(durations)-1 else start + duration
            shots.append(pipeline.SceneTiming(i,start,end))
            start = end
        path = Path(os.getenv("FOOTAGE_REPORT","footage-report.json"))
        if path.is_file():
            from batch import write_json
            report = json.loads(path.read_text(encoding="utf-8"))
            report["visual_timeline"] = [
                {"index":i+1,"start":round(s.start,3),"end":round(s.end,3),
                 "duration":round(s.duration,3),"verified_seconds":round(palette.capacities[i],3)}
                for i,s in enumerate(shots)]
            report["actual_narration_with_end_pad_seconds"] = round(total,3)
            if entry_timing is not None:
                report["countdown_entries"]=entry_timing
                for group in entry_timing:
                    for j in group["shot_indices"]:
                        report["visual_timeline"][j-1]["rank"]=group["rank"]
                from countdown import validate_final_timeline
                validate_final_timeline(report)
            write_json(path,report)
        return shots
    pipeline.split_shots = independent
    try:
        yield
    finally:
        pipeline.split_shots = original
