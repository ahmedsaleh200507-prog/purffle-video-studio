"""Script-first, topic-level real footage planning; no automatic topic selection."""
from contextvars import ContextVar
from contextlib import contextmanager
import os
import re

_ACTIVE = ContextVar("theme_script_first", default=False)

def active():
    return _ACTIVE.get()

@contextmanager
def use_theme():
    token = _ACTIVE.set(True)
    try:
        yield
    finally:
        _ACTIVE.reset(token)

def enabled():
    return os.getenv("PURFFLE_THEME_SCRIPT_FIRST", "1") == "1"

def theme_candidates(topic, scene, common, index):
    """A visual hint is optional, never a demand to film the spoken mechanism."""
    from topic_footage import related_to_topic, is_black_sand_topic, is_glowing_ocean_topic, is_lava_ocean_topic
    from hybrid_visual import synthetic_metadata
    from studio_runtime import SCENE_FIELDS
    # For visible qualifiers, preserve the audited specific query vocabulary.
    from question_grounding import research_family
    family = research_family(topic)
    specific = (is_black_sand_topic(topic) or is_glowing_ocean_topic(topic) or is_lava_ocean_topic(topic)
                or family in {"cat_eyeshine", "flamingo_balance"})
    if family in {"cat_eyeshine", "flamingo_balance"}:
        from topic_footage import deterministic_stock_shots
        # Never spend the budget searching abstract mechanisms or generic birds.
        common = deterministic_stock_shots(topic)
        if family == "cat_eyeshine" and index == 0:
            common = common[:3]  # Opening must show the actual eyeshine.
        if family == "flamingo_balance" and index == 0:
            common = common[:1]  # Opening should show the asked one-leg posture.
    hints = []
    if not specific:
        obj = str(getattr(scene, "object", "") or "").strip()
        query = str(getattr(scene, "visual_search_query", "") or "").strip()
        if (obj and query and related_to_topic(topic, obj, query)
                and not synthetic_metadata(obj + " " + query)
                and not re.search(r"\b(?:microscopic|molecules?|photons?|neurons?|diagram|reenactment|simulation)\b", query, re.I)):
            hints.append(dict(main_character="",object=obj,action="ambient",location="",time="",visual_search_query=query))
    ordered = common[index % len(common):] + common[:index % len(common)] if common else []
    # Topic-grounded deterministic queries are the primary fallback, not literal narration.
    seen=set()
    result=[]
    for row in hints + ordered:
        query=row["visual_search_query"].casefold()
        if query in seen:
            continue
        seen.add(query)
        result.append({**{k:str(row.get(k,"") or "") for k in SCENE_FIELDS},
                       "action":"ambient"})
    return result[:4]

def estimate_story_seconds(screenplay, language):
    from media_first import scene_footage_seconds
    return sum(scene_footage_seconds(s.narration, language) for s in screenplay.scenes)

def draft_theme_story(studio, settings, topic, original_evidence, *, script_only=False, draft_writer=None, audience_first=False, search_plan=None, word_budget=None, duration_check=None, stage_cache=None, initial_duration_candidate=None):
    from hybrid_studio import editorial_evidence
    from science_sources import use_evidence, use_review_feedback, screen_narration, rejected_claim_feedback, discover_evidence
    from science_fact_guard import validate_unsourced_quantities
    from retention_storyboard import audit_storyboard
    from cloud_model_router import model_role
    from visual_director import use_story_scene_target
    from media_first import prepare_verified_palette, validate_narration_timing
    from hybrid_visual import use_hybrid
    from short_recovery import save_reviewed_script
    from editorial_quality import assess, MIN_SCORE, AUDIENCE_MIN_SCORE, audience_rank
    from batch import write_json
    from pathlib import Path
    evidence = editorial_evidence(topic, settings.language, original_evidence)
    report = os.environ.get("SCIENCE_REPORT", "science-report.json")
    # Keep the actual evidence even if the first draft fails a pre-editorial
    # check, so diagnostics and comparisons never lose the research.
    if audience_first:
        from science_sources import _report
        _report(Path(report),evidence,"answer_sources_selected_pending_narration")
    feedback = ""
    quality_path = Path(report).with_name('editorial-quality-report.json')
    quality_attempts = []
    best_revision = None
    best_rank = None
    best_candidate = None
    best_targets = None
    duration_candidate = initial_duration_candidate
    duration_quality = None
    duration_regression_repair_attempted = False
    pre_editorial_candidate = None
    pre_editorial_target = None
    refreshed = False
    rejected_writers=set()
    best_writer_models=set()
    best_team_selection=None
    best_quality=None
    team_pool={}
    writer_team=os.getenv("PURFFLE_WRITER_TEAM")=="1" and os.getenv("PURFFLE_LOCAL_ONLY")=="1"
    parallel=bool(os.getenv("PURFFLE_PARALLEL_WRITER_DIR"))
    one_pass=os.getenv("PURFFLE_ONE_PASS_SHORTS")=="1" and writer_team
    practical=(parallel or one_pass) and os.getenv("PURFFLE_SCIENCE_POLICY")=="practical"
    relaxed=one_pass and os.getenv("PURFFLE_RELAXED_SHORTS")=="1"
    max_attempts = 4 if duration_check is not None or word_budget is not None or parallel else 5
    for attempt in range(max_attempts):
        screenplay = None
        repair_reference_quality=None
        try:
            with use_theme(), use_evidence(evidence), use_review_feedback(feedback), use_story_scene_target(None), model_role("writer",prefer="gemini-3.1-flash-lite" if audience_first else None,
                                exclude=rejected_writers if audience_first else (),allow_reuse=audience_first) as writer_role:
                candidate = None
                if attempt==0 and audience_first and duration_candidate is None and os.getenv("PURFFLE_TEXT_RECOVERY")=="1":
                    from production_checkpoint import load_pending_story
                    pending=load_pending_story(stage_cache,topic,settings,evidence)
                    if pending:
                        candidate,original_writers=pending
                        writer_role["accepted"].extend(original_writers)
                        print("[CHECKPOINT RESUMED] exact unapproved narration; review still required",flush=True)
                if candidate is None and draft_writer is None:
                    from editorial_seed import seed_draft
                    candidate = seed_draft(topic, settings.language, evidence) if attempt == 0 else None
                repair_candidate=duration_candidate or pre_editorial_candidate or best_candidate
                if candidate is None and repair_candidate is not None and (draft_writer is not None or attempt % 2 == 1) and (not writer_team or duration_candidate is not None or attempt % 2 == 1) and not feedback.startswith('NEW REFERENCES:') and not (duration_candidate is not None and draft_writer is not None):
                    from editorial_quality import revise_scenes
                    try:
                        targets=(pre_editorial_target if repair_candidate is pre_editorial_candidate else best_targets if repair_candidate is best_candidate else None)
                        kwargs={"target_scenes":targets} if audience_first and targets else {}
                        ledger=(best_quality or {}).get("independent_claim_review",{}).get("claim_ledger",[])
                        if parallel and repair_candidate is best_candidate and any(r["status"] in ("unsupported_claim","missing_evidence","ambiguous_context") for r in ledger):
                            from parallel_stages import repair_sentences
                            candidate=repair_sentences(studio.llm,topic,settings.language,evidence,repair_candidate,ledger)
                        else:
                            candidate = revise_scenes(studio.llm, topic, settings.language, evidence, repair_candidate, feedback or best_revision, **kwargs)
                        if writer_team and repair_candidate is best_candidate:
                            repair_reference_quality=best_quality
                            writer_role["accepted"]=list(dict.fromkeys([*writer_role["accepted"],*sorted(best_writer_models)]))
                            if best_team_selection:
                                writer_role["team_selection"]=best_team_selection
                            print("[WRITER TEAM] targeted revision; preserved original writer and selector provenance",flush=True)
                    except (RuntimeError, ValueError, TypeError, KeyError, AttributeError) as exc:
                        if audience_first and any(msg in str(exc) for msg in ("All configured text models unavailable","local_ranked_no_eligible_model","local_ranked_models_unavailable")):
                            raise
                        if writer_team and repair_candidate is best_candidate:
                            raise RuntimeError("targeted_revision_failed: "+str(exc)[:180]) from exc
                        candidate = None
                if candidate is None:
                    writer_feedback=feedback
                    if audience_first and repair_candidate is not None and not feedback.startswith("NEW REFERENCES:"):
                        writer_feedback += "\nPrevious narration: " + " ".join(str(s.narration) for s in repair_candidate[0].scenes)
                    if word_budget is not None:
                        writer_feedback=(f"TARGET TOTAL WORDS: {word_budget} words across all narration blocks (approximate, actual audio decides). "
                            "Answer the question and retain the strongest supported fact. Do not pad or speed up the voice. "+writer_feedback)
                    if duration_candidate is not None:
                        writer_feedback=("Shorten the approved narration as a whole; delete nonessential details rather than paraphrasing them. "
                                         "Preserve the exact strongest opening and final sentence wherever possible. Do not trade curiosity or payoff for a shorter generic explanation. "
                                         "Keep the strongest existing opening and exact answer. Remove whole nonessential analogies, extra explanations and repeated endings. "+writer_feedback)
                    from simple_story import use_writer_pool
                    with use_writer_pool(team_pool if writer_team else None):
                        candidate = (draft_writer(studio, topic, settings.language, evidence, writer_feedback)
                                     if draft_writer is not None else studio.draft(topic, style="facts"))
                screenplay, pick, writer = candidate
            if writer_team:
                from writer_preflight import preflight_issues
                issues=preflight_issues({"title":str(getattr(screenplay,"title","")),
                    "narration":[str(s.narration) for s in screenplay.scenes]},settings.language)
                if issues:
                    raise RuntimeError("writer_preflight_rejected: "+", ".join(issues))
            if audience_first and os.getenv("PURFFLE_ANSWER_FIRST_RESEARCH")=="1" and os.getenv("PURFFLE_EVIDENCE_ANCHORS")=="1":
                validate_unsourced_quantities(screenplay,topic,evidence=evidence,repair_optional_sentences=True)
                pre_editorial_candidate=pre_editorial_target=None
            else:
                validate_unsourced_quantities(screenplay,topic)
            # The existing audience-first editor judges hook, rhythm and payoff.
            # Do not impose a second word-count or phrase-list style verdict.
            audit_storyboard(topic, screenplay, settings.language, editorial_reviewed_path=audience_first)
            if word_budget is not None:
                count=len(re.findall(r"\b[\w'-]+\b"," ".join(str(s.narration) for s in screenplay.scenes)))
                if duration_check is None and count>word_budget:
                    raise RuntimeError(f"coverage_word_limit: {count} words exceeds {word_budget}; remove nonessential details, preserve the complete answer")
            if duration_check is None and estimate_story_seconds(screenplay, settings.language) >= 59:
                raise RuntimeError("theme_story_too_long: shorten without losing the complete answer")
            if audience_first and stage_cache is not None:
                from production_checkpoint import save_pending_story
                save_pending_story(stage_cache,topic,settings,screenplay,evidence,writer_role["accepted"])
            fact_role = {"accepted":[]}
            if not audience_first:
                with model_role("fact_reviewer",exclude=set(writer_role["accepted"])) as fact_role:
                    screen_narration(screenplay, evidence, studio.llm, path=report)
            # Audience-first production combines material factual accuracy and
            # editorial quality in one independent review, not per-scene quote copying.
            with model_role("creative_reviewer",exclude=set(writer_role["accepted"]),allow_reuse=audience_first) as editor_role:
                if audience_first:
                    if not any(str(src.get("excerpt","")).strip() for src in evidence.sources):
                        raise RuntimeError("science_sources_unavailable: no source text for review")
                    prior_creative=None
                    if parallel and not practical:
                        from parallel_stages import previous_creative_review
                        prior_creative=previous_creative_review(screenplay,evidence,set(writer_role["accepted"]))
                    if prior_creative is not None:
                        quality=prior_creative
                        editor_role["accepted"].append("local:gptoss20b")
                        print("[CHECKPOINT RESUMED] exact prior GPT-OSS style assessment; new independent fact review required",flush=True)
                    else:
                        quality = assess(studio.llm,topic,settings.language,screenplay,evidence,audience_first=True)
                    if quality["state"]=="unavailable" and editor_role["accepted"]:
                        with model_role("creative_reviewer",exclude=set(editor_role["accepted"])|set(writer_role["accepted"]) if writer_team else set(editor_role["accepted"]),allow_reuse=not writer_team) as alternate_editor:
                            quality=assess(studio.llm,topic,settings.language,screenplay,evidence,audience_first=True)
                        editor_role["accepted"].extend(alternate_editor["accepted"])
                    weak_target=list(dict.fromkeys([*quality.get("style_advisory",[]),
                        *(k for k,v in quality.get("scores",{}).items() if v<9)]))
                    # Don't spend two more calls polishing a draft while
                    # the only available model is also its reviewer. Complete
                    # factual verification first and report the unmet target.
                    independent_style=not (set(writer_role["accepted"]) & set(editor_role["accepted"]))
                    local_used=any(m=="local-qwen" or m.startswith("local:") for m in writer_role["accepted"]+editor_role["accepted"])
                    from editorial_quality import severe_style_weakness,audience_rank,priority_regressions
                    severe=severe_style_weakness(quality)
                    # A confirmed 5/10 story needs a real editorial rescue even
                    # when the local model wrote it. Preserve its factual proof
                    # until a better draft passes the very same review.
                    priority_weak=any(quality.get("scores",{}).get(k,10)<9 for k in
                                      ("hook","curiosity","natural_spoken_language","memorable_payoff"))
                    if weak_target and quality.get("combined_claim_review") and (severe or priority_weak or (independent_style and not local_used)) and (not writer_team or (quality.get("state")=="passed" and not quality.get("fact_review_pending"))):
                        quality["audience_rescue_attempted"]=True
                        # One targeted style improvement, never a factual
                        # rewrite loop. Keep the supported original unless
                        # the revision is independently supported and ranks higher.
                        from editorial_quality import revise_scenes
                        weak=weak_target
                        target=set()
                        if set(weak)&{"hook","curiosity","surprising_true_fact"}:
                            target.add(1)
                        if "memorable_payoff" in weak:
                            target.add(len(screenplay.scenes))
                        if set(weak)&{"natural_spoken_language","coherent_story","complete_exact_answer"}:
                            target.update(range(1,len(screenplay.scenes)+1))
                        try:
                            with model_role("writer",prefer="gemini-3.1-flash-lite",exclude=set(writer_role["accepted"]),allow_reuse=True) as polish_role:
                                if severe and draft_writer is not None and duration_candidate is None and not parallel:
                                    # Do not keep the academic story's premise,
                                    # vocabulary or sentence structure as a constraint.
                                    revised=draft_writer(studio,topic,settings.language,evidence,
                                        "AUDIENCE RESCUE: Write a fresh, simple spoken story around the central answer, not the paper's technical novelty. "
                                        "Start with a striking everyday contrast, explain ONE idea in words a child understands, end with a satisfying realization. "
                                        "Remove irrelevant technical terms. The first six to eight words must earn attention. Resolve the exact question; finish with a complete memorable new insight, not a repeated hook or heading. "
                                        "Do not copy the failed draft. Weaknesses: "+", ".join(weak)+"; editor notes: "+str(quality.get("revision",""))[:500])
                                else:
                                    revised=revise_scenes(studio.llm,topic,settings.language,evidence,
                                        (screenplay,pick,writer),"Improve only "+", ".join(weak)+"; preserve the supported exact answer. "
                                        "Editor notes: "+str(quality.get("revision",""))[:500]+
                                        (f" Keep total narration at or below {word_budget} words; preserve the strongest hook and final reveal." if word_budget is not None else ""),
                                        target_scenes=sorted(target) or None)
                            validate_unsourced_quantities(revised[0],topic,evidence=evidence)
                            audit_storyboard(topic,revised[0],settings.language,editorial_reviewed_path=True)
                            with model_role("creative_reviewer",exclude=set(polish_role["accepted"]),allow_reuse=True) as polish_editor:
                                polished=assess(studio.llm,topic,settings.language,revised[0],evidence,audience_first=True)
                            fits_word_budget=(word_budget is None or sum(len(re.findall(r"\b[\w'-]+\b",str(s.narration))) for s in revised[0].scenes)<=word_budget)
                            regressions=priority_regressions(quality,polished)
                            if regressions:
                                quality["audience_rescue_rejected_regressions"]=regressions
                            if polished["state"]=="passed" and polished.get("combined_claim_review") and fits_word_budget and not regressions and audience_rank(polished)>audience_rank(quality):
                                screenplay,pick,writer=revised
                                quality=polished
                                quality["audience_rescue_attempted"]=True
                                quality["audience_rescue_improved"]=True
                                writer_role["accepted"]=list(dict.fromkeys(writer_role["accepted"]+polish_role["accepted"])) if writer_team else polish_role["accepted"]
                                editor_role["accepted"]=polish_editor["accepted"]
                        except (RuntimeError,ValueError,TypeError,KeyError,AttributeError) as exc:
                            quality["audience_rescue_error"]=type(exc).__name__
                    if (quality["state"]=="passed" or quality.get("fact_review_pending") or ((parallel or one_pass) and quality["state"]=="revision_required")) and os.getenv("PURFFLE_ANSWER_FIRST_RESEARCH")=="1":
                        previous_models=set(writer_role["accepted"]+editor_role["accepted"])
                        verdict=quality.pop("combined_claim_review",None)
                        if one_pass:
                            from one_pass_review import independent_fact_review
                            from production_checkpoint import save_pending_story
                            save_pending_story(stage_cache,topic,settings,screenplay,evidence,writer_role["accepted"])
                            verdict,fact_role=independent_fact_review(studio.llm,topic,screenplay,evidence,quality.get("claim_anchors",[]),previous_models)
                            if verdict["state"]=="unavailable":
                                quality["independent_recheck_unavailable"]=True
                                quality["editorial_target_met"]=False
                        elif verdict is not None:
                            # The independent-of-writer editor already checked every
                            # spoken block and valid source anchors in this call.
                            fact_role={"accepted":list(editor_role["accepted"])}
                            # In #61 the same writer/editor gave a conflicting
                            # buoyancy explanation 9/10. Use the existing
                            # fact-only reviewer when independence is lost.
                            if writer_team or set(writer_role["accepted"]) & set(editor_role["accepted"]):
                                from editorial_quality import audit_claim_support
                                with model_role("fact_reviewer",exclude=previous_models if writer_team else set(writer_role["accepted"]),allow_reuse=False) as independent:
                                    checked=audit_claim_support(studio.llm,topic,screenplay,evidence,quality.get("claim_anchors",[]))
                                if checked["state"] in {"passed","rejected"} and independent["accepted"]:
                                    verdict=checked
                                    fact_role=independent
                                else:
                                    quality["independent_recheck_unavailable"]=True
                                    quality["editorial_target_met"]=False
                                    if writer_team:
                                        verdict={"state":"unavailable","reason":"Independent fact reviewer unavailable"}
                        else:
                            from editorial_quality import audit_claim_support
                            preference="qwen/qwen3.8-27b" if settings.language=="en" else None
                            with model_role("fact_reviewer",prefer=preference,exclude=previous_models,allow_reuse=not writer_team) as fact_role:
                                verdict=audit_claim_support(studio.llm,topic,screenplay,evidence,quality.get("claim_anchors",[]))
                            if verdict["state"]=="unavailable" and fact_role["accepted"]:
                                # An accepted JSON response can still omit valid source
                                # proof. Retry this review once, not the writer. Never
                                # shop for a positive verdict after a substantive rejection.
                                failed_reviewers=set(fact_role["accepted"])
                                first_verdict=dict(verdict)
                                # Prefer a different reviewer, but do not exclude the
                                # only reachable endpoint from a single corrective
                                # attempt on the *same* narration.
                                with model_role("fact_reviewer",prefer=preference,exclude=failed_reviewers|previous_models if writer_team else failed_reviewers,allow_reuse=not writer_team) as retry_role:
                                    verdict=audit_claim_support(studio.llm,topic,screenplay,evidence,quality.get("claim_anchors",[]),
                                        retry_reason=first_verdict.get("reason","Incomplete review"))
                                verdict["prior_technical_verdict"]=first_verdict
                                fact_role["accepted"].extend(retry_role["accepted"])
                        if writer_team and verdict.get("failure_category")=="citation_mismatch" and verdict.get("state")=="rejected":
                            from editorial_quality import audit_claim_support, repair_citation_mismatch
                            # Do not rewrite or search again for a citation-link error.
                            # Full semantic review is mandatory after remapping.
                            def remap():
                                with model_role("fact_reviewer",exclude=previous_models,allow_reuse=False) as mapper:
                                    result=audit_claim_support(studio.llm,topic,screenplay,evidence,[],
                                        retry_reason="Select new passages for the unchanged narration. Recheck all material claims.")
                                fact_role["accepted"].extend(mapper["accepted"])
                                return result if mapper["accepted"] else {"state":"unavailable","reason":"Citation mapper unavailable"}
                            def reverify(anchors):
                                with model_role("fact_reviewer",exclude=previous_models,allow_reuse=False) as verifier:
                                    result=audit_claim_support(studio.llm,topic,screenplay,evidence,anchors)
                                fact_role["accepted"].extend(verifier["accepted"])
                                return result if verifier["accepted"] else {"state":"unavailable","reason":"Citation reverification unavailable"}
                            verdict=repair_citation_mismatch(verdict,remap,reverify)
                        quality["independent_claim_review"]=verdict
                        if (practical or (one_pass and verdict.get("science_policy")=="practical")) and verdict["state"] in ("passed","rejected"):
                            quality["exact_question_answered"]=verdict.get("exact_answer_supported") is True
                            quality["no_unsupported_or_misleading_claims"]=verdict.get("all_material_claims_supported") is True
                            quality["science_policy"]="practical"
                        quality["reviewer_model_reused"]=bool((set(writer_role["accepted"]) if verdict.get("mode")=="combined_editorial_and_material_fact_review" else previous_models) & set(fact_role["accepted"]))
                        if verdict["state"]=="unavailable":
                            quality.update(state="science_review_unavailable",reason=verdict["reason"])
                        if verdict["state"]=="passed" and verdict.get("claim_anchors"):
                            quality["claim_anchors"]=verdict["claim_anchors"]
                            quality["anchor_state"]="verified_by_fact_review"
                            if quality.pop("fact_review_pending",False):
                                from editorial_quality import audience_style_advisory
                                quality["state"]="passed"
                                quality["style_advisory"]=audience_style_advisory(quality)
                                quality["editorial_target_met"]=not quality["style_advisory"] and all(
                                    v>=9 for v in quality["scores"].values()) and not quality.get("reviewer_model_reused")
                        if verdict["state"]=="rejected":
                            if practical:
                                quality["style_revision"]=quality.get("revision","")
                            quality.update(state="revision_required",no_unsupported_or_misleading_claims=False,revision=verdict["reason"])
                        if writer_team and verdict["state"]=="passed" and not verdict.get("claim_ledger"):
                            quality.update(state="science_review_unavailable",reason="Claim-level evidence ledger missing")
                    if relaxed:
                        from editorial_quality import apply_relaxed_audience_policy
                        quality=apply_relaxed_audience_policy(quality)
                    elif os.getenv("PURFFLE_STRICT_AUDIENCE_TEXT")=="1":
                        from editorial_quality import enforce_audience_floor
                        quality=enforce_audience_floor(quality)
                    from science_sources import _report
                    _report(Path(report), evidence, "audience_editorial_review" if quality["state"] == "passed" else "failed",
                            error="" if quality["state"] == "passed" else str(quality.get("reason") or quality.get("revision") or quality.get("error_type") or "review rejected"),
                            checks=quality.get("claim_anchors",[]),
                            claim_ledger=quality.get("independent_claim_review",{}).get("claim_ledger",[]))
                else:
                    quality = assess(studio.llm,topic,settings.language,screenplay,evidence)
            quality.update(attempt=attempt+1,editor_model_reused=bool(set(writer_role["accepted"]) & set(editor_role["accepted"])),
                           writer_models=sorted(set(writer_role["accepted"])),
                           editor_models=sorted(set(editor_role["accepted"])),
                           fact_reviewer_models=sorted(set(fact_role["accepted"])))
            if writer_role.get("team_selection"):
                quality["writer_team_selection"]=writer_role["team_selection"]
            from editorial_quality import weighted_score,WEIGHTS
            if set(quality.get("scores",{}))==set(WEIGHTS):
                quality["weighted_score"]=weighted_score(quality["scores"])
                quality["weights"]=WEIGHTS
            if (parallel or one_pass) and not relaxed and quality["state"]=="passed":
                if (quality.get("weighted_score",0)<85 or
                        min(quality.get("scores",{}).values(),default=0)<8):
                    quality.update(state="revision_required",editorial_target_met=False,revision="Improve only weak audience dimensions; weighted 85/100 and each dimension 8/10 required.")
            quality["narration"] = [str(scene.narration) for scene in screenplay.scenes]
            quality["draft_origin"] = str(writer or "model")
            if writer_team and repair_reference_quality is not None:
                from editorial_quality import DIMENSIONS
                before=repair_reference_quality.get("scores",{})
                after=quality.get("scores",{})
                drops={k:before[k]-after[k] for k in DIMENSIONS
                       if type(before.get(k)) is int and type(after.get(k)) is int and after[k]<before[k]}
                quality["repair_quality_comparison"]={"previous_attempt":repair_reference_quality.get("attempt"),
                    "regressions":drops,"previous_scores":before}
                if not relaxed and quality.get("state")=="passed" and any(v>=2 for v in drops.values()) and (
                        not practical or repair_reference_quality.get("independent_claim_review",{}).get("state")=="passed"):
                    quality.update(state="revision_required",editorial_target_met=False,
                        revision="Targeted repair materially degraded audience quality: "+str(drops))
            if audience_first and stage_cache is not None and quality["state"]=="revision_required":
                # Never recover a substantively rejected draft as if its
                # reviewer had merely been unavailable.
                from production_checkpoint import safe_put
                safe_put(stage_cache,"pending-story",str(topic),{"state":"rejected"})
            # Never synthesize or extend the footage pool for an editorially rejected draft.
            # Only a source-supported candidate is eligible for measured duration fitting.
            duration_error = ""
            if quality["state"] == "passed" and duration_check is not None:
                # Preserve the already approved independent story if footage
                # fails. It is not a successful output until audio and video fit.
                if duration_candidate is None:
                    save_reviewed_script(screenplay, settings.language, topic)
                    if stage_cache is not None:
                        from production_checkpoint import save_approved_story
                        save_approved_story(stage_cache,topic,settings,screenplay,evidence,quality,search_plan,quality_attempts)
                write_json(quality_path,{"state":"script_approved_pending_footage","attempts":quality_attempts+[dict(quality)],"selected_attempt":None})
                regressions=priority_regressions(duration_quality,quality) if audience_first and duration_quality is not None else []
                if duration_quality is not None and (regressions or audience_rank(quality)<audience_rank(duration_quality)):
                    quality["duration_revision_quality_regression"]=True
                    quality["duration_revision_regressed_dimensions"]=regressions
                    # One extra editorial attempt on a quality regression,
                    # when the existing bounded attempt budget permits it.
                    # Never overwrite the earlier approved story in this step.
                    if not relaxed and attempt<max_attempts-1 and not duration_regression_repair_attempted:
                        duration_regression_repair_attempted=True
                        quality.update(state="duration_revision_required",reason="Shorter draft lost audience quality; preserve the original hook and payoff.")
                        quality_attempts.append(quality)
                        write_json(quality_path,{"state":quality["state"],"attempts":quality_attempts,"selected_attempt":None})
                        feedback="Preserve the original opening and ending. Shorten only the middle; do not reduce curiosity, natural storytelling or payoff."
                        continue
                measured = duration_check(screenplay)
                quality["duration_check"] = measured
                if measured.get("state")=="fits" and duration_candidate is not None:
                    save_reviewed_script(screenplay,settings.language,topic)
                    if stage_cache is not None:
                        from production_checkpoint import save_approved_story
                        save_approved_story(stage_cache,topic,settings,screenplay,evidence,quality,search_plan,quality_attempts)
                if measured.get("state") != "fits":
                    # A reduction of one word repeatedly failed on real Piper
                    # audio. Leave modest room for spoken-language variation.
                    spoken_count=len(re.findall(r"\b[\w'-]+\b", " ".join(str(s.narration) for s in screenplay.scenes)))
                    previous_budget=word_budget-1 if word_budget is not None else spoken_count
                    word_budget = max(12, min(previous_budget, measured["next_word_budget"], int(spoken_count*.85)))
                    duration_error = (f"coverage_actual_voice_too_long: {measured['duration']:.2f}s; "
                                      f"shorten the existing narration toward {word_budget} words")
                    quality.update(state="duration_revision_required", reason=duration_error)
                    if duration_quality is None or (not regressions and audience_rank(quality)>=audience_rank(duration_quality)):
                        duration_candidate=(screenplay,pick,writer)
                        duration_quality=dict(quality)
            quality_attempts.append(quality)
            write_json(quality_path,{"state":quality["state"],"attempts":quality_attempts,
                                     "selected_attempt":attempt+1 if quality["state"]=="passed" else None})
            if duration_error:
                raise RuntimeError(duration_error)
            if quality["state"]=="science_review_unavailable":
                raise RuntimeError("science_review_unavailable: "+quality["reason"])
            if quality["state"]=="unavailable":
                raise RuntimeError("editorial_quality_unavailable: no valid quality assessment")
            if quality["state"]!="passed":
                minimum = AUDIENCE_MIN_SCORE if audience_first else MIN_SCORE
                weak=", ".join(f"{k}={v}/10" for k,v in quality["scores"].items() if v<minimum)
                raise RuntimeError("editorial_quality_rejected: "+weak+"; "+quality["revision"])
            print("[EDITORIAL QUALITY] Audience-first material-fact and story review passed" if audience_first else "[EDITORIAL QUALITY] Script scored 10/10 on every editorial dimension before footage search",flush=True)
            break
        except (RuntimeError, ValueError, TypeError) as exc:
            from coverage_first import CoverageInputError
            if isinstance(exc,CoverageInputError):
                raise
            if not quality_attempts or quality_attempts[-1]["attempt"] != attempt + 1:
                failed = {"attempt": attempt + 1, "state": "pre_editorial_rejected",
                    "reason": str(exc)[:400],
                    "narration": [str(scene.narration) for scene in screenplay.scenes] if screenplay else []}
                if str(exc).startswith("science_claim_unverified:"):
                    import json
                    try:
                        review = json.loads(Path(report).read_text(encoding="utf-8"))
                        failed["science_checks"] = review.get("scene_checks", [])
                        failed["science_error"] = review.get("error", "")
                    except (OSError, ValueError, TypeError):
                        pass
                quality_attempts.append(failed)
                if audience_first:
                    from science_sources import _report
                    _report(Path(report),evidence,"failed",error=str(exc))
                write_json(quality_path, {"state": "pre_editorial_rejected", "attempts": quality_attempts,
                                         "selected_attempt": None})
            if attempt == max_attempts - 1 or str(exc).startswith(("science_review_unavailable:","editorial_quality_unavailable:","coverage_story_unfit:")):
                raise
            if audience_first and any(msg in str(exc) for msg in ("All configured text models unavailable","local_ranked_no_eligible_model","local_ranked_models_unavailable")):
                # The router already tried all healthy alternatives and one
                # bounded CPU recovery. Do not spend two more empty attempts.
                raise
            if str(exc).startswith("unverified_quantitative_claim:") and screenplay is not None:
                pre_editorial_candidate=(screenplay,pick,writer)
                match=re.search(r"scene (\d+)",str(exc))
                pre_editorial_target=[int(match.group(1))] if match else None
            repair = rejected_claim_feedback(report, screenplay) if screenplay is not None and "unsupported narration scene" in str(exc) else ""
            if str(exc).startswith("editorial_quality_rejected:"):
                if audience_first:
                    rejected_writers.update(writer_role["accepted"])
                previous = " ".join(str(scene.narration) for scene in screenplay.scenes)
                # Keep the best science-screened draft, not just the most recent one.
                # A regression must never erase a stronger earlier candidate.
                values = list(quality["scores"].values())
                rank = ((int(quality.get("exact_question_answered") is True),
                         int(quality.get("no_unsupported_or_misleading_claims") is True),
                         int(quality.get("has_concrete_supported_surprise") is True),
                         min(values,default=0),sum(values)) if audience_first else
                        (sum(quality.get(k) is True for k in ("exact_question_answered","has_concrete_supported_surprise","no_unsupported_or_misleading_claims")),
                         min(values,default=0),sum(values)))
                if best_rank is None or rank > best_rank:
                    # A scientifically rejected previous version is a repair target,
                    # not a publishable result. Keep its audience strengths.
                    if writer_team and repair_reference_quality is not None and quality.get("repair_quality_comparison",{}).get("regressions"):
                        previous_scores=repair_reference_quality.get("scores",{})
                        if any(v>=2 for v in quality["repair_quality_comparison"]["regressions"].values()) and not (practical and quality.get("independent_claim_review",{}).get("state")=="passed"):
                            feedback=best_revision or "Repair only unsupported wording while preserving the previous hook and payoff."
                            continue
                    best_rank = rank
                    best_quality=dict(quality)
                    best_candidate = (screenplay, pick, writer)
                    best_writer_models=set(writer_role["accepted"])
                    best_team_selection=writer_role.get("team_selection")
                    # A creative score is not a license to import facts from
                    # the reviewer's suggested script. Real drafts regressed
                    # when the editor invented a numerical hook. For style
                    # alone, reuse scores and the actual retrieved evidence.
                    best_targets=None
                    correction=str(exc)[:550]
                    if audience_first:
                        if quality.get("exact_question_answered") is True and quality.get("no_unsupported_or_misleading_claims") is True:
                            # A missing surprise is an editorial issue, not
                            # permission to copy a reviewer-written new story.
                            correction=(weak or "Concrete surprise missing")+". Improve only the weak parts using the actual sources; no new unsupported measurements or causal claims."
                            if practical:
                                correction+=" Editor feedback: "+str(quality.get("revision",""))[:500]
                            if quality.get("has_concrete_supported_surprise") is False:
                                correction+=" Bring the strongest observed detail into the opening."
                        elif quality.get("exact_question_answered") is True:
                            rejected=quality.get("independent_claim_review",{}).get("scene_checks",[]) or quality.get("material_scene_checks",[])
                            best_targets=sorted({row["scene"] for row in rejected if row.get("material_claims_supported") is False
                                                 and type(row.get("scene")) is int and 1<=row["scene"]<=len(screenplay.scenes)}) or None
                            if best_targets:
                                correction="Correct only the unsupported wording: "+str(quality.get("revision",""))[:500]
                        best_revision="EDITORIAL REVISION: "+correction+" Preserve supported facts, wording and natural speech."
                    else:
                        best_revision=("EDITORIAL REVISION: Previous narration (preserve its supported meaning): "+previous[:1000]+
                                       "\nWeak dimensions: "+correction+"\nPreserve the strongest supported facts and their original scope.")
                feedback = best_revision
            else:
                previous = " ".join(str(s.narration) for s in screenplay.scenes) if screenplay is not None else ""
                feedback = (repair + " Correct only the unsupported or excessive parts. Keep a natural compelling hook, complete causal answer and memorable payoff. "
                            + str(exc)[:400] + ("\nPrevious narration (edit only what is needed): " + previous[:1200] if previous else "")).strip()
                if str(exc).startswith("unverified_quantitative_claim:"):
                    feedback += " Remove the unsupported measurement entirely and use a supported qualitative detail instead; do not substitute another number or merely change its formatting."
            if "topic mismatch" in str(exc):
                feedback = ("ANSWER THE EXACT QUESTION: " + str(topic) + ". Name the actual subject and explain the asked mechanism and outcome in plain language using the available sources. "
                            "A life-cycle summary or a different fact is not sufficient. Preserve uncertainty. " + feedback)
            if not refreshed and "unsupported narration scene" in str(exc) and "topic mismatch" not in str(exc) and evidence.method == "model_screened_reference":
                import json
                try:
                    checks=json.loads(Path(report).read_text(encoding="utf-8")).get("scene_checks",[])
                except (OSError,ValueError,TypeError):
                    checks=[]
                # Partial approval of tangential facts is not proof the source answers the question.
                from question_grounding import reference_relevant
                answer_source_missing = not any(reference_relevant(topic, str(src.get("title","")), str(src.get("excerpt",""))) for src in evidence.sources)
                missing_mechanism = any(row.get("supported") is False and re.search(
                    r"source.{0,100}(?:do not|does not|lack|missing|cannot|insufficient|don't).{0,100}(?:explain|mechanism|answer|caus|color|colour)|(?:mechanism|answer).{0,60}(?:not supported|not explain|missing|absent)",
                    str(row.get("reason","")), re.I) for row in checks)
                if checks and (answer_source_missing or missing_mechanism or not any(row.get("supported") is True for row in checks)):
                    refreshed=True
                    try:
                        new=discover_evidence(topic,settings.language,exclude_urls=[s["url"] for s in evidence.sources])
                        evidence=new
                        best_revision = None
                        best_rank = None
                        best_candidate = None
                        feedback = ("NEW REFERENCES: Discard previous unsupported claims. Answer the exact question " + str(topic)
                                    + " using the newly retrieved explanation. Open with a concrete surprising supported fact; explain the mechanism in natural speech and finish with a memorable payoff.")
                        print("[RESEARCH] Replaced wholly unsupported source bundle",flush=True)
                    except RuntimeError:
                        # A failed search is not proof that the existing topic-relevant source is unusable.
                        # Retry with a narrower supported explanation; the same science gate must still pass.
                        feedback += " Alternative sources unavailable. Rewrite using ONLY claims directly supported by the existing reference passages."
            # The audience-first review replaces per-scene science checks, so
            # its negative answer/support verdict must also reach source recovery.
            # Add distinct retrieved excerpts once, rather than asking the same
            # evidence-starved writer to guess the missing answer five times.
            if (audience_first and not refreshed and evidence.method == "model_screened_reference"
                    and str(exc).startswith("editorial_quality_rejected:")
                    # If the editorial answer was complete and the fact reviewer
                    # localized the failure to a subset of blocks, repair those
                    # blocks against the existing evidence before replacing sources.
                    and not parallel
                    and not (writer_team and best_targets and len(best_targets)<len(screenplay.scenes) and quality.get("exact_question_answered") is True)
                    and (quality.get("exact_question_answered") is False
                         or quality.get("independent_claim_review",{}).get("exact_answer_supported") is False
                         or (draft_writer is None and quality.get("no_unsupported_or_misleading_claims") is False))):
                refreshed = True
                old_urls = {src["url"] for src in evidence.sources}
                try:
                    if os.getenv("PURFFLE_ANSWER_FIRST_RESEARCH")=="1":
                        from science_sources import discover_answer_evidence
                        extra, search_plan=discover_answer_evidence(topic,settings.language,studio.llm,exclude_urls=old_urls,search_plan=search_plan,screen=False)
                    elif search_plan is None:
                        # Keep the existing source refresh fast when it can answer.
                        try:
                            extra = discover_evidence(topic, settings.language, exclude_urls=old_urls)
                        except RuntimeError:
                            from science_sources import discover_production_evidence
                            extra, search_plan = discover_production_evidence(topic,settings.language,
                                studio.llm,exclude_urls=old_urls)
                    else:
                        from science_sources import discover_production_evidence
                        extra, search_plan = discover_production_evidence(topic,settings.language,
                            studio.llm,exclude_urls=old_urls,search_plan=search_plan)
                    fresh = [dict(src, id=f"alternate-{i}") for i, src in enumerate(extra.sources, 1)
                             if src.get("url") not in old_urls and str(src.get("excerpt", "")).strip()]
                    if fresh:
                        from science_sources import Evidence
                        from question_grounding import reference_relevant
                        # Do not keep irrelevant first-search results in every
                        # following writer/reviewer request. Retain the useful
                        # complementary passages alongside the new evidence.
                        retained=[src for src in evidence.sources if reference_relevant(topic,str(src.get("title","")),str(src.get("excerpt","")))]
                        evidence = Evidence(str(topic), tuple((fresh + retained)[:4]), evidence.method)
                        best_candidate = best_rank = best_revision = duration_candidate = pre_editorial_candidate = best_targets = best_quality = None
                        from science_sources import _report
                        _report(Path(report),evidence,"answer_sources_selected_pending_narration")
                        feedback = ("NEW REFERENCES: Answer the exact question using the retrieved explanation. "
                                    "Keep supported facts, distinguish hypotheses from established facts, "
                                    "and do not introduce unsupported details. " + str(exc)[:500])
                        print("[RESEARCH] Added independent alternative answer sources", flush=True)
                except RuntimeError:
                    feedback += " Alternative answer sources unavailable; do not guess missing facts."
            if best_revision and duration_candidate is None and not str(exc).startswith(("editorial_quality_rejected:","coverage_")) and not feedback.startswith("NEW REFERENCES:"):
                feedback = best_revision + "\nThe last attempted revision failed. Return to the stronger source-screened draft; avoid the last revision's error: " + str(exc)[:160]
    save_reviewed_script(screenplay, settings.language, topic)
    print("[THEME SCRIPT FIRST] Source-screened story completed before footage search", flush=True)
    if script_only:
        if parallel:
            from production_checkpoint import save_approved_story,load_approved_story
            save_approved_story(stage_cache,topic,settings,screenplay,evidence,quality,search_plan,quality_attempts[:-1])
            if not load_approved_story(stage_cache,topic,settings):
                raise RuntimeError("parallel_approved_checkpoint_invalid")
        # Explicit diagnostic mode: no footage, no TTS, no MP4, no publication status.
        return None, screenplay, pick, writer, evidence
    # Production uses an independent montage, not one clip per spoken block.
    if audience_first:
        from theme_montage import prepare_theme_pool
        with use_theme(), use_hybrid():
            visual_topic = search_plan[0] if search_plan and str(settings.language).startswith("de") else topic
            if os.getenv("PURFFLE_VOICE_FIRST_POOL")=="1":
                palette = prepare_theme_pool(visual_topic, settings, studio.llm, screenplay,defer_until_voice=True)
            else:
                palette = prepare_theme_pool(visual_topic, settings, studio.llm, screenplay)
        return palette, screenplay, pick, writer, evidence
    # Preserve the legacy entry point for existing regression callers.
    count = len(screenplay.scenes)
    with use_theme(), use_hybrid():
        palette = prepare_verified_palette(topic, settings, studio.llm, storyboard=screenplay,
            min_scenes=count, max_scenes=count, theme_storyboard=True,
            shot_budget_seconds=130, stop_on_missing=True)
    validate_narration_timing(palette, screenplay, settings.language)
    return palette, screenplay, pick, writer, evidence
