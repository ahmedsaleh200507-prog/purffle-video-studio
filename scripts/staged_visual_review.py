"""Cheap checks on all candidates; slow local vision only on ranked finalists."""
from pathlib import Path
import os
import re


def graphic_wildlife_metadata(topic, text):
    """General educational stock should not show animal carcasses or gore."""
    from question_grounding import animal_subjects
    if not animal_subjects(topic):
        return False
    text=str(text).casefold()
    if re.search(r"\b(?:gore|bloody carcass|animal carcass|disembowel\w*|eviscerat\w*|bloody kill)\b",text):
        return True
    return bool(re.search(r"\b(?:kill|killing|carcass|brutal|bloody|blood|dead animal)\b",text) and
                re.search(r"\b(?:predator|prey|hunting|carnivore|feast|feeding|lion|tiger|shark)\b",text))


def graphic_wildlife_caption(topic,text):
    from question_grounding import animal_subjects
    text=str(text).casefold()
    if not animal_subjects(topic):
        return False
    if re.search(r"\b(?:no|not|without)\b.{0,30}\b(?:blood|gore|carcass|dead|feeding)\b",text):
        return False
    return bool(re.search(r"\b(?:carcass|gore|bloodied|bloody flesh|exposed organs|dead animal|torn flesh)\b",text) or
                re.search(r"\b(?:lion|tiger|leopard|predator|hyena|carnivore|shark)\b.{0,100}\b(?:feeds? on|feeding on|eats?|eating|devours?|devouring)\b.{0,100}\b(?:zebra|prey|animal|carcass|body|flesh|deer|antelope)\b",text))

def zero_frame_match(report):
    return (report.get("state")=="observed" and report.get("matching_frames")==0
            and report.get("sampled_frames",0)>=3)


def explicit_visual_disagreement(topic,subject,match,review):
    """Measured multi-model disagreement applies even without a topic profile."""
    from topic_footage import subject_terms,words,STOP
    from question_grounding import animal_subjects
    from hybrid_subject_guard import profile_for,caption_state
    second=(match.get("crop_subject_proof") or {}).get("siglip_shadow_review",{})
    theme=match.get("theme_review") or {}
    if not (zero_frame_match(second) or zero_frame_match(theme)):
        return False
    wanted=subject_terms(subject)-STOP-{"main","visible","close","view","shot","video","footage","scene","group","swarm","male","female","wildlife","animal","nature"}
    animals=animal_subjects(topic)
    if len(animals)==1:
        wanted=subject_terms(next(iter(animals)))
    profile=profile_for(topic,opening=False,theme_only=True)
    observed=[str(row.get("caption","")) for row in review.get("models",{}).values()
              if row.get("state")=="observed" and str(row.get("caption","")).strip()]
    if not observed or not wanted:
        return False
    negatives=0
    for caption in observed:
        verdict=caption_state(profile,caption) if profile else "uncertain"
        if verdict=="corroborated" or (verdict!="contradicted" and wanted & words(caption)):
            return False
        negatives+=1
    return negatives>=2 or (negatives>=1 and zero_frame_match(second) and zero_frame_match(theme))


def named_subject_conflict(topic, review):
    """Explicit visual descriptions can expose false-positive embedding matches.
    Missing/uncertain descriptions or a lone generic low score are not vetoes.
    """
    import re
    from question_grounding import animal_subjects
    from topic_footage import words
    animals=animal_subjects(topic)
    if len(animals)!=1:
        return ""
    animal=next(iter(animals))
    captions=[str(r.get("caption","")) for r in review.get("models",{}).values()
              if r.get("state")=="observed" and str(r.get("caption","")).strip()]
    if not captions:
        return ""
    # A clear lookalike identification is an unresolved species conflict, not
    # proof that the other frame model is right. Try another ranked candidate.
    def close_alternative(caption):
        return animal=="seal" and bool(re.search(r"\b(?:sea[ -]?lions?|fur seals?|walrus(?:es)?)\b", caption, re.I))
    positive=[c for c in captions if animal in words(c) and not close_alternative(c)]
    # A generic positive label cannot resolve a specific lookalike identification.
    # Defer to another candidate rather than turn a disagreement into approval.
    if any(close_alternative(c) for c in captions):
        return "unresolved_measured_visual_conflict"
    if positive:
        return ""
    negatives=0
    human={"person","people","human","crowd","man","woman","men","women"}
    from hybrid_subject_guard import broad_animal_labels
    broad=broad_animal_labels(animal)
    for caption in captions:
        terms=words(caption)
        if (animal_subjects(caption)-animals-broad) or terms & human:
            negatives+=1
    return "two_caption_models_explicit_conflict" if negatives>=2 else ""


def stable_visual_evidence(topic, subject, match, review):
    """Fixed production gate. A missing model is not a positive observation.
    The existing CLIP crop, motion and license gates are still mandatory.
    A positive independent frame result can carry a clip without captions,
    but a measured zero-frame contradiction needs actual caption support.
    """
    from hybrid_subject_guard import profile_for, caption_state
    from question_grounding import animal_subjects
    from topic_footage import subject_terms, words, STOP
    second=(match.get("crop_subject_proof") or {}).get("siglip_shadow_review",{})
    theme=match.get("theme_review") or {}
    positives=sum(r.get("state")=="observed" and r.get("agrees") is True
                  and r.get("sampled_frames",0)>=3 for r in (second,theme))
    zeros=sum(zero_frame_match(r) for r in (second,theme))
    profile=profile_for(topic,opening=False,theme_only=True)
    animals=animal_subjects(topic)
    wanted=subject_terms(next(iter(animals)) if len(animals)==1 else subject)-STOP
    wanted-= {"main","visible","close","view","shot","video","footage","scene","group","swarm","male","female","wildlife","animal","nature"}
    supported=[]
    for key,row in review.get("models",{}).items():
        if row.get("state")!="observed":
            continue
        caption=str(row.get("caption",""))
        verdict=caption_state(profile,caption) if profile else "uncertain"
        if verdict=="corroborated" or (verdict!="contradicted" and wanted & words(caption)):
            supported.append(key)
    conflict=named_subject_conflict(topic,review)
    if conflict:
        reason=conflict
    elif profile and profile.get("strict_caption") and not any(
            row.get("state")=="observed" and caption_state(profile,str(row.get("caption","")))=="corroborated"
            for row in review.get("models",{}).values()):
        reason=("specific_subject_review_unavailable" if any(
            row.get("state") in {"budget_exhausted","unavailable","incomplete_caption"}
            for row in review.get("models",{}).values()) else "missing_specific_subject_caption")
    elif profile and profile.get("strict_caption") and any(
            row.get("state")=="observed" and caption_state(profile,str(row.get("caption","")))=="contradicted"
            for row in review.get("models",{}).values()):
        reason="specific_subject_caption_conflict"
    elif explicit_visual_disagreement(topic,subject,match,review) or zeros==2:
        reason="contradicted_independent_visual_evidence"
    elif not positives:
        reason="missing_positive_independent_frame_evidence"
    elif zeros and not supported:
        reason="unresolved_measured_visual_conflict"
    else:
        reason=""
    return {"state":"rejected" if reason else "passed","reason":reason,
            "positive_frame_checks":positives,"zero_frame_checks":zeros,
            "supporting_caption_models":supported,
            "policy":"stable_visual_evidence_v1"}


def reject_secondary(topic, match):
    from question_grounding import animal_subjects
    second=(match.get("crop_subject_proof") or {}).get("siglip_shadow_review",{})
    return (len(animal_subjects(topic))==1 and second.get("state")=="observed"
            and second.get("matching_frames")==0 and second.get("sampled_frames",0)>=3)

def camera_origin_review(frames,subject,primary_score,secondary_score=None):
    """Compare actual samples against camera footage and explicit CGI/graphics.
    Two independent negative comparisons are required; unknown is not proof.
    """
    prompts=[f"A real camera video of {subject} in a physical real-world scene.",
             f"Real live action documentary footage showing {subject}.",
             f"A computer-generated 3D animated rendering of {subject}.",
             f"A digitally designed motion graphic, flag collage, cartoon or animated illustration of {subject}."]
    def negatives(rows,margin):
        return sum(max(row[2:])-max(row[:2])>=margin for row in rows
                   if len(row)==4)
    try:
        rows=primary_score(frames,prompts)
        primary=negatives(rows,.015)
        if primary<2:
            return {"state":"no_explicit_conflict","primary_negative_frames":primary}
        if secondary_score is None:
            from siglip_review import score as secondary_score
        independent=negatives(secondary_score(frames,prompts),.5)
        return {"state":"contradicted" if independent>=2 else "uncertain",
                "primary_negative_frames":primary,"secondary_negative_frames":independent}
    except Exception as exc:
        return {"state":"unavailable","error_type":type(exc).__name__}

def review_shortlisted(topic,spec,path,seconds,match,*,opening=False,frames=None,matcher=None):
    from opening_impact import _first_frames
    from hybrid_subject_guard import profile_for, caption_state, apply_caption_votes
    from question_grounding import animal_subjects
    from object_framing import review_visibility
    from visual_language_review import observe
    times=(.15,max(.2,seconds*.45),max(.3,seconds*.85))
    if frames is None:
        frames=_first_frames(Path(path),focus=float(match.get("crop_focus_x",.5)),seconds=times)
    if len(frames)!=3:
        return {"state":"rejected","reason":"finalist_frame_decode_failed"}
    if matcher is not None and os.getenv("PURFFLE_STABLE_QUALITY")=="1":
        origin=camera_origin_review(frames,spec.object,matcher._similarities)
        match["camera_origin_review"]=origin
        if origin["state"]=="contradicted":
            return {"state":"rejected","reason":"synthetic_or_graphic_actual_frames","camera_origin_review":origin}
    visibility=review_visibility(frames,spec.object)
    from theme_delivery import enabled as theme_delivery
    if len(animal_subjects(topic))==1 and visibility.get("state")=="tiny" and not theme_delivery():
        return {"state":"rejected","reason":"theme_subject_too_small_on_actual_crop","visibility":visibility}
    profile=profile_for(topic,opening=False,theme_only=True)
    if os.getenv("PURFFLE_V9_PILOT")=="1":
        from autonomous_visual_focus import family
        if family(topic) in {"blue_iceberg","pink_sand"}:
            from hybrid_subject_guard import contrast_review
            from media_validation import SceneMatcher
            try:
                # Match the mandatory final output feature check on the
                # source crop, before scarce pool capacity is assigned.
                proof=contrast_review(profile,frames,(matcher or SceneMatcher())._similarities)
            except Exception:
                return {"state":"rejected","reason":"v9_specific_feature_check_unavailable"}
            match["v9_feature_proof"]=proof
            if proof["state"]!="corroborated":
                return {"state":"rejected","reason":"v9_specific_feature_not_confirmed","evidence":proof}
    from event_theme_review import observe_theme
    theme_spec={"positive":" ".join(profile["positive"]),"negatives":profile["negative"]} if profile else None
    theme=observe_theme(frames,topic,spec.object,theme_spec,shortlisted=True)
    match["theme_review"]=theme
    theme_conflict=(theme.get("state")=="observed" and theme.get("matching_frames")==0
                    and theme.get("sampled_frames",0)>=3)
    guard=match.get("hybrid_subject_guard") or {}
    second=(match.get("crop_subject_proof") or {}).get("siglip_shadow_review",{})
    positive=(lambda text:caption_state(profile,text)=="corroborated") if profile else None
    strong=(guard.get("state")=="corroborated" and second.get("agrees") is True
            and visibility.get("state")!="tiny")
    if not profile:
        from topic_footage import words
        terms=words(spec.object)
        positive=lambda text: bool(terms) and terms <= words(text)
        strong=second.get("agrees") is True
    # Generic seal captions have confused true seals and sea lions in
    # production. Require the detailed independent model for this known
    # lookalike case, even when the cheaper classifiers agree.
    specific_seal_check=animal_subjects(topic)=={"seal"}
    consensus=strong and theme.get("state")=="observed" and theme.get("agrees") is True
    metadata=(match.get("suitability") or {}).get("reasons",{}).get("metadata",{})
    # The same two image embeddings can agree on a misleading lookalike.
    # Require direct textual corroboration of an unlabeled subject before
    # accepting it. Metadata is never enough on its own.
    # Archive descriptions may list consequences of a different filmed
    # event. A mention alone must not bypass actual-frame caption review.
    unlabeled=bool(metadata.get("missing_terms")) or metadata.get("source_title_subject_match") is False
    strict_caption=bool(profile and profile.get("strict_caption"))
    crop=match.get("crop_subject_proof") or {}
    # Only genuinely corroborated, clearly visible subjects can take the
    # cheap path. An animal is not inherently harder than a machine; a
    # confusable subject or uncertain detector still gets caption review.
    clear_animal=bool(profile and guard.get("supporting_frames",0)>=3
                      and not guard.get("contradicting_frames",0))
    clear_pixels=(visibility.get("state")=="visible" and visibility.get("detected_frames",0)>=2
                  and crop.get("verified") is True and crop.get("matching_frames",0)>=3
                  and second.get("matching_frames",0)>=3 and theme.get("matching_frames",0)>=3)
    if (consensus and clear_pixels and not unlabeled and not strict_caption and not specific_seal_check
            and (not animal_subjects(topic) or clear_animal)
            and os.getenv("PURFFLE_STABLE_QUALITY")=="1"):
        review={"state":"not_needed_independent_frame_consensus","models":{}}
    else:
        review=observe(frames,spec.object,spec.visual_search_query,
            positive_caption=positive if (strong or strict_caption) and not theme_conflict else None,
            shortlisted=True,force_qwen=theme_conflict or specific_seal_check or (opening and not consensus))
    match["visual_language_review"]=review
    from v916_quality import enabled as v916_enabled, visibility_issue, animal_context_conflict
    if v916_enabled():
        reason=visibility_issue(topic,visibility,review)
        if not reason:
            reason=next((failure for row in review.get("models",{}).values()
                         if row.get("state")=="observed" and (failure:=animal_context_conflict(topic,row.get("caption")))),"")
        if reason:
            return {"state":"rejected","reason":reason,"visibility":visibility,"models":review.get("models",{})}
    from scene_relevance import non_scene_metadata
    from hybrid_visual import synthetic_metadata
    for model,row in review.get("models",{}).items():
        if row.get("state")=="observed" and synthetic_metadata(row.get("caption","")):
            return {"state":"rejected","reason":"synthetic_or_graphic_caption","model":model,"visibility":visibility}
        if row.get("state")=="observed" and non_scene_metadata(topic,row.get("caption","")):
            return {"state":"rejected","reason":"non_subject_editorial_caption","model":model,"visibility":visibility}
        if row.get("state")=="observed" and graphic_wildlife_caption(topic,row.get("caption","")):
            return {"state":"rejected","reason":"graphic_or_predation_caption",
                    "model":model,"visibility":visibility}
    from autonomous_visual_focus import explicit_conflict
    from autonomous_shorts import enabled as autonomous_enabled
    if autonomous_enabled() and explicit_conflict(topic,[row.get("caption","") for row in review.get("models",{}).values() if row.get("state")=="observed"]):
        return {"state":"rejected","reason":"explicit_wrong_topic_subject","visibility":visibility,"models":review.get("models",{})}
    if explicit_visual_disagreement(topic,spec.object,match,review):
        return {"state":"rejected","reason":"independent_frames_and_caption_subject_disagreement",
                "visibility":visibility,"models":review.get("models",{})}
    if profile:
        guard=apply_caption_votes(profile,guard,review)
        match["hybrid_subject_guard"]=guard
        if guard.get("state")=="contradicted":
            return {"state":"rejected","reason":"two_caption_models_explicit_conflict",
                    "visibility":visibility,"caption_votes":guard.get("caption_votes",{})}
        if (guard.get("reason")=="single_caption_conflict" and
            (theme_conflict or (second.get("state")=="observed" and second.get("agrees") is False))):
            return {"state":"rejected","reason":"caption_and_siglip_subject_conflict",
                    "visibility":visibility,"caption_votes":guard.get("caption_votes",{})}
    if os.getenv("PURFFLE_STABLE_QUALITY")=="1":
        if specific_seal_check:
            from topic_footage import words
            detailed=review.get("models",{}).get("qwen",{})
            if detailed.get("state")=="observed" and re.search(r"\b(?:sea[ -]?lions?|fur seals?|walrus(?:es)?)\b",str(detailed.get("caption","")),re.I):
                return {"state":"rejected","reason":"seal_explicit_lookalike","visibility":visibility}
            if detailed.get("state")!="observed" or "seal" not in words(detailed.get("caption","")):
                return {"state":"rejected","reason":"seal_identity_review_unavailable" if detailed.get("state")!="observed" else "seal_identity_not_independently_confirmed","visibility":visibility}
        evidence=stable_visual_evidence(topic,spec.object,match,review)
        if evidence["state"]=="passed" and unlabeled:
            from scene_relevance import metadata_evidence
            captions=[str(row.get("caption","")) for row in review.get("models",{}).values()
                      if row.get("state")=="observed"]
            if not any((profile and caption_state(profile,caption)=="corroborated") or
                       metadata_evidence({"object":spec.object},caption)["score"]==1.
                       for caption in captions):
                evidence.update(state="rejected",reason="missing_subject_corroboration_for_unlabeled_source" if captions else "visual_review_unavailable")
        from theme_delivery import advisory_evidence
        evidence=advisory_evidence(evidence,match,unlabeled=unlabeled)
        match["stable_visual_evidence"]=evidence
        if evidence["state"]!="passed":
            return {"state":"rejected","reason":evidence["reason"],"evidence":evidence,"visibility":visibility}
    return {"state":"reviewed","visibility":visibility,"theme_review":theme,"sample_times":list(times),
            "caption_votes":guard.get("caption_votes",{}),"models":review.get("models",{}),
            "scope":"sampled real portrait frames, not a continuous authenticity certificate"}

def audit_rendered(video,topic,footage,*,matcher=None,frame_reader=None,secondary=None):
    """Sample actual output shots. Only joint explicit contradiction blocks
    publication; ambiguity is reported instead of inventing certainty."""
    from opening_impact import _first_frames
    from media_validation import SceneMatcher
    from hybrid_subject_guard import profile_for, contrast_review
    from siglip_review import observe
    matcher=matcher if matcher is not None else SceneMatcher()
    frame_reader=frame_reader or _first_frames
    secondary=secondary or observe
    rows=[]
    scenes=footage.get("scenes",[])
    timeline=footage.get("visual_timeline",[])
    if not scenes or len(scenes)!=len(timeline):
        return {"state":"rejected","shots":[],"reason":"rendered_shot_report_count_mismatch"}
    stable=os.getenv("PURFFLE_STABLE_QUALITY")=="1"
    for scene, timing in zip(scenes,timeline):
        start=float(timing["start"]); duration=float(timing["duration"])
        times=tuple(start+duration*f for f in (.15,.5,.85))
        subject=scene["plan"]["object"]
        shot_topic=scene.get("countdown_subject_topic",topic) if footage.get("format")=="wildlife_countdown" else topic
        row={"index":scene["index"],"subject":subject,"sample_times":list(times)}
        from v916_quality import enabled as v916_enabled, prior_visual_issue
        if v916_enabled():
            reason=prior_visual_issue(shot_topic,scene)
            if reason:
                row.update(state="rejected",reason=reason)
                rows.append(row)
                continue
        try:
            frames=frame_reader(video,seconds=times)
            if len(frames)!=3:
                raise ValueError("rendered sample decode failed")
        except Exception as exc:
            row.update(state="rejected" if stable else "unavailable",error_type=type(exc).__name__,reason="rendered_frame_decode_failed")
            rows.append(row)
            continue
        try:
            profile=profile_for(shot_topic,opening=False,theme_only=True)
            from hybrid_subject_guard import PROFILES
            semantic_subject="colorful autumn foliage" if profile is PROFILES["autumn_leaf_color"] else subject
            sig=secondary(frames,semantic_subject,semantic_subject)
            if profile:
                primary=contrast_review(profile,frames,matcher._similarities)
            else:
                captions=[f"A real video frame of {subject}.",
                          "An unrelated empty scene without the requested subject.",
                          "A cartoon or artificial illustration.",
                          "A title card, slide, logo or press conference with a speaker at a podium."]
                scores=matcher._similarities(frames,captions)
                negative=sum(max(s[1:])-s[0]>=.015 for s in scores)
                positive=sum(s[0]-max(s[1:])>=.004 for s in scores)
                primary={"state":"contradicted" if negative>=2 else "corroborated" if positive>=2 else "uncertain"}
            if os.getenv("PURFFLE_V9_PILOT")=="1":
                from autonomous_visual_focus import family
                if family(shot_topic) in {"blue_iceberg","pink_sand"} and primary["state"]!="corroborated":
                    row.update(state="rejected",reason="v9_specific_feature_not_confirmed",primary=primary,secondary=sig)
                    rows.append(row)
                    continue
            origin=camera_origin_review(frames,subject,matcher._similarities) if stable else {"state":"disabled"}
            row["camera_origin_review"]=origin
            prior=scene.get("match") or {}
            from scene_relevance import non_scene_metadata
            from hybrid_subject_guard import explicit_subject_metadata_conflict
            prior_captions=(prior.get("visual_language_review") or {}).get("models",{})
            editorial_conflict=non_scene_metadata(shot_topic,scene.get("source_title") or scene.get("metadata_text","")) or any(
                v.get("state")=="observed" and non_scene_metadata(shot_topic,v.get("caption","")) for v in prior_captions.values())
            prior_conflict=(editorial_conflict or explicit_subject_metadata_conflict(shot_topic,scene.get("source_title") or scene.get("metadata_text",""))
                            or explicit_visual_disagreement(shot_topic,subject,prior,prior.get("visual_language_review") or {}))
            if profile and profile.get("strict_caption"):
                from hybrid_subject_guard import caption_state
                prior_conflict=prior_conflict or not any(
                    v.get("state")=="observed" and caption_state(profile,v.get("caption",""))=="corroborated"
                    for v in prior_captions.values()) or primary["state"]!="corroborated"
            conflict=origin["state"]=="contradicted" or prior_conflict or (primary["state"]=="contradicted" and sig.get("state")=="observed"
                      and sig.get("matching_frames")==0 and sig.get("sampled_frames",0)>=3)
            if stable:
                from theme_delivery import enabled as theme_delivery
                prior_quality=prior.get("stable_visual_evidence") or {}
                # Final output cannot pass on a missing candidate review or on
                # two non-positive final checks. One positive actual check may
                # carry an uncertain second check; explicit joint conflicts fail.
                conflict=conflict or prior_quality.get("state")!="passed" or ((not theme_delivery() or os.getenv("PURFFLE_V9_PILOT")=="1") and not (
                    primary["state"]=="corroborated" or (sig.get("state")=="observed" and sig.get("agrees") is True)))
            row.update(state="rejected" if conflict else "corroborated" if primary["state"]=="corroborated" and sig.get("agrees") is True else "uncertain",
                       primary=primary,secondary=sig)
            if conflict:
                row["reason"]=("camera_origin_conflict" if origin["state"]=="contradicted" else
                    "prior_subject_conflict" if prior_conflict else
                    "joint_rendered_subject_conflict" if primary["state"]=="contradicted" and sig.get("matching_frames")==0 else
                    "missing_positive_stable_render_evidence")
        except Exception as exc:
            from theme_delivery import enabled as theme_delivery
            row.update(state="rejected" if stable and (not theme_delivery() or os.getenv("PURFFLE_V9_PILOT")=="1") else "unavailable",error_type=type(exc).__name__,reason="rendered_visual_check_failed")
        rows.append(row)
    state=("rejected" if any(r["state"]=="rejected" for r in rows) else
           "corroborated" if rows and all(r["state"]=="corroborated" for r in rows) else "reviewed_with_uncertainty")
    return {"state":state,"shots":rows,"scope":"three actual MP4 frames per shot, not continuous human review"}
