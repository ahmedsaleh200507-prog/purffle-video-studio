"""Local landscape B-roll hygiene and editorial ordering.

Checks the actual centered crop, not just stock tags. OCR and semantic
contrast are imperfect detectors, not a guarantee of invisible watermarks.
No source logo is removed or hidden; reject contaminated clips instead.
"""
import csv
import io
import os
import re
import subprocess
from collections import Counter

def enabled():
    return os.getenv("PURFFLE_LONG_CLEAN_BROLL")=="1"

def metadata_rejection(text):
    return bool(re.search(r"\b(?:interview|webinar|press conference|news report|news broadcast|talking head|television broadcast|tv news|video lecture|presentation slides|news anchor|talk show|documentary trailer|film trailer|movie clip|music video|screen recording|subtitled|watermarked|lower third|video montage)\b",str(text),re.I))

def border_bands(frame):
    import numpy as np
    a=np.asarray(frame.convert("RGB").resize((320,180)),dtype=float)
    dark=(a.max(axis=2)<=22)
    def count(rows):
        n=0
        for row in rows:
            if row.mean()<.985:
                break
            n+=1
        return n
    top,bottom=count(dark),count(dark[::-1])
    left,right=count(dark.T),count(dark.T[::-1])
    # Require paired, nearly equal flat bars with a visibly nonblack interior.
    # Dark night eruptions are not in themselves a letterbox.
    middle=a[36:144,64:256]
    if middle.mean()<25:
        return False
    return ((min(top,bottom)>=5 and abs(top-bottom)<=4 and max(top,bottom)<40)
            or (min(left,right)>=8 and abs(left-right)<=6 and max(left,right)<75))

def ocr_tokens(tsv):
    found=[]
    for row in csv.DictReader(io.StringIO(tsv),delimiter="\t"):
        try:
            text=re.sub(r"[^A-Za-z0-9À-ž]","",row.get("text") or "")
            confidence=float(row["conf"])
            if confidence>=60 and len(text)>=3 and any(c.isalpha() for c in text):
                found.append(text.casefold())
        except (ValueError,TypeError,KeyError):
            continue
    return found

def visible_text(frame):
    image=io.BytesIO()
    frame.save(image,format="PNG")
    result=subprocess.run(["tesseract","stdin","stdout","-l","eng","--psm","11","tsv"],
                          input=image.getvalue(),capture_output=True,timeout=18)
    if result.returncode:
        raise RuntimeError("local text detector unavailable")
    return ocr_tokens(result.stdout.decode("utf-8","replace"))

def text_contaminated(samples):
    # A stable word across frames (branding), or several high-confidence
    # words in one frame (subtitle/news graphic). One isolated OCR hallucination
    # isn't enough. This applies to clean B-roll, not the video's own SRT.
    counts=Counter(word for words in samples for word in set(words))
    return any(n>=2 for n in counts.values()) or any(len(words)>=3 for words in samples)

def signature(frames):
    from PIL import Image
    return [f.convert("RGB").resize((16,9),Image.Resampling.BILINEAR).tobytes().hex() for f in frames]

def composition_distance(a,b):
    def distance(x,y):
        x,y=bytes.fromhex(x),bytes.fromhex(y)
        return sum(abs(p-q) for p,q in zip(x,y))/(255*len(x)) if len(x)==len(y)==432 else 1.
    if not a or not b:
        return 1.
    return max(sum(min(distance(x,y) for y in b) for x in a)/len(a),
               sum(min(distance(y,x) for x in a) for y in b)/len(b))

def near_duplicate(current,previous):
    return bool(len(current)>=3 and any(len(p)>=3 and composition_distance(current,p)<=.035 for p in previous))

def semantic_result(rows):
    # First two prompts: real footage / subject. Next four: contaminants.
    # Only repeated confident negative contrast is a rejection, not a
    # one-frame weak score. Remaining prompts are editorial preferences.
    bad=sum(max(row[2:6])>=max(row[:2])+.025 for row in rows)
    return {"contaminated":bad>=2,"negative_frames":bad,
            "opening_score":round(max(rows[0][6:8])-rows[0][8],5),
            "action_score":round(sum(max(r[6:8])-r[8] for r in rows)/len(rows),5)}

def inspect(path,seconds,subject,matcher=None,frame_reader=None,ocr=None):
    from PIL import ImageOps
    from media_validation import _frame,SceneMatcher
    reader=frame_reader or _frame
    read_text=ocr or visible_text
    times=[max(0,min(seconds-.12,t)) for t in (.15,seconds*.25,seconds*.50,seconds*.78,seconds-.18)]
    frames=[ImageOps.fit(reader(path,t,960,preserve_aspect=True),(960,540)) for t in times]
    if sum(border_bands(f) for f in frames)>=2:
        raise ValueError("long_broll_letterbox_or_pillarbox")
    text=[read_text(f) for f in frames]
    if text_contaminated(text):
        raise ValueError("long_broll_visible_external_text")
    sample=[frames[i] for i in (0,2,4)]
    prompts=[f"Unobstructed real camera nature footage showing {subject}.",
             f"A real photograph of {subject}, full screen natural scenery.",
             "A television presenter or talking head speaking directly into the camera.",
             "A news broadcast with a presenter, channel graphics or lower third.",
             "A slide presentation, map infographic or screen recording with on-screen text.",
             "A movie frame with embedded subtitles or large visible logo.",
             f"A dramatic striking close-up of {subject} in action.",
             f"A powerful dynamic natural event involving {subject}.",
             f"A distant static wide view of {subject} in a quiet landscape."]
    rows=(matcher or SceneMatcher(threshold=.22))._similarities(sample,prompts)
    if len(rows)!=3 or any(len(r)!=len(prompts) for r in rows):
        raise RuntimeError("long_broll_semantic_screen_unavailable")
    result=semantic_result(rows)
    if result["contaminated"]:
        raise ValueError("long_broll_presenter_or_graphics")
    return {"state":"passed","sampled_frames":5,"ocr_tokens":[len(x) for x in text],
            "signature":signature(sample),**result}

def order_group(group,previous=None,opening=False):
    """Choose a gripping first take, then avoid adjacent similar compositions."""
    remaining=list(group)
    ordered=[]
    while remaining:
        def score(item):
            review=item[2].get("clean_broll",{})
            sig=review.get("signature",[])
            last=previous[2].get("clean_broll",{}).get("signature",[]) if previous else []
            diversity=composition_distance(sig,last) if sig and last else .5
            return (float(review.get("opening_score",0)) if opening and not ordered
                    else .4*diversity+.2*float(review.get("action_score",0)))
        item=max(remaining,key=score)
        remaining.remove(item)
        ordered.append(item)
        previous=item
    return ordered
