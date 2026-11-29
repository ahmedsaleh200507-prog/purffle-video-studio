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
        feedback=""
        for attempt in range(2):
            try:
                with use_story_scene_target(None), use_palette(palette), use_evidence(evidence), use_review_feedback(feedback):
                    screenplay,pick,writer=studio.draft(topic,style="facts")
                validate_unsourced_quantities(screenplay,topic)
                audit_storyboard(topic,screenplay,settings.language)
                validate_narration_timing(palette,screenplay,settings.language)
                screen_narration(screenplay,evidence,studio.llm,path=report)
                print("[HYBRID STUDIO] Fresh script on independently screened real footage",flush=True)
                return palette,screenplay,pick,writer,evidence
            except (RuntimeError,ValueError,TypeError) as exc:
                if str(exc).startswith("science_review_unavailable:"):
                    raise
                # Retrying an accuracy/timing failure should not turn the
                # rewrite into a dry source summary or force a new shot.
                feedback=("Repair only the unsupported or overlong part. Keep the strongest truthful "
                          "hook, natural spoken rhythm and satisfying answer. Write a compact connected "
                          "story from the selected footage and factual brief. "+str(exc)[:160])
                if "unsupported narration scene" in str(exc) and "screenplay" in locals():
                    # Put the concrete rejected/approved facts first so the
                    # bounded feedback context cannot truncate the important part.
                    repair = rejected_claim_feedback(report,screenplay)
                    feedback = (repair + " " + feedback).strip() if repair else feedback
                if attempt==1:
                    raise
    raise RuntimeError("hybrid_visual_first_script_unavailable")
