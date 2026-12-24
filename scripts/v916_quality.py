"""V9.16 audience quality and observed visual regression guards.

The optional profile preserves real source review, licensed footage, measured
voice and the existing technical gates. It does not claim measured retention.
"""
import os
import re
from urllib.parse import unquote

def enabled():
    return os.getenv("PURFFLE_V916_QUALITY")=="1"

def audience_first_enabled():
    return enabled() and os.getenv("PURFFLE_V917_AUDIENCE")=="1"

# The generated source IDs are audit metadata, never spoken content.
_MARKER=re.compile(r"(?<![\w-])p\d+(?![\w-])",re.I)
_GROUP=re.compile(r"[\[(]\s*p\d+(?:\s*[,;\s]\s*p\d+)*\s*[\])]",re.I)

def contains_source_marker(text):
    return bool(_MARKER.search(str(text)))

def clean_source_markers(text,passage_ids):
    """Remove only known p-number citation tokens, never factual numbers."""
    allowed={str(x).casefold() for x in passage_ids}
    def group(match):
        ids=_MARKER.findall(match.group())
        return "" if ids and all(i.casefold() in allowed for i in ids) else match.group()
    s=_GROUP.sub(group,str(text))
    s=_MARKER.sub(lambda m:"" if m.group().casefold() in allowed else m.group(),s)
    s=re.sub(r"\s+([,.!?;:])",r"\1",s)
    return re.sub(r"\s+"," ",s).strip()

def clean_spoken_blocks(blocks,passes):
    result=[]
    for block in blocks:
        line=clean_source_markers(block["narration"],passes)
        if not line or contains_source_marker(line):
            raise ValueError("unresolved source-ID marker in spoken narration")
        result.append(dict(block,narration=line))
    return result

def assert_clean_speech(*texts):
    if any(contains_source_marker(t) for t in texts):
        raise ValueError("v916_source_id_leaked_into_spoken_text_or_captions")

WRITER_ADDENDUM=(
    " CRITICAL audience writing rules: Start in the first 5–9 words with a specific, striking truthful fact or contrast, not "
    "'Siehst du', 'Wusstest du', 'Have you ever wondered', 'Did you know', or a generic question. Privately try three different hooks. "
    "Do not tell the viewer 'Das ist kein Zufall', 'Stell dir vor', 'Kurz gesagt', 'Ein echter Trick', 'Alles klar?', or their English equivalents as a formula. "
    "Use idiomatic everyday German or English, short grammatical sentences, no literal translations or patronizing filler. "
    "Give the exact reason in the second sentence, then one concrete supported consequence. Make every sentence advance the story. "
    "End with an earned, specific insight rather than a generic summary, slogan or repeated hook. "
    "Never say a source ID, parenthetical citation, p13, bracket, stage direction, paper name or URL in title or narration. "
    "Put real passage IDs ONLY in each block's passages field. Keep the claim audit separate from speech. "
    "Never turn a contributing cause into the only cause or deny other possible causes just to create a contrast. "
    "Do not make up mechanisms, sensational facts or analogies that mislead. The question's specific causal answer matters."
)
REVIEW_ADDENDUM=(
    " Be skeptical about absolute denials, invented mechanisms, incorrect directional claims, and unsupported analogies. "
    "A fact about the subject is not enough if it misses the actual question. Accept accurate concise everyday explanation; "
    "reject misleading certainty, including a false assertion that a behaviour cannot have other causes."
)

def story_advisories(lines,language):
    if not lines:
        return {}
    first=str(lines[0]).strip()
    last=str(lines[-1]).strip()
    whole=" ".join(lines)
    issues={}
    if re.match(r"^(?:siehst du|schau mal|stell dir vor|wusstest du|hast du dich|did you know|have you ever|do you see|look at|imagine|you might think|du denkst)\b",first,re.I):
        issues["hook"]="Replace the generic setup with a topic-specific truthful contrast in the first 5–9 words."
    if re.search(r"\b(?:das ist kein zufall|kein zufall, sondern|alles klar\?|ganz einfach\b|weißt du\b|you know\b|that's no coincidence|it is no coincidence)\b",whole,re.I):
        issues["specificity"]="Remove canned conversational filler; spend those words on the exact answer."
    last_sentence=re.split(r"(?<=[.!?])\s+",last.strip())[-1]
    if re.search(r"\b(?:ein echter|ein perfektes?|ein natürlicher trick|perfekter überlebenstrick|alles klar\?|a true wonder|an amazing trick|a perfect tool|nature's trick)\b",last_sentence,re.I):
        issues["memorable_payoff"]="Replace the generic praise/recap with a specific supported consequence."
    if str(language).casefold().startswith("de"):
        if re.search(r"\b(?:preen.drüse|stressiert|ernährungsspiegelung|biologisches timing|faserklotz|disruptive färbung)\b",whole,re.I):
            issues["natural_spoken_language"]="Use idiomatic everyday German instead of literal translation or technical jargon."
        if any(len(s.split())>23 for s in re.split(r"[.!?]+",whole)):
            issues["spoken_rhythm"]="Split long German clauses into short natural spoken thoughts."
    return issues

def revision_feedback(style):
    scores=style.get("scores",{})
    weak=[k for k in ("hook","curiosity","surprising_true_fact","natural_spoken_language",
                        "complete_exact_answer","coherent_story","memorable_payoff")
          if type(scores.get(k)) is int and scores[k]<8]
    return (" Improve these weak dimensions: "+", ".join(weak)+". Rewrite the first line and final line substantially; preserve the verified causal answer. "
            if weak else " Make the spoken story more specific, original and memorable without altering its verified facts. ")

def factual_regression_issue(topic,lines):
    """Narrow observed regressions; real excerpt-based review still runs."""
    t=str(topic).casefold()
    s=" ".join(lines).casefold()
    if re.search(r"\b(?:dogs?|hund(?:e|en|es)?)\b",t) and re.search(r"pant|hechel",t):
        if re.search(r"\b(?:kein zeichen von stress|kein stress(?:zeichen)?|nicht (?:wegen|durch) stress|not a sign of stress|not (?:due to|because of) stress|never (?:a sign of )?stress)\b",s):
            return "Panting can also be associated with stress. Explain cooling without claiming panting cannot signal stress."
    if re.search(r"sunflowers?|sonnenblumen?",t):
        if re.search(r"\b(?:tagsüber\s+(?:direkt\s+)?nach osten|daytime\s+facing east|during the day\s+(?:faces?|turns?) east)\b",s):
            return "Check the actual day/night direction from the retrieved source; do not reverse the sun tracking."
    if re.search(r"\b(?:goats?|ziegen?)\b",t) and re.search(r"pupil|pupill",t):
        if re.search(r"\b(?:richtung des lichts misst|direction of (?:the )?light sensor)\b",s):
            return "Use a source-supported answer to why horizontal pupils help goats see their surroundings, not a fictional light-direction sensor."
    if audience_first_enabled() and re.search(r"\b(?:goats?|ziegen?)\b",t) and re.search(r"pupil|pupill",t):
        if re.search(r"\b(?:richtung des lichts (?:berechnet|ermittelt|bestimmt|erkennt)|(?:berechnet|ermittelt|bestimmt|erkennt) die richtung des lichts|(?:calculat\w*|determin\w*) (?:the )?direction of (?:the )?light)\b",s):
            return "Explain the wider field of vision rather than an invented light-direction calculation."
    return ""

def _normalized(*values):
    return re.sub(r"[_%]+"," ",unquote(" ".join(str(v or "") for v in values))).casefold()

def animal_context_conflict(topic,*values):
    """Reject explicit named-operation collisions and domestic-cat lookalikes."""
    from question_grounding import animal_subjects
    animals=animal_subjects(topic)
    if not animals and re.search(r"\bkatzenpupill\w*",str(topic),re.I):
        animals={"cat"}
    if not animals or re.search(r"\b(?:military|army|soldier|krieg|armee|operations?|panzer|tanks?)\b",str(topic),re.I):
        return ""
    text=_normalized(*values)
    if re.search(r"\b(?:tiger lightning|military exercise|military training|armed forces|tactical movements|parachute commandos?|army soldiers?|u[.\s]*s[.\s]*army|army national guard|combat training|military drills?|air force exercise)\b",text,re.I):
        return "v916_animal_name_military_context_collision"
    if audience_first_enabled():
        if animals=={"tiger"} and re.search(r"\b(?:thylacines?|thylacinus|tasmanian[- ]tigers?|tasmanian[- ]wolves?|beutelwölfe?|beutelwolf|tasmanische[rsn]? tiger|tiger[- ]sharks?)\b",text):
            return "v917_tiger_name_wrong_species"
        if animals=={"goat"} and re.search(r"\b(?:deer|fawns?|sheep|lambs?|rams?|ovis aries|cervidae|schafe?|lämmer|rehe?|hirsche?)\b",text):
            return "v917_goat_wrong_or_mixed_species"
        if animals=={"dog"} and re.search(r"pant|hechel",str(topic),re.I):
            if re.search(r"\b(?:peeing|urinating|pissing|sunglasses|sonnenbrille)\b",text) and not re.search(r"\b(?:panting|hechel\w*)\b",text):
                return "v917_dog_off_topic_action"
    if animals=={"cat"}:
        # Domestic cat is not a leopard, lion, cheetah or other large felid.
        wrong=re.search(r"\b(?:leopards?|jaguars?|cheetahs?|lions?|tigers?|lynx(?:es)?|cougars?|pumas?|snow leopards?)\b",text)
        domestic=re.search(r"\b(?:domestic cats?|house cats?|housecats?|pet cats?|kittens?|felis catus|hauskatzen?)\b",text)
        if wrong and not domestic:
            return "v916_domestic_cat_wrong_species_metadata"
    return ""

def visibility_issue(topic,visibility,review):
    """Do not use a tiny/unlocated animal as a main illustration.
    For zero accepted boxes on three decoded samples, an independent specific
    animal caption can rescue a detector miss, but a word in a label cannot.
    """
    from question_grounding import animal_subjects
    from topic_footage import words
    animals=animal_subjects(topic)
    if not animals and re.search(r"\bkatzenpupill\w*",str(topic),re.I):
        animals={"cat"}
    if len(animals)!=1:
        return ""
    if visibility.get("state")=="tiny":
        return "v916_subject_too_small_on_portrait"
    if not (visibility.get("state")=="uncertain" and visibility.get("sampled_frames",0)>=3
            and visibility.get("detected_frames",0)==0):
        return ""
    animal=next(iter(animals))
    for row in review.get("models",{}).values():
        caption=str(row.get("caption",""))
        if row.get("state")=="observed" and animal in words(caption) and not animal_context_conflict(topic,caption):
            # A bare label or title is not a visual identification; require a
            # descriptive caption and no words declaring only a distant view.
            if len(caption.split())>=5 and not re.search(r"\b(?:tiny|distant|far away|poster|title card|logo|text on)\b",caption,re.I):
                return ""
    return "v916_no_visible_subject_confirmation"

def prior_visual_issue(topic,scene):
    prior=scene.get("match") or {}
    return (animal_context_conflict(topic,scene.get("source_title"),scene.get("metadata_text"),scene.get("source_url"),
                    (scene.get("license") or {}).get("source_page")) or
            next((reason for row in (prior.get("visual_language_review") or {}).get("models",{}).values()
                  if row.get("state")=="observed" and (reason:=animal_context_conflict(topic,row.get("caption")))),"") or
            visibility_issue(topic,(prior.get("shortlist_review") or {}).get("visibility",{}),
                             prior.get("visual_language_review") or {}))
