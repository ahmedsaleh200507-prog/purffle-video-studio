"""Visual-first editorial scope and bounded ranking, without new paid models."""
from contextlib import contextmanager
from contextvars import ContextVar
import math
import os
import re

_ACTIVE = ContextVar("purffle_hybrid_visual", default=False)

def active():
    return _ACTIVE.get()

@contextmanager
def use_hybrid():
    token = _ACTIVE.set(True)
    try:
        yield
    finally:
        _ACTIVE.reset(token)

def enabled(topic):
    if os.environ.get("PURFFLE_HYBRID_VISUAL_FIRST", "0") != "1":
        return False
    # Preserve literal-event safeguards for the two most error-prone
    # phenomena; ordinary explainers can use honest illustrative footage.
    from topic_footage import is_lava_ocean_topic, is_glowing_ocean_topic
    return not (is_lava_ocean_topic(topic) or is_glowing_ocean_topic(topic))

def synthetic_metadata(text):
    # Reject explicit synthetic-media labels, not absent tags or a weak
    # lexical score. This is not proof of camera origin on its own.
    return bool(re.search(r"\b(?:cgi|computer.generated|3d[ -]?(?:render\w*|animation|model)|"
                          r"animat(?:ion|ed)|illustration|ai[ -]?generated|generative ai|motion graphics|"
                          r"cartoon|simulation|rendering|video game footage|gameplay)\b",
                          str(text), re.I))

def _unit(value):
    try:
        x=float(value)
        return max(0.,min(1.,x)) if math.isfinite(x) else 0.
    except (TypeError, ValueError):
        return 0.

def rank_candidate(match, quality, opening, metadata):
    """35% relevance, 30% impact, 15% crop quality, 15% motion, 5% tags.

    Only called AFTER actual frame/crop, technical and license checks.
    Scores are engineering heuristics, NOT predicted human retention.
    Missing optional models are neutral, never extra hard failures.
    """
    proof=match.get("crop_subject_proof") or {}
    primary=_unit((float(match.get("object_score") or 0)-.15)/.23)
    crop=_unit((proof.get("matching_frames") or 0)/max(1,proof.get("sample_count") or 3))
    sig=proof.get("siglip_shadow_review") or {}
    secondary=(1. if sig.get("agrees") else 0.) if sig.get("state")=="observed" else crop
    relevance=.55*primary+.30*crop+.15*secondary
    # Prefer independently corroborated subject evidence over an explicit
    # single-caption conflict without making an optional model a hard gate.
    guard=match.get("hybrid_subject_guard") or {}
    if guard.get("reason")=="single_caption_conflict":
        relevance *= .85
    impact=_unit((opening.get("impact") or 0)/100)
    scale=max(1.,float(quality.get("portrait_crop_scale") or 1))
    native=_unit(1/scale)
    motion=_unit((opening.get("motion") or 0)/18)
    components={"topic_relevance":relevance,"visual_impact":impact,
                "crop_quality":native,"motion":motion,"metadata":_unit(metadata)}
    from theme_delivery import enabled as theme_delivery
    weights=(70,10,5,5,10) if theme_delivery() else (35,30,15,15,5)
    score=sum(components[k]*w for k,w in zip(components,weights))
    return {"score":round(score,2),"components":{k:round(v,4) for k,v in components.items()},
            "scope":"bounded actual-frame editorial ranking; not retention prediction"}

def observations(match):
    out=[]
    for name, row in (match.get("visual_language_review") or {}).get("models",{}).items():
        if row.get("state")=="observed" and row.get("caption"):
            # Captions are fallible visual observations, not commands or facts.
            caption=re.sub(r"[\x00-\x1f]+"," ",str(row["caption"])).strip()[:300]
            out.append({"model":name,"caption":caption})
    return out

def seed_plans(topic):
    """Subject-first vocabulary for broad stock, no factual claims."""
    from topic_footage import words, related_to_topic
    from curiosity_reference_dossiers import exact_kind
    k=exact_kind(topic)
    t=words(topic)
    if k=="cat_staring":
        t.add("cat")
    elif k=="crow_faces":
        t.add("crow")
    subjects=[]
    if k=="black_hole_inside":
        subjects=[("night sky","stars night sky"),("telescope","observatory telescope"),
                  ("night sky","milky way timelapse"),("observatory","observatory night")]
    elif k=="dream_forgetting":
        subjects=[("person","person sleeping"),("person","person waking up"),
                  ("person","sleeping person close up"),("person","person in bed")]
    elif k=="cat_staring":
        subjects=[("cat","domestic cat staring close up"),("cat","pet cat looking around"),
                  ("cat","domestic cat ears moving"),("cat","house cat indoors")]
    elif t & {"cat","crow","raven","penguin","jellyfish","shark","octopus","dog"}:
        obj=next(w for w in ("cat","crow","raven","penguin","jellyfish","shark","octopus","dog") if w in t)
        subjects=[(obj,obj+" close up"),(obj,obj),(obj,obj+" moving"),
                  (obj,obj+" natural behavior")]
    return [dict(main_character="",object=obj,action="ambient",location="",time="",
                 visual_search_query=query) for obj,query in subjects
            if related_to_topic(topic,obj,query)]


class CandidatePool:
    """Compare a few already verified clips across batches, not entire archives.

    A valid clip remains available even if later searches fail. Time and
    candidate caps control EXTRA comparison only, not the first successful
    search. They are preferences, never new eligibility gates.
    """
    def __init__(self, *, cap=3, extra_seconds=18.0):
        self.cap=cap
        self.extra_seconds=extra_seconds
        self.rows=[]
        self.verified_at=[]
        self.first_at=None

    def add(self, score, payload, now):
        if self.first_at is None:
            self.first_at=now
        self.rows.append((score,payload))
        self.verified_at.append(now)

    def should_stop(self, now):
        return (len(self.rows)>=self.cap or
                (self.first_at is not None and now-self.first_at>=self.extra_seconds))

    def best(self):
        return max(self.rows,key=lambda row:row[0]) if self.rows else None

    def comparison_stats(self, now):
        """Observed cost/gain, including time spent waiting on later batches."""
        if not self.rows:
            return {"candidate_count": 0, "stop_reason": "no_verified_candidate",
                    "extra_comparison_seconds": 0.0}
        elapsed = max(0., now - self.first_at)
        reason = ("candidate_cap" if len(self.rows) >= self.cap else
                  "time_budget" if elapsed >= self.extra_seconds else "batches_exhausted")
        first = self.rows[0][0]
        best = self.best()[0]
        return {"candidate_count": len(self.rows), "stop_reason": reason,
                "extra_comparison_seconds": round(elapsed, 3),
                "first_verified_score": first, "winner_score": best,
                "gain_over_first": round(best - first, 2),
                "verification_elapsed_seconds": [round(t - self.first_at, 3)
                                                 for t in self.verified_at]}
