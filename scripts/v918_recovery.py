"""Opt-in V9.18 recovery: real picture budget first, no unverified seconds."""
import math
import os

def enabled():
    return os.getenv("PURFFLE_V918_RECOVERY")=="1"

def picture_limit(capacities):
    """Actual independently verified intervals, bounded by the usual cut cap."""
    caps=[float(c) for c in capacities]
    if not 4<=len(caps)<=12 or not all(math.isfinite(c) and c>=1.5 for c in caps):
        return None
    limit=min(45.,sum(min(c,4.5) for c in caps))
    # Reserve several output frames; never pad, repeat or stretch footage.
    limit=math.floor((limit-.12)*100)/100
    return limit if limit>=16.5 else None

def compact_word_target(words,seconds,limit):
    # Aim inside the verified interval rather than precisely at its boundary.
    target=max(16.2,min(32.,float(limit)-.65))
    return max(30,min(110,round(int(words)*(target-.6)/max(.1,float(seconds)-.6))))

def exact_retry_row(topic):
    from v917_topics import V917_AUDIENCE_SHORTS
    t=str(topic).strip().casefold()
    subjects={"apple","banana","crocodile","wet rocks","sloth","cactus","pine cone"}
    return next((r for r in V917_AUDIENCE_SHORTS
                 if r["subject"] in subjects and t in {r["topic"].casefold(),r["english_topic"].casefold()}),None)

def retry_queries(topic):
    row=exact_retry_row(topic)
    if not row:
        return []
    aliases={
        "apple":("apple fruit","apple slices","cut apple","apple on cutting board","apple fruit cutting"),
        "banana":("banana fruit","banana bunch","banana plant fruit","banana plantation fruit","Musa banana fruit"),
        "crocodile":("crocodile","Nile crocodile","saltwater crocodile","Crocodylus niloticus","Crocodylus porosus"),
        "wet rocks":("wet stones","wet pebbles","shore pebbles water","wet river stones","rain wet rock"),
        "sloth":("three-toed sloth","two-toed sloth","Bradypus variegatus sloth","Choloepus sloth","sloth Costa Rica","sloth animal climbing"),
        "cactus":("cactus plant","cactus spines","saguaro cactus","prickly pear cactus","cactus needles"),
        "pine cone":("pinecone","pine cone","conifer cone","pine cone on branch","pine cones forest"),
    }
    return list(dict.fromkeys((*aliases[row["subject"]],*row["queries"])))

def source_order(topic,sources):
    row=exact_retry_row(topic)
    if not row:
        return None
    # Space launches returned for "banana"; general entertainment archives
    # repeatedly exhausted the budget. Keep real stock & relevant nature indexes.
    allowed=[s for s in sources if s not in {"nasa-video","archive-video"} and "pexels" not in s.casefold()]
    preferred=("wikimedia-video","pixabay","nps-video","freenaturestock-video","usgs-video") if row["subject"] in {"sloth","crocodile"} else ("pixabay","wikimedia-video","freenaturestock-video","nps-video","usgs-video")
    return [s for s in preferred if s in allowed]+[s for s in allowed if s not in preferred]
