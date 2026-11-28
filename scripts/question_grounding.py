"""Conservative question/domain grounding for educational videos; no new API."""
import re
from topic_footage import words

_ENTERTAINMENT = re.compile(r"\b(?:rock band|music group|musical group|video game|computer game|television series|sitcom|studio album|fictional character|film series|rockband|computerspiel|fernsehserie|musikalbum)\b", re.I)
_ENTERTAINMENT_TITLE = re.compile(r"\((?:[^)]*\b(?:band|album|song|film|video game|game|TV series|Fernsehserie|Lied|Computerspiel)\b[^)]*)\)", re.I)
_ENTERTAINMENT_TOPIC = re.compile(r"\b(?:band|album|song|film|movie|game|music|musik|lied|spiel)\b", re.I)
_ANIMALS = set("jellyfish penguin shark whale dolphin octopus turtle crocodile owl eagle elephant giraffe lion tiger bear wolf fox bee ant butterfly frog snake bat cat dog horse zebra rabbit".split())
_INTENT = (
    (re.compile(r"\b(?:forever|immortal|immortality|eternal life)\b", re.I),
     re.compile(r"\b(?:aging|ageing|age|rejuvenat\w*|life cycle|lifespan|immortal\w*|polyp|regenerat\w*|death|die|longevity)\b", re.I)),
    (re.compile(r"\b(?:freez\w*|cold|warmth|stay warm)\b", re.I),
     re.compile(r"\b(?:cold|heat|warm\w*|insulat\w*|temperature|feathers|hudd\w*|fat|fur|freez\w*)\b", re.I)),
)

def animal_subjects(topic):
    return words(topic) & _ANIMALS

def reference_relevant(topic, title, excerpt):
    """Reject explicit wrong-domain meanings, not every ambiguous title."""
    if not _ENTERTAINMENT_TOPIC.search(topic):
        if _ENTERTAINMENT_TITLE.search(title) or _ENTERTAINMENT.search(title):
            return False
        # Only definition/lead: a biological article may legitimately mention a film later.
        lead = excerpt[:300]
        if re.search(r"\b(?:was|were|is|are|ist|war|waren)\b.{0,80}" + _ENTERTAINMENT.pattern, lead, re.I):
            return False
    subjects = animal_subjects(topic)
    if subjects and not subjects & words(title + " " + excerpt):
        return False
    return True

def answer_signal(topic, text):
    return sum(bool(answer.search(text)) for request, answer in _INTENT if request.search(topic))

def narration_relevant(topic, narration):
    text = " ".join(narration)
    if not _ENTERTAINMENT_TOPIC.search(topic) and _ENTERTAINMENT.search(text):
        return False
    subjects = animal_subjects(topic)
    if subjects and not subjects & words(text):
        return False
    for request, answer in _INTENT:
        if subjects and request.search(topic) and not answer.search(text):
            return False
    return True

def wildlife_anchor(scene, topic):
    subjects = animal_subjects(topic)
    if len(subjects) != 1:
        return scene
    animal = next(iter(subjects))
    obj = str(scene.get("object") or "")
    character = str(scene.get("main_character") or "")
    query = str(scene.get("visual_search_query") or "")
    # Only repair an animal-as-character with a generic background object.
    # Do not erase meaningful objects in tool use or animal interactions.
    generic = {"ice", "ice shelf", "ocean water", "ocean depth", "water", "snow", "sea", "ocean", "sky", "background"}
    if animal in words(character) and obj.casefold().strip() in generic:
        query = query if animal in words(query) else animal
        return {**scene, "object": animal, "main_character": "", "visual_search_query": query}
    return scene

def wildlife_dossier(data, kind, language, count):
    de = str(language).startswith("de")
    if kind == "immortal_jellyfish":
        title = "Können Quallen ewig leben?" if de else "Can Jellyfish Live Forever?"
        lines = (
            ["Eine winzige Quallenart kann ihren Lebenszyklus zurückdrehen.",
             "Bei Stress kann die unsterbliche Qualle in ein früheres Entwicklungsstadium zurückkehren und erneut heranwachsen.",
             "Unverwundbar ist sie nicht. Sie kann noch immer von Fressfeinden getötet werden."] if de else
            ["One tiny jellyfish has a trick that sounds impossible: it can reverse its life cycle.",
             "When stressed, the immortal jellyfish can return to an earlier stage called a polyp and grow up again.",
             "But immortality has a catch. It can still be eaten by predators."])
        obj = "jellyfish"
        queries = ["jellyfish underwater close up", "Turritopsis dohrnii jellyfish", "jellyfish swimming underwater"]
        description = "The life cycle of Turritopsis dohrnii. Jellyfish footage may be illustrative; it does not identify the species or show the reversal."
    else:
        title = "Warum frieren Pinguine nicht?" if de else "Why Do Penguins Never Freeze?"
        lines = (
            ["Kaiserpinguine überstehen sogar die eisige Kälte des antarktischen Winters.",
             "Dichte Federn und eine Fettschicht halten die Körperwärme zurück.",
             "Bei extremer Kälte rücken Kaiserpinguine eng zusammen und wechseln ihre Positionen, damit auch die äußeren Tiere sich aufwärmen können."] if de else
            ["Emperor penguins face bitter winter cold, but they have remarkable ways to stay warm.",
             "Dense layers of feathers and body fat insulate them, slowing the loss of body heat.",
             "In extreme cold, emperor penguins huddle together and take turns moving toward the warmer middle."])
        obj = "penguin"
        queries = ["emperor penguin snow", "penguin feathers close up", "emperor penguins huddling"]
        description = "Cold adaptations of emperor penguins. Related penguin footage may illustrate the subject rather than a specific colony."
    if count == 2:
        lines = [lines[0] + " " + lines[1], lines[2]]
        queries = [queries[0], queries[2]]
    elif count == 4:
        if kind == "immortal_jellyfish":
            lines = (["Eine winzige Quallenart kann ihren Lebenszyklus zurückdrehen.",
                      "Bei Stress kann sie in ein früheres Entwicklungsstadium zurückkehren.",
                      "Aus diesem Polypenstadium können sich wieder Quallen entwickeln.",
                      "Unverwundbar ist sie nicht. Sie kann noch immer von Fressfeinden getötet werden."] if de else
                     ["One tiny jellyfish can reverse its own life cycle.",
                      "When stressed, the immortal jellyfish can return to an earlier developmental stage.",
                      "From the polyp stage, jellyfish can develop once more.",
                      "But immortality has a catch. It can still be eaten by predators."])
        else:
            lines = (["Kaiserpinguine überstehen die eisige Kälte des antarktischen Winters.",
                      "Dichte Federn isolieren den Körper gegen die Kälte.",
                      "Eine Fettschicht hilft ebenfalls, Körperwärme zu bewahren.",
                      "Bei extremer Kälte rücken Kaiserpinguine eng zusammen und wechseln ihre Positionen."] if de else
                     ["Emperor penguins survive the bitter cold of the Antarctic winter.",
                      "Dense layers of feathers insulate them against the cold.",
                      "Body fat also helps them retain their body heat.",
                      "In extreme cold, emperor penguins huddle together and take turns moving toward the warmer middle."])
        queries = [queries[0], queries[1], obj + " close up", queries[2]]
    elif count not in (None, 3):
        raise ValueError("wildlife dossier requires two to four scenes")
    return {**data, "title": title, "hook_text": title, "description": description,
            "category": "education", "hashtags": ["#Shorts", "#Science", "#Nature"],
            "tags": [obj, "nature", "science"], "review": [],
            "scenes": [{"narration": text, "speaker": "A", "search_query": "",
                        "image_prompt": "", "main_character": "", "object": obj,
                        "action": "ambient", "location": "", "time": "",
                        "visual_search_query": query, "emphasis": [], "emoji": ""}
                       for text, query in zip(lines, queries)]}
