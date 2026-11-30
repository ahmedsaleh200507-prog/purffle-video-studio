"""Visual-first production: collect actual footage, then write to the palette."""
import os
from pathlib import Path
from hybrid_visual import use_hybrid

def editorial_evidence(topic, language, evidence):
    if evidence.method != "curated_editor_reviewed":
        return evidence
    from science_sources import Evidence
    from fact_checked_topics import ground_verified_documentary, ground_lightning_explainer
    # Use the old approved script as a bounded factual brief, not as the
    # actual spoken script and not as invented verbatim source excerpts.
    data = ground_verified_documentary({}, topic, language, scene_count=3)
    if not data.get("scenes"):
        data = ground_lightning_explainer({}, topic, language, scene_count=3)
    texts = [str(row["narration"]) for row in data.get("scenes", [])]
    if not texts:
        raise RuntimeError("hybrid_visual_first_no_editorial_facts")
    source = {"id":"editorial-1","title":"Previously approved factual narration",
              "url":evidence.sources[0]["url"],"tier":"prior_editorial_dossier",
              "related_source_urls":[s["url"] for s in evidence.sources],
              "excerpt":" ".join(texts)}
    return Evidence(topic,(source,),"model_screened_editorial_dossier")

def draft_from_verified_footage(studio, settings, topic, original_evidence):
    from media_first import prepare_verified_palette, use_palette, validate_narration_timing
    from science_sources import use_evidence, use_review_feedback, screen_narration, rejected_claim_feedback
    from visual_director import use_story_scene_target
    from science_fact_guard import validate_unsourced_quantities
    from retention_storyboard import audit_storyboard
    from curiosity_reference_dossiers import exact_kind
    report=Path(os.environ.get("SCIENCE_REPORT","science-report.json"))
    compact=exact_kind(topic) in {"black_hole_inside","dream_forgetting"}
    evidence=editorial_evidence(topic,settings.language,original_evidence)
    # Set a lower minimum, never require a new shot for each scientific
    # sentence. Existing probe/clip/motion/license/crop gates remain.
    with use_hybrid():
        palette=prepare_verified_palette(topic,settings,studio.llm,
            min_scenes=2,max_scenes=2 if compact else 3,clip_seconds=7.5,
            shot_budget_seconds=95)
        from creative_director import enabled as compare_enabled, choose
        from batch import write_json
        from production_checkpoint import read
        compare=compare_enabled()
        from cloud_model_router import model_role
        separated=compare and os.getenv('PURFFLE_ROLE_SEPARATION')=='1'
        authors_used=set()
        attempts_log=[]
        accepted=[]
        feedback=""
        # Compare at most two valid drafts, but allow additional source-grounded repairs.
        attempt_limit = 4
        for attempt in range(attempt_limit):
            screenplay=None
            author={"accepted":[]}
            attempt_log=None
            review_path=(report.with_name(report.stem+f"-creative-{attempt+1}"+report.suffix)
                         if compare else report)
            review_path.unlink(missing_ok=True)
            try:
                retry_routing = separated or (attempt > 0 and os.getenv("PURFFLE_CLOUD_MODEL_ROUTER") == "1")
                preference = ("gemini" if attempt % 2 == 0 else "groq") if separated else (("gemini" if attempt % 2 else "groq") if retry_routing else None)
                # On the final ordinary repair allow a previously successful writer.
                # A new draft may succeed with corrected evidence even if every
                # alternate model is rate-limited. Explicit separation mode remains strict.
                exclusions = authors_used if separated or (retry_routing and attempt < attempt_limit - 1) else ()
                with model_role("writer",prefer=preference,
                                exclude=exclusions) as author, use_story_scene_target(None), use_palette(palette), use_evidence(evidence), use_review_feedback(feedback):
                    screenplay,pick,writer=studio.draft(topic,style="facts")
                author_models=set(author["accepted"])
                authors_used.update(author_models)
                attempt_log={"attempt":attempt+1,"writer_models":sorted(author_models)}
                attempts_log.append(attempt_log)
                if separated and not author_models:
                    raise RuntimeError("creative_writer_identity_unverified")
                validate_unsourced_quantities(screenplay,topic)
                audit_storyboard(topic,screenplay,settings.language)
                validate_narration_timing(palette,screenplay,settings.language)
                with model_role("fact_reviewer",exclude=author_models if separated else ()) as fact_role:
                    screen_narration(screenplay,evidence,studio.llm,path=review_path)
                attempt_log["fact_reviewer_models"]=sorted(set(fact_role["accepted"]))
                if separated and (not fact_role["accepted"] or author_models.intersection(fact_role["accepted"])):
                    raise RuntimeError("creative_fact_reviewer_identity_unverified")
                print("[HYBRID STUDIO] Fresh script on independently screened real footage",flush=True)
                if not compare:
                    return palette,screenplay,pick,writer,evidence
                accepted.append((screenplay,pick,writer,review_path,attempt+1,author_models))
                attempt_log["state"]="screened"
                if len(accepted) >= 2:
                    break
                feedback=("Create a genuinely different hook and story angle "
                          "using the same verified footage and supported facts. "
                          "Make the causal answer and memorable payoff more satisfying, "
                          "without repeating facts or adding filler. Use the natural time "
                          "needed, under 60 seconds and within the footage limits.")
            except (RuntimeError,ValueError,TypeError) as exc:
                if compare:
                    if attempt_log is None:
                        attempt_log={"attempt":attempt+1,"writer_models":sorted(set(author["accepted"]))}
                        attempts_log.append(attempt_log)
                    attempt_log.update(state="rejected",error_type=type(exc).__name__)
                    failed=read(review_path)
                    if not accepted:
                        if failed is not None and failed.get("state")=="failed":
                            write_json(report,failed)
                        else:
                            write_json(report,{"state":"failed","error":str(exc)[:160]})
                        write_json(report.with_name("creative-director-report.json"),
                                   {"state":"no_screened_candidate","model_roles":attempts_log,
                                    "role_separation_requested":separated})
                if accepted:
                    break
                if str(exc).startswith("science_review_unavailable:") and not separated:
                    raise
                feedback=("Repair only the unsupported or overlong part. Keep the strongest truthful "
                          "hook, natural spoken rhythm and satisfying answer. Write a compact connected "
                          "story from the selected footage and factual brief. "+str(exc)[:160])
                if "unsupported narration scene" in str(exc) and screenplay is not None:
                    repair = rejected_claim_feedback(review_path,screenplay)
                    feedback = (repair + " " + feedback).strip() if repair else feedback
                if attempt >= 1:
                    feedback += (" Use only the source fact cards; omit any unsupported detail, "
                                 "including inferred color, composition, location or quantities. "
                                 "Keep each sentence to one directly supported idea. "
                                 "Do not fill a scene with an invented claim.")
                if attempt == attempt_limit - 1:
                    raise
        if accepted:
            screened_authors=set().union(*(row[5] for row in accepted))
            with model_role("creative_reviewer",exclude=screened_authors if separated else ()) as editor:
                comparison=choose(studio.llm,topic,settings.language,[row[0] for row in accepted])
            if separated and comparison["state"]=="compared" and (
                    not editor["accepted"] or screened_authors.intersection(editor["accepted"])):
                comparison.update(state="comparison_identity_unverified",selected=1)
                for row in comparison["candidates"]:
                    row.pop("scores",None)
                    row.pop("weighted_score",None)
            comparison["model_roles"]=attempts_log
            comparison["editor_models"]=sorted(set(editor["accepted"]))
            comparison["role_separation_requested"]=separated
            winner=accepted[comparison["selected"]-1]
            for row,record in zip(comparison["candidates"],accepted):
                row["draft_attempt"]=record[4]
            comparison["selected_draft_attempt"]=winner[4]
            # The canonical science report must describe the selected script,
            # not whichever draft happened to run last.
            proof=read(winner[3])
            if proof is None:
                raise RuntimeError("creative_comparison_missing_winner_science_report")
            write_json(report,proof)
            write_json(report.with_name("creative-director-report.json"),comparison)
            screenplay,pick,writer=winner[:3]
            return palette,screenplay,pick,writer,evidence
    raise RuntimeError("hybrid_visual_first_script_unavailable")
