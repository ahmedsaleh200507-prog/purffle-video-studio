"""Topic-specific visual vocabulary for observed false positives, not scripts."""
import re

def family(topic):
    t=str(topic).casefold()
    if re.search(r"\b(?:saturn|saturns)\b",t) and re.search(r"\b(?:rings?|ringe?)\b",t):
        return "saturn"
    if re.search(r"\b(?:fingers?|fingertips?|fingerkuppen)\b",t) and re.search(r"\b(?:water|wasser|wrinkl\w*|schrump\w*)\b",t):
        return "wet_fingers"
    if re.search(r"\b(?:popcorn|popping corn)\b",t):
        return "popcorn"
    if re.search(r"\b(?:owls?|eulen?)\b",t) and re.search(r"\b(?:fly|flight|flying|fliegen|flug|quiet\w*|silent\w*|lautlos\w*)\b",t):
        return "owl_flight"
    return ""

QUERIES={
    "saturn":("Saturn rings",("Saturn telescope video","Saturn rings telescope observation","Saturn planet telescope footage","Cassini Saturn rings camera footage","Saturn rings","Saturn planet","Saturn observatory footage")),
    "wet_fingers":("human fingers",("wrinkled fingertips water","pruney fingers water","hands submerged water close up","wet fingers close up","hand in water","hands washing close up","human fingers close up")),
    "popcorn":("popcorn",("popcorn popping slow motion","corn kernels popping","popcorn popping in pan","popcorn machine popping","popcorn kernels","popcorn close up")),
    "owl_flight":("owl",("owl flying slow motion","barn owl flight","owl flying","owl landing","owl wings close up","owl close up","owl")),
}
PROFILES={
    "saturn":{
        "positive":("Real telescope or spacecraft camera observation of Saturn with its distinctive broad planetary rings.","Actual astronomical observation of the ringed planet Saturn."),
        "negative":("A factory or industrial plant, pipes, machinery or buildings.","A solar eclipse, Moon or ordinary unringed planet.","Jewelry rings, a logo, computer animation or illustration."),
        "caption_positive":r"\b(?:saturn|ringed planet|planetary rings)\b",
        "caption_negative":r"\b(?:factory|industrial plant|industrial facility|pipes|machinery|solar eclipse|jewelry|animation|illustration)\b"},
    "wet_fingers":{
        "positive":("A clearly visible real human hand or fingertips in water or wet from water.","Close camera view of human fingers, including wrinkled fingertips or a hand being washed."),
        "negative":("A close-up of an elderly person's face or facial wrinkles, no visible hands.","A forest, trees or landscape without human fingers.","Water without a visible hand."),
        "caption_positive":r"\b(?:hands?|fingers?|fingertips?|knuckles?)\b",
        "caption_negative":r"\b(?:face|facial wrinkles|forest|trees|landscape)\b"},
    "popcorn":{
        "positive":("Real popcorn or corn kernels popping in a pan or popcorn maker.","Recognizable popped popcorn or unpopped kernels in real food footage."),
        "negative":("Unrelated food without popcorn or corn kernels.","An empty kitchen or abstract animation."),
        "caption_positive":r"\b(?:popcorn|corn kernels|popping corn)\b",
        "caption_negative":r"\b(?:empty kitchen|animation|illustration)\b"},
}

def plans(topic):
    f=family(topic)
    if not f:
        return []
    obj,queries=QUERIES[f]
    return [dict(object=obj,visual_search_query=q,action="ambient",main_character="",location="",time="") for q in queries]

def allowed_plan(topic,obj,query):
    f=family(topic)
    if not f:
        return True
    o=str(obj).casefold()
    q=str(query).casefold()
    patterns={"saturn":r"\bsaturn\b","wet_fingers":r"\b(?:hands?|fingers?|fingertips?)\b","popcorn":r"\b(?:popcorn|corn kernels|popping corn)\b","owl_flight":r"\bowls?\b"}
    return bool(re.search(patterns[f],o) and re.search(patterns[f],q))

def profile(topic):
    return PROFILES.get(family(topic))

def explicit_conflict(topic, captions):
    """Require two distinct observed negative descriptions and no positive.
    Unavailable or merely uncertain captions do not veto a clip."""
    p=profile(topic)
    if not p:
        return False
    captions=[str(c) for c in captions if str(c).strip()]
    if any(re.search(p["caption_positive"],c,re.I) for c in captions):
        return False
    return sum(bool(re.search(p["caption_negative"],c,re.I)) for c in captions)>=2
