"""Source-reviewed starting candidates; never a factual or editorial bypass.

Only the two exact failed questions from production #120 use these starts.
Every candidate still passes the normal science, editorial and footage gates.
Other topics retain the general writer. No source evidence is fabricated.
"""
import re

_STARTS = {
    "why does the moon turn blood red during an eclipse": (
        "https://science.nasa.gov/moon/eclipses/",
        ("atmospher", "scatter", "red", "sunset"),
        "moon",
        (
            ("Earth blocks direct sunlight, yet the Moon can glow red during a total lunar eclipse.", "red moon lunar eclipse"),
            ("Some sunlight still reaches the Moon through Earth's atmosphere. Blue light scatters more easily, leaving more red and orange light to reach it.", "total lunar eclipse timelapse"),
            ("That's the same effect that makes sunsets red. It's like seeing the colors of Earth's sunsets painted across the Moon.", "copper red eclipsed moon"),
        ),
    ),
    "why don t giraffes faint when they bend down to drink": (
        "https://pure.au.dk/portal/en/publications/hemodynamics-and-drinking-in-the-giraffe/",
        ("carotid blood flow", "myogenic", "likely", "jugular", "drinking"),
        "giraffe",
        (
            ("Drinking water can help a giraffe restore its blood pressure.", "giraffe drinking water"),
            ("When a giraffe lowers its head, blood pressure at its heart falls. Yet researchers found blood flow in its carotid artery stayed steady, while small brain arteries respond strongly to pressure changes.", "giraffe bending head down"),
            ("As it drinks, blood pressure rises again. Researchers think water passing down the throat presses on neck veins. A swallow may help solve a problem created by that long neck.", "giraffe drinking at waterhole"),
        ),
    ),
}

def seed_payload(topic, language, evidence):
    if str(language).lower() != "en" or getattr(evidence, "method", None) != "model_screened_reference":
        return None
    key = re.sub(r"[^a-z]+", " ", str(topic).casefold()).strip()
    row = _STARTS.get(key)
    if not row:
        return None
    url, required, subject, lines = row
    if not any(s.get("url") == url and all(term in str(s.get("excerpt", "")).casefold() for term in required)
               for s in evidence.sources):
        return None
    return {
        "topic": topic, "title": topic, "hook_text": topic,
        "description": "A short source-based science explanation.",
        "category": "education", "hashtags": ["#Shorts", "#Science"],
        "tags": [subject, "science"], "review": [],
        "scenes": [
            {"narration": line, "speaker": "A", "search_query": query, "image_prompt": "",
             "main_character": "", "object": subject, "action": "ambient", "location": "",
             "time": "", "visual_search_query": query, "emphasis": [], "emoji": ""}
            for line, query in lines
        ],
    }

def seed_draft(topic, language, evidence):
    payload = seed_payload(topic, language, evidence)
    if payload is None:
        return None
    from purffle_shorts import script
    from purffle_shorts.topics import Topic
    story = script.normalize(payload, topic, "facts", language)
    if len(story.scenes) != len(payload["scenes"]):
        raise ValueError("source-reviewed seed scene count changed")
    return story, Topic(topic, "manual"), "source_reviewed_seed"
