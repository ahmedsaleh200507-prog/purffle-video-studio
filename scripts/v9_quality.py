"""Bounded V9 pilot policy. No synthetic footage or relaxed factual gates."""
import io
import re
import subprocess

def compact_model_order(role, excluded=()):
    # Pinned existing weights; preference is a CPU trial, not a quality ranking.
    orders={
        "writer": ("quality","gemma4e4b","qwen35"),
        "documentary_writer": ("fast","quality","gemma4e4b"),
        "fact_reviewer": ("gemma4e4b","qwen35","quality","fast"),
        "creative_reviewer": ("qwen35","gemma4e4b","quality"),
    }
    blocked=set(excluded)
    return [t for t in orders.get(role,("fast","gemma4e4b","quality","qwen35"))
            if "local:"+t not in blocked and "local-qwen" not in blocked]

def motion_filter(freeze=False):
    return "blackdetect=d=0.18:pix_th=0.05:pic_th=0.90"+(",freezedetect=n=-50dB:d=1.5" if freeze else "")

def motion_problem(stderr):
    if re.search(r"black_start:",stderr):
        return "black_interval"
    if re.search(r"freeze_start:",stderr):
        return "frozen_interval"
    return ""

def inspect_portrait_text(path,seconds,focus):
    from PIL import Image
    from portrait_layout import focus_filter
    from media_validation import remaining_media_time,ValidationError
    from long_visual_quality import visible_text,text_contaminated,border_bands
    samples=[]
    try:
        for t in (.15,seconds*.5,max(.15,seconds-.18)):
            p=subprocess.run(["ffmpeg","-hide_banner","-nostdin","-v","error","-threads","2",
                "-ss",str(t),"-i",str(path),"-vf",focus_filter(540,960,focus),
                "-frames:v","1","-f","image2pipe","-vcodec","png","-"],capture_output=True,
                timeout=remaining_media_time(10),check=True)
            samples.append(visible_text(Image.open(io.BytesIO(p.stdout)).convert("RGB")))
    except (OSError,ValueError,subprocess.SubprocessError,RuntimeError) as exc:
        raise ValidationError("v9_source_ocr_unavailable") from exc
    if text_contaminated(samples):
        raise ValidationError("v9_source_external_text_or_logo")
    return {"state":"passed","sampled_frames":3}

def varied_allocation(caps,total):
    # Keep every selected shot moving and within its verified interval.
    # A bounded weighted water-fill changes cut rhythm without reusing footage.
    caps=list(map(float,caps)); total=float(total)
    if not caps or min(caps)<=0 or sum(caps)<total+.05:
        return None
    base=min(2.4,total/len(caps))
    allocation=[min(base,c) for c in caps]
    remaining=total-sum(allocation)
    weights=(.7,1.25,.9,1.15)
    active={i for i,c in enumerate(caps) if c-allocation[i]>1e-8}
    while remaining>1e-7 and active:
        denom=sum(weights[i%4] for i in active)
        shares={i:remaining*weights[i%4]/denom for i in active}
        used=0.
        for i in sorted(active):
            take=min(caps[i]-allocation[i],shares[i])
            allocation[i]+=take; used+=take
        remaining-=used
        active={i for i in active if caps[i]-allocation[i]>1e-8}
        if used<1e-9:
            break
    return allocation if abs(sum(allocation)-total)<1e-5 else None

def compact_output_budget(schema,max_tokens):
    fields=set((schema or {}).get("properties",{}))
    limits={frozenset(("title","blocks")):640,
            frozenset(("supported","answers_question","reason")):300,
            frozenset(("blocks",)):400,
            frozenset(("scores","feedback")):450}
    return min(max_tokens,limits.get(frozenset(fields),max_tokens))

def known_mechanism_issue(topic,lines):
    """Regression guard, not a script or a substitute for source review.
    https://www.usgs.gov/faqs/why-glacier-ice-blue
    https://nsidc.org/learn/parts-cryosphere/glaciers/glacier-quick-facts
    """
    from autonomous_visual_focus import family
    if family(topic)!="blue_iceberg":
        return ""
    text=" ".join(lines).casefold()
    # The previously approved answer claimed bending creates blue light.
    # Require the actual preferential absorption mechanism in ordinary words.
    if re.search(r"\b(?:bend\w*|refract\w*|brech\w*)\b",text):
        return "Explain selective absorption, not bending/refraction as the cause of the blue color."
    red=bool(re.search(r"\b(?:red|rot\w*)\b",text))
    absorption=bool(re.search(r"\b(?:absorb\w*|soak\w*|swallow\w*|filter\w*|takes? in|absorbier\w*|schluck\w*|aufnehm\w*)\b",text))
    if not (red and absorption):
        return "Explain the supported main cause in simple words: ice preferentially absorbs red light; fewer bubbles can contribute."
    return ""

def retained_indices(count,rejected):
    # Reports are one-based; never delete all clips just because an unknown
    # or malformed index was received.
    drop={i-1 for i in rejected if type(i) is int and 1<=i<=count}
    return [i for i in range(count) if i not in drop]

def optical_source_excerpt(rows):
    """Select literal complete paragraphs supporting the color mechanism."""
    rows=[" ".join(str(row).split()) for row in rows]
    selected=[]
    for row in rows:
        t=row.casefold()
        if ("ice" in t and "red" in t and "absorb" in t and
                ("blue" in t or "light" in t)):
            selected.append(row)
    if not selected:
        return ""
    # Include adjacent context only where it directly discusses ice bubbles.
    for row in rows:
        t=row.casefold()
        if row not in selected and "ice" in t and "bubbl" in t and "light" in t:
            selected.append(row)
    return " ".join(dict.fromkeys(selected))[:3500]

def long_bank_sufficient(seconds,empty_rounds):
    # The 540s minimum is unchanged; 45s reserve remains mandatory.
    return seconds>=650 or (seconds>=585 and empty_rounds>=2)

def single_chapter_schema(field):
    props=({"narration":{"type":"string"}} if field=="chapters" else
           {"passed":{"type":"boolean"},"reason":{"type":"string"}})
    return {"type":"object","properties":props,"required":list(props),"additionalProperties":False}
