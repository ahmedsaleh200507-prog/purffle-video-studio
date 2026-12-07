"""Opt-in manual Shorts theme delivery. Preferences never certify facts."""
import os

def enabled():
    return os.getenv("PURFFLE_THEME_DELIVERY")=="1"

def advisory_evidence(evidence,match,*,unlabeled=False):
    """Keep actual crop proof and explicit conflicts mandatory.
    Missing optional votes cannot override positive real-frame evidence.
    """
    if not enabled() or evidence.get("state")!="rejected":
        return evidence
    crop=match.get("crop_subject_proof") or {}
    if crop.get("verified") is not True or crop.get("matching_frames",0)<2:
        return evidence
    # A missing metadata label or caption is not a negative visual result.
    # In autonomous recovery, two independent positive frame checks plus
    # positive crop proof can corroborate an otherwise unlabeled clip.
    # Never override explicit species, safety or subject contradictions.
    from autonomous_shorts import enabled as autonomous_enabled
    if evidence.get("zero_frame_checks",0):
        return evidence
    if unlabeled:
        if (autonomous_enabled() and evidence.get("positive_frame_checks",0)>=2
                and crop.get("matching_frames",0)>=3
                and evidence.get("reason") in {
                    "missing_subject_corroboration_for_unlabeled_source",
                    "visual_review_unavailable"}):
            return {**evidence,"state":"passed","reason":"",
                    "policy":"two_independent_frame_checks_without_metadata_label",
                    "advisory_reason":evidence["reason"],"independent_review_complete":False}
        return evidence
    if evidence.get("reason") not in {"missing_positive_independent_frame_evidence","specific_subject_review_unavailable","visual_review_unavailable"}:
        return evidence
    return {**evidence,"state":"passed","reason":"","policy":"verified_primary_theme_advisory_optional_votes",
            "advisory_reason":evidence["reason"],"independent_review_complete":False}

def comparative_theme(rows,positive_count=2,*,allow_one=False):
    """No absolute cosine floor: retain relative subject support and reject
    explicit competing subjects. Scores remain uncalibrated ranking evidence."""
    import math
    if not rows or any(len(r)<=positive_count or not all(math.isfinite(float(x)) for x in r) for r in rows):
        raise ValueError("invalid real-frame theme scores")
    margins=[max(r[:positive_count])-max(r[positive_count:]) for r in rows]
    supporting=sum(m>0 for m in margins)
    contradicted=sum(m<=-.015 for m in margins)
    majority=len(rows)//2+1
    return {"accepted":contradicted<majority and supporting>=(1 if allow_one else majority),
            "supporting_frames":supporting,"contradicting_frames":contradicted,
            "margins":[round(m,5) for m in margins]}
