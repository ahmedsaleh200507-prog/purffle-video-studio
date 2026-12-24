"""Reusable topical visual anchors for V3, independent of the LLM response.

The user-facing topic is authoritative. LLM proposals are suggestions only.
A concept lexicon handles common cross-vocabulary stock labels, e.g.
'northern lights' vs 'aurora borealis', and 'beaches' vs 'beach'.
Always use independent media metadata, license, quality, motion and CLIP checks.
"""
from __future__ import annotations

import re

STOP = frozenset(
    "what when where why which who how is are was were do does did can could "
    "would should will to the a an there this that those these from with "
    "without into about inside outside among really again same makes make "
    "some many most very every world biggest powerful happen happens happening "
    "have has had been each much across during even though look looks "
    "looking different because become becomes over under and or for of in "
    "our their your its at on by it you i they".split()
)

# This is a *vocabulary* for general documentary subjects, not a permission
# to synthesize generic filler unrelated to the user's topic.
ALIASES = {
    "aurora": {"aurora", "borealis", "northern", "light", "lights", "polar", "polarlichter", "polarlicht", "nordlichter", "nordlicht"},
    "beach": {"beach", "beaches", "shore", "coast", "coastline"},
    "sand": {"sand", "sandy", "volcanic"},
    "hurricane": {"hurricane", "cyclone", "typhoon", "tropical", "storm",
                  "eyewall", "ocean", "sea", "winds"},
    "wave": {"wave", "waves", "ocean", "sea", "surf"},
    "glacier": {"glacier", "glaciers", "ice", "iceberg"},
    "iceberg": {"iceberg", "icebergs", "ice", "glacier", "calving"},
    "meteor": {"meteor", "meteors", "meteorite", "fireball", "shooting", "star"},
    "volcano": {"volcano", "volcanoes", "volcanic", "lava", "eruption"},
    "waterfall": {"waterfall", "waterfalls", "cascade", "falls"},
    "dolphin": {"dolphin", "dolphins", "porpoise"},
    "fog": {"fog", "foggy", "mist", "haze"},
    "lightning": {"lightning", "thunderstorm", "thunder", "storm"},
    "forest": {"forest", "woods", "trees", "tree"},
    "leaf": {"leaf","leaves","foliage","laub","blätter","blatt"},
    "firefly": {"firefly","fireflies","lightning bug","glowworm","lampyridae","glühwürmchen"},
    "camel": {"camel","camels","dromedary","bactrian camel","kamel","dromedar"},
    "desert": {"desert", "dunes", "sand"},
    "ocean": {"ocean", "sea", "marine", "underwater"},
    "snow": {"snow", "snowfall", "snowing", "blizzard"},
    "mountain": {"mountain", "mountains", "peak", "cliff"},
    "city": {"city", "cities", "town", "urban", "streets"},
    "river": {"river", "rivers", "stream"},
    "moon": {"moon", "lunar"},
    "star": {"star", "stars", "starlight", "galaxy", "sky"},
    "rain": {"rain", "rainfall", "storm", "raindrops"},
    "cave": {"cave", "caves", "cavern"},
    "island": {"island", "islands", "coast"},
    "mirror": {"mirror", "mirrors", "spiegel", "badezimmerspiegel", "bathroom", "shower", "dusche"},
    "shower": {"shower", "showers", "dusche", "duschen", "bathroom"},

}


# The same canonical animal vocabulary drives research grounding, query generation
# and subject verification. Never maintain three incompatible animal lists.
ANIMAL_SUBJECTS = frozenset("jellyfish penguin shark whale dolphin octopus turtle crocodile owl eagle elephant giraffe lion tiger bear wolf fox bee ant butterfly frog snake bat cat dog horse zebra rabbit crow raven flamingo gecko hummingbird chameleon axolotl camel firefly otter goat woodpecker seal walrus rhino rhinoceros hippo kangaroo koala sloth squirrel raccoon meerkat monkey chimpanzee gorilla orangutan leopard cheetah jaguar hyena bison buffalo sheep deer reindeer elk moose duck swan goose parrot pelican stork sparrow beetle dragonfly moth mosquito wasp termite spider scorpion crab lobster shrimp snail squid cuttlefish seahorse eel salmon tuna goldfish clownfish bird fish fly mouse capybara porcupine beaver hedgehog peacock".split())

# Safe real-camera subjects for entirely new topics when the LLM is absent.
# This is NOT a license to show generic scenery for an abstract topic: a
# subject must literally appear in the user's topic before it can be seeded.
FILMABLE_SUBJECTS = frozenset("""
    cat dog bee ant butterfly bird crow raven horse elephant lion tiger penguin turtle shrimp flamingo gecko giraffe zebra dolphin hummingbird chameleon axolotl camel firefly otter goat woodpecker seal walrus rhino hippo kangaroo koala sloth squirrel raccoon monkey gorilla leopard cheetah jaguar hyena bison buffalo sheep deer duck swan parrot pelican beetle dragonfly moth mosquito wasp termite spider scorpion crab lobster snail squid cuttlefish seahorse eel
    shark whale octopus frog fish jellyfish coral snail flower sunflower mushroom
    tornado tsunami earthquake geyser landslide rainbow sunset sunrise iceberg meteor
    train tram bus airplane aircraft helicopter rocket spacecraft ship boat
    bicycle motorcycle car factory robot computer laptop smartphone
    telescope microscope bridge building dam castle pyramid monument
    mirror bathroom shower soccer football
""".split()) | ANIMAL_SUBJECTS


# Minimal fallback vocabulary for frequent German titles. These translate only
# explicitly named visible subjects; abstract science still requires real
# topic-grounded LLM proposals, never random filler.
GERMAN_FILMABLE = {
    "bus": "bus", "busse": "bus",
    "polarlichter": "aurora", "polarlicht": "aurora", "nordlichter": "aurora", "nordlicht": "aurora",
    "geysire": "geyser", "geysir": "geyser", "geyser": "geyser",
    "erdrutsch": "landslide", "erdrutsche": "landslide",
    "weltraumteleskop": "telescope", "weltraumteleskope": "telescope",
    "oktopus": "octopus", "oktopusse": "octopus", "krake": "octopus", "kraken": "octopus",
    "schiff": "ship", "schiffe": "ship",
    "badezimmerspiegel": "mirror", "spiegel": "mirror",
    "dusche": "shower", "duschen": "shower",
    "biene": "bee", "bienen": "bee",
    "katze": "cat", "katzen": "cat",
    "hund": "dog", "hunde": "dog",
    "ziege": "goat", "ziegen": "goat",
    "zug": "train", "züge": "train", "zuege": "train",
    "auto": "car", "autos": "car",
    "flugzeug": "airplane", "flugzeuge": "airplane",
    "rakete": "rocket", "raketen": "rocket",
    "erdbeben": "earthquake",
    "schildkröte": "turtle", "schildkröten": "turtle",
    "vogel": "bird", "vögel": "bird", "voegel": "bird",
    "fisch": "fish", "fische": "fish",
    "ameise": "ant", "ameisen": "ant",
    "schmetterling": "butterfly", "schmetterlinge": "butterfly",
    "regenbogen": "rainbow",
    "hai": "shark", "haie": "shark",
    "wal": "whale", "wale": "whale",
    "delfin": "dolphin", "delfine": "dolphin",
    "wolf": "wolf", "wölfe": "wolf", "woelfe": "wolf",
    "pferd": "horse", "pferde": "horse",
    "robbe": "seal", "robben": "seal", "seehund": "seal", "seehunde": "seal",
    "fuchs": "fox", "füchse": "fox", "fuechse": "fox",
    "fliege": "fly", "fliegen": "fly", "maus": "mouse", "mäuse": "mouse",
    "kamel": "camel", "kamele": "camel", "chamäleon": "chameleon", "chamäleons": "chameleon",
    "elefant": "elephant", "elefanten": "elephant", "giraffe": "giraffe", "giraffen": "giraffe",
    "kolibri": "hummingbird", "kolibris": "hummingbird",
    "glühwürmchen": "firefly", "gluehwuermchen": "firefly",
    "biber":"beaver","igel":"hedgehog","pfau":"peacock","pfauen":"peacock",
    "eisbär":"bear","eisbären":"bear","eisbaer":"bear","eisbaeren":"bear",
}


def words(value: str) -> set[str]:
    """Light morphological normalization without remote NLP dependencies."""
    out = set()
    for word in re.findall(r"[a-zäöüß]+", str(value).lower()):
        if len(word) < 3:
            continue
        irregular = {"leaves": "leaf", "wolves": "wolf", "foxes": "fox",
                     "flies": "fly", "mice": "mouse", "geese": "goose",
                     "walruses": "walrus", "hooves": "hoof","peafowl":"peacock"}
        if word in irregular:
            word = irregular[word]
        elif word in {"octopuses", "octopi"}:
            word = "octopus"
        elif word == "buses":
            word = "bus"
        elif word.endswith("ies") and len(word) > 4:
            word = word[:-3] + "y"
        elif word.endswith("oes") and len(word) > 5:
            word = word[:-2]
        elif word.endswith(("ches", "shes", "xes", "zes")) and len(word) > 4:
            word = word[:-2]
        elif word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
            word = word[:-1]
        out.add(word)
    return out


def named_animal_terms(topic):
    raw = str(topic).casefold()
    tokens = words(raw) | set(re.findall(r"[a-zäöüß]+", raw))
    animals = (words(raw) | {GERMAN_FILMABLE[t] for t in tokens if t in GERMAN_FILMABLE}) & ANIMAL_SUBJECTS
    # English fly and German fliegen are also verbs. Require a noun context
    # rather than making flight questions about a bird/plane into insect topics.
    if "fly" in animals:
        noun = re.search(r"\b(?:a|an|the|this|that|one|house|fruit|tiny|small)\s+fly\b|\b(?:why|how|where|when|what)\s+(?:do|can|are|have|would|will)\s+(?:the\s+)?flies\b|\bflies\s+(?:and|are|have|rub|eat|land|lay|live|carry|can|do)\b|\b(?:and|or|of|by|for)\s+flies\b|\b(?:eine?|die|der|von|mit|über)\s+fliegen?\b|\bfliegen\s+(?:und|sind|haben|reiben|legen|leben|können|ihre|ihren|ihrem|sich)\b",raw)
        if not noun and raw.strip(" ?!.") not in {"fly","flies","fliege","fliegen"}:
            animals = animals - {"fly"}
    return animals


def subject_terms(topic: str) -> set[str]:
    basic = words(topic) - STOP
    if "fly" not in named_animal_terms(topic):
        basic.discard("fly")
    expanded = set(basic)
    # Explicit observable context for abstract subjects. These never claim
    # a camera filmed a dream or the interior of a black hole.
    from curiosity_reference_dossiers import exact_kind
    kind = exact_kind(str(topic).casefold())
    if kind == "black_hole_inside":
        expanded.update({"telescope", "observatory", "star", "night", "sky", "astronomy"})
    elif kind == "dream_forgetting":
        expanded.update({"person", "sleep", "sleeping", "bed", "waking", "wake"})
    elif kind == "cat_staring":
        expanded.add("cat")
    elif kind == "crow_faces":
        expanded.update({"crow", "raven"})
    expanded.update(GERMAN_FILMABLE[word] for word in
                    (basic | set(re.findall(r"[a-zäöüß]+", str(topic).casefold())))
                    if word in GERMAN_FILMABLE)
    if "fly" not in named_animal_terms(topic):
        expanded.discard("fly")
    # Each group must be *activated* by a concrete word in the original title;
    # don't add the entire natural-world dictionary to every query.
    for synonyms in ALIASES.values():
        normalized = set().union(*(words(w) for w in synonyms))
        if normalized & basic:
            expanded.update(normalized)
    return expanded


def polar_bear_topic(topic):
    return bool(re.search(r"\b(?:polar bears?|eisbär(?:en)?|eisbaer(?:en)?)\b",str(topic),re.I))

def soccer_curve_topic(topic):
    return bool(re.search(r"\b(?:soccer|football|fußball|fussball)\b",str(topic),re.I) and
                re.search(r"\b(?:curv\w*|bend\w*|swerv\w*|spin\w*|freistoß|kurv\w*|effet)\b",str(topic),re.I))

def human_running_topic(topic):
    """Distinguish a human activity from running water/machines/animals."""
    text=str(topic).casefold()
    return (not named_animal_terms(text) and
            bool(re.search(r"\b(?:running|jogging|runners?|joggers?|laufen|joggen|läufer\w*)\b",text)) and
            (bool(re.search(r"\b(?:you|we|people|human\w*|runners?|joggers?|exercise|workout|marathon|sprint\w*|pain|stitch|cramp\w*|breath\w*|sweat\w*|heart|seitenstech\w*|schmerz\w*|menschen|sport|training|läufer\w*)\b",text))
             or text.strip(" ?!.") in {"running","jogging","laufen","joggen"}) and
            not bool(re.search(r"\b(?:running water|running engine|running computer|running out|running nose)\b",text)))

def camera_only_subject(obj):
    text=re.sub(r"[^\w]+"," ",str(obj).casefold()).strip()
    return text in {"side","side view","front view","rear view","back view","top view","aerial view","close up","wide shot","silhouette","profile","camera angle","slow motion","detail shot","background","view","footage","video","scene","topic"}

def running_query(value):
    return bool(re.search(r"\b(?:running|runner[s]?|jogging|jogger[s]?|marathon|sprint\w*)\b",str(value),re.I))

def related_to_topic(topic, obj, query, existing_subjects=()):
    """The *visible object* must be related, not just a word in the query.

    A proposal for 'lightning splits island' has the word 'island' but
    the subject lightning is unrelated to how volcanic islands emerge.
    Avoid treating that textual coincidence as visual-topic evidence.
    """
    if camera_only_subject(obj):
        return False
    from autonomous_visual_focus import family,allowed_plan
    from autonomous_shorts import enabled as autonomous_enabled
    if autonomous_enabled() and family(topic):
        return allowed_plan(topic,obj,query)
    from shorts_source_preview import related_preview
    if related_preview(topic,obj,query):
        return True
    if human_running_topic(topic):
        return running_query(obj) and running_query(query)
    from question_grounding import research_family
    if research_family(topic)=="autumn_leaf_color":
        # The visible subject must be foliage, not a generic green landscape.
        obj_terms,query_terms=words(obj),words(query)
        return bool(obj_terms & {"leaf","foliage","tree","forest","maple"} and
                    query_terms & {"autumn","fall","red","yellow","orange","golden","colorful","colourful"} and
                    query_terms & {"leaf","foliage","tree","forest","maple"})
    wanted = subject_terms(topic)
    object_words = words(obj)
    query_words = words(query)
    if soccer_curve_topic(topic):
        return bool({"soccer","football","fußball","fussball"} & object_words and
                    {"soccer","football","fußball","fussball"} & query_words)
    if polar_bear_topic(topic):
        return {"polar","bear"}<=object_words and {"polar","bear"}<=query_words
    animals=named_animal_terms(topic)
    if len(animals)==1 and not animals & object_words:
        # A plain dam or empty landscape is not a named animal.
        return False
    if not wanted or not object_words or not query_words:
        return False
    if wanted & object_words:
        return True
    # A contextual mountain/sky/cloud/sea shot is acceptable only when its
    # actual QUERY still includes the requested primary topic subject.
    scenery_context = words("sky clouds cloud coastline seashore ocean sea "
                            "mountains mountain horizon waves wave coastline")
    if object_words <= scenery_context and query_words & wanted:
        return True
    approved = set().union(*(words(x) for x in existing_subjects))
    return bool(object_words & approved and query_words & wanted)


def is_lava_ocean_topic(topic: str) -> bool:
    """Only the literal lava-meeting-seawater topic, not every ocean explainer."""
    t = words(topic)
    return bool(t & {"lava", "magma", "lavastrom"} and
                t & {"ocean", "sea", "seawater", "meer", "meerwasser"})


def lava_subject_in_metadata(metadata: str) -> bool:
    """Reject unrelated generic ocean footage for explicit lava-ocean videos.

    This is a necessary metadata gate, not proof of the visible action.
    Licensed motion, native crop and CLIP verification still run afterward.
    """
    text = str(metadata or "").casefold()
    if any(term in text for term in ("lava lamp", "lava lamps", "molten chocolate")):
        return False
    return bool(words(text) & {"lava", "volcano", "volcanoes", "volcanic", "eruption", "magma"})


def is_black_sand_topic(topic: str) -> bool:
    """Specific visible qualifier must survive stock search in both languages."""
    t = words(topic)
    return ("sand" in t and ("black" in t or any(w.startswith("schwarz") for w in t))) or any(
        w.startswith("schwarzsand") for w in t)


def is_glowing_ocean_topic(topic: str) -> bool:
    """Only ocean/sea bioluminescence, not ordinary waves or reflections."""
    t = words(topic)
    return (bool(t & {"ocean", "sea", "meer"}) and
            bool(t & {"glow", "glowing", "bioluminescence", "leuchtet",
                       "glows", "leuchten"}) and
            bool(t & {"blue", "night", "blau", "nachts", "bioluminescence"}))


def bioluminescence_visible_in_metadata(metadata: str) -> bool:
    """Independent provider terminology is necessary, not proof of pixels."""
    value = " ".join(str(metadata).casefold().replace("-", " ").split())
    return any(term in value for term in (
        "bioluminescen", "bioluminescent", "glowing plankton",
        "glowing ocean", "glowing sea", "blue glowing waves",
        "blue glowing water", "plankton glow", "sea sparkle", "glowing noctiluca",
        "glowing dinoflagellate", "ocean glowing",
        "sea glowing"))


def specific_stock_queries(topic, queries):
    """Avoid spending free provider quota on known inadmissible generic searches."""
    if human_running_topic(topic):
        filtered=[q for q in queries if running_query(q)]
        filtered.extend(("runner","person running","jogging outdoors"))
    elif polar_bear_topic(topic):
        filtered=[q for q in queries if {"polar","bear"}<=words(q)]
        filtered.extend(("polar bear","polar bear walking","polar bear close up","polar bear swimming"))
    elif is_glowing_ocean_topic(topic):
        filtered = [q for q in queries if bioluminescence_visible_in_metadata(q)]
        filtered.extend(("noctiluca sea sparkle", "bioluminescent dinoflagellates",
                         "glowing plankton ocean"))
    elif is_black_sand_topic(topic):
        filtered = [q for q in queries if "black sand" in q.casefold()
                    or "black volcanic sand" in q.casefold()]
        filtered.extend(("black sand beach", "black volcanic sand", "black sand waves"))
    else:
        from curiosity_reference_dossiers import exact_kind
        if exact_kind(topic) == "dream_forgetting":
            filtered = [q for q in queries if words(q) & {"sleep", "sleeping", "bed", "waking", "asleep"}]
            filtered.extend(("person sleeping in bed", "person waking up in bed", "sleeping person close up"))
        else:
            return queries
    return list(dict.fromkeys(filtered))


def is_sudden_volcano_eruption_topic(topic: str) -> bool:
    """Only the explainer about a sudden explosive volcanic eruption."""
    t = words(topic)
    return (bool(t & {"volcano", "volcanoes"}) and
            bool(t & {"erupt", "erupts", "eruption"}) and
            bool(t & {"suddenly", "sudden"}) and
            not t & {"island", "underwater", "ocean", "sea"})


def explosive_volcano_evidence_in_metadata(value: str) -> bool:
    """Independent stock title/source clue for a VISIBLE dramatic last shot.

    This is only a preflight necessary-condition test. A live CLIP comparison
    still checks the video crop for a dark ash plume / actual eruption.
    """
    raw = str(value or "").casefold().replace("-", " ").replace("_", " ")
    import re
    terms = set(re.findall(r"[a-z]+", raw))
    return bool(terms & {"erupting", "eruption", "exploding",
                         "explosive", "explosion", "ash", "plume",
                         "blast", "fountain", "lava"})


def explosive_volcano_last_shot_prompts():
    return {
        "subject": "active_volcanic_eruption",
        "positive": ("A real volcanic eruption with bright erupting lava "
                     "and thick smoke or ash billowing from an active crater."),
        "negatives": (
            "A calm green mountain with wispy mist or fog and no eruption.",
            "A distant rocky mountain slope surrounded by clouds with no molten lava.",
        ),
    }


def is_steel_ship_floating_topic(topic: str) -> bool:
    """Narrow scope: a flotation explainer, not shipwrecks or submarines."""
    terms = words(topic)
    return ((bool(terms & {"steel", "stahl", "stahlschiff"}) or
             bool(re.fullmatch(r"\s*(?:why do ships float|how do ships float|warum schwimmen schiffe|wie schwimmen schiffe)\s*[?!.]?\s*", str(topic).casefold())))
            and bool(terms & {"ship", "schiff", "schiffe", "stahlschiff", "stahlschiffe"})
            and bool(terms & {"float", "floating", "floats", "schwimmen", "schwimmt"})
            and not terms & {"submarine", "wreck", "sink", "sinking", "capsize"})


def contradicts_floating_ship(topic: str, candidate_description: str) -> bool:
    """Reject clearly non-floating ships using independent provider metadata.

    Never infer the status of an unlabeled ship from filename alone.
    This rejects explicit wreck/beached/drydock stock, irrespective of its
    aesthetic score, for a subject that is about ships *afloat*.
    """
    if not is_steel_ship_floating_topic(topic):
        return False
    text = str(candidate_description or "").casefold().replace("-", " ").replace("_", " ")
    return bool(re.search(
        r"\b(abandoned|beached|shipwreck|shipwrecked|wrecked|wreckage|"
        r"dry\s*dock|grounded vessel|stranded ship)\b", text))


def opening_subject_prompts(topic: str, *, theme_only=False):
    """Positive/negative captions for a comparative local CLIP opening screen.

    This is a *heuristic* object-prominence screen, not a detector or a
    promise of audience retention. Only clear filmable subjects are covered.
    The caller must check the actually rendered 9:16 crop, not full landscape.
    """
    t = words(topic)
    # Ordinary educational montages illustrate the main subject, not a
    # literal event asserted by every sentence. The exact-event contract
    # remains unchanged for legacy/event-specific callers.
    if theme_only:
        from question_grounding import animal_subjects
        animals=animal_subjects(topic)
        if animals=={"whale"}:
            return {"subject":"whale","positive":"A real recognizable whale swimming, surfacing or resting in seawater.",
                    "negatives":("Empty ocean without a whale.","A dolphin or shark instead of a whale.")}
        if animals=={"turtle"}:
            return {"subject":"turtle","positive":"A real recognizable turtle or tortoise, on land or in water.",
                    "negatives":("An empty landscape or aquarium without a turtle.","A lizard or other unrelated animal.")}
        if t & {"volcano","volcanic","lava"}:
            return {"subject":"volcano","positive":"Real recognizable volcanic terrain, crater, lava or active volcano.",
                    "negatives":("An unrelated ordinary landscape or city.","An animation or artificial lava lamp.")}
        if t & {"mirror","mirrors","spiegel","badezimmerspiegel"}:
            return {"subject":"bathroom_mirror","positive":"A real bathroom mirror, clear or covered in condensation.",
                    "negatives":("An empty bathroom without a mirror.","A person writing on a transparent board.")}
        if t & {"wave"} and not is_glowing_ocean_topic(topic):
            return {"subject":"wave","positive":"Real ocean waves, swell or surf moving across seawater.",
                    "negatives":("An unrelated indoor room or artificial animation.","A dry landscape without water.")}
    # Production #92: the middle mirror scene passed because the original
    # topic-level subject classifier had no bathroom/mirror rule. A palm tree
    # is NOT a fogged mirror; compare real portrait frames for every scene.
    if t & {"mirror", "mirrors", "spiegel", "badezimmerspiegel"}:
        return {
            "subject": "bathroom_mirror",
            "positive": (
                "A real bathroom mirror made of reflective glass, fogged "
                "with water droplets or condensation, visibly filling the frame."),
            "negatives": (
                "Palm trees and a sunny tropical beach outdoors.",
                "A forest with green plants and a sunny landscape.",
                "An empty bathroom with a shower but no visible mirror.",
            ),
        }
    if t & {"ocean", "sea"} and t & {"glow", "glowing", "blue", "bioluminescence"} and t & {"glow", "glowing", "bioluminescence"}:
        return {
            "subject": "blue_bioluminescent_water",
            "positive": "Real sea waves glowing bright electric blue at night, bioluminescent water shining along the dark shore.",
            "negatives": (
                "Ordinary unlit black ocean waves under the night sky.",
                "Daytime sea waves and reflections from the cloudy sky.",
            ),
        }
    if ("northern" in t and "light" in t) or t & {"aurora", "polarlichter", "polarlicht", "nordlichter", "nordlicht"}:
        return {
            "subject": "visible_aurora",
            "positive": "Bright green colorful aurora borealis curtains clearly moving across the dark night sky.",
            "negatives": (
                "Ordinary dark starry night sky without colorful glowing lights.",
                "A cloudy twilight sky with mountains and no aurora.",
            ),
        }
    if is_steel_ship_floating_topic(topic):
        return {
            "subject": "floating_cargo_ship",
            "positive": "A large cargo container ship prominently visible on the water, filling the camera frame.",
            "negatives": (
                "A wide empty seascape with blue waves, a horizon and cloudy sky.",
                "An empty port waterfront showing the ocean without a vessel.",
                # V5 #106 picked container stacks/gantry cranes instead of
                # an actually visible floating ship in the portrait crop.
                "An aerial view of stacked shipping containers at a large "
                "container terminal, many cranes and warehouses, no ship.",
                "Dockyard cranes, container yard and busy industrial harbor "
                "seen from above, with no boat or vessel in the foreground.",
            ),
        }
    categories = [
        ({"lightning"}, "lightning",
         "A bright visible bolt of lightning striking in a stormy sky.",
         "Dark gray storm clouds moving across the sky without a lightning flash."),
        ({"volcano", "volcanic", "lava"}, "volcano",
         "A clearly visible volcano eruption, red lava flowing from the crater.",
         "An ordinary rocky mountain landscape with blue sky."),
        ({"iceberg"}, "iceberg",
         "An enormous white iceberg floating clearly visible in dark blue seawater.",
         "A ship or boat in the foreground with water but no clearly visible iceberg."),
        ({"meteor", "meteorite"}, "meteor",
         "A bright meteor fireball with a glowing trail in the night sky.",
         "A dark starry sky with no visible moving fireball."),
        ({"turtle"}, "sea_turtle",
         "A sea turtle clearly visible underwater, swimming near the camera.",
         "A blue underwater ocean scene with only water and coral reef."),
        ({"jellyfish"}, "jellyfish",
         "A clearly visible real jellyfish with a translucent bell and tentacles underwater.",
         "An empty aquarium, ordinary fish or concert stage without a jellyfish."),
        ({"penguin"}, "penguin",
         "Real penguin birds clearly visible standing or moving together.",
         "An empty snowy landscape, ice or ocean without penguins."),
        ({"shark"}, "shark",
         "A large shark prominently visible underwater swimming through blue water.",
         "An empty underwater blue ocean environment without animals."),
        ({"whale"}, "whale",
         "A very large whale visibly breaching the sea surface with a splash.",
         "An empty ocean surface covered in waves and white sea foam."),
        ({"waterfall"}, "waterfall",
         "A tall beautiful waterfall clearly visible with moving water or ice.",
         "A rocky mountain landscape and forest without waterfalls."),
        ({"wave"}, "wave",
         "A huge breaking ocean wave with towering white surf filling the frame.",
         "Calm flat open sea under a blue sky with a distant horizon."),
        ({"ship"}, "ship",
         "A large ship clearly visible sailing on the sea, filling much of the frame.",
         "A wide open empty sea horizon under a cloudy sky."),
    ]
    for triggers, name, positive, negative in categories:
        if t & triggers:
            return {
                "subject": name, "positive": positive, "negatives": (negative,)
            }
    return None


def physical_component_plans(topic: str):
    """Concrete equipment and related infrastructure, not invented events.
    Reusable stock vocabulary for physical technology/documentary subjects.
    Only activate a family when its identifying terms occur in the topic.
    Each plan must still pass real-frame relevance and license checks.
    """
    if named_animal_terms(topic):
        return []
    raw=str(topic).casefold()
    if not re.search(r"\b(?:fiber|fibre|fibers|fibres|glasfaser)\b",raw):
        return []
    if not re.search(r"\b(?:optic|optics|optical|glasfaser)\b",raw):
        return []
    pairs=(
        ("fiber optic cable","fiber optic cable"),
        ("fiber optic cable","fibre optic cable"),
        ("optical fiber","optical fibre"),
        ("fiber optic strands","glowing fiber optic strands"),
        ("fiber optic connector","optical fiber connector"),
        ("fiber optic splicer","fiber optic fusion splicer"),
        ("fiber optic patch panel","fiber optic patch panel"),
        ("fiber optic cable reel","fiber optic cable reel"),
        ("fiber optic cable","fiber optic cable installation"),
        ("optical fiber","optical fiber light demonstration"),
        ("fiber optic cable","fiber optic cable manufacturing"),
    )
    return [dict(main_character="",object=obj,action="ambient",location="",time="",
                 visual_search_query=query) for obj,query in pairs]


def literal_topic_plans(topic: str):
    """Last-resort search vocabulary for subjects outside the fixed lexicon.
    A query is not proof: every downloaded interval still needs frame QA.
    """
    from autonomous_visual_focus import family,plans
    from autonomous_shorts import enabled as autonomous_enabled
    if autonomous_enabled() and family(topic):
        return plans(topic)
    if named_animal_terms(topic):
        return []
    tokens = re.findall(r"[a-zäöüß]+", str(topic).casefold())
    ignored = STOP | {"get","got","work","works","happen","happens","attract",
                      "attracts","carry","move","moves","cause","causes","form",
                      "forms","show","shows","make","makes","does","occur",
                      "occurs","entsteht","entstehen","funktioniert","warum",
                      "wie","was","die","der","das","und","sich","ist","sind"}
    groups, current = [], []
    for token in tokens + [""]:
        if len(token) < 3 or token in ignored:
            if current:
                groups.append(current)
            current = []
        else:
            current.append(token)
    phrases = []
    for group in groups:
        if len(group) >= 3:
            phrases.extend(" ".join(group[i:i+3]) for i in range(len(group)-2))
        if len(group) > 1:
            phrases.extend(" ".join(group[i:i+2]) for i in range(len(group)-1))
        phrases.extend(group)
    rows = []
    for obj in dict.fromkeys(phrases):
        if camera_only_subject(obj) or not related_to_topic(topic,obj,obj):
            continue
        for query in (obj, obj+" close up", obj+" real footage"):
            rows.append(dict(main_character="", object=obj, action="ambient",
                             location="", time="", visual_search_query=query))
        if len(rows)>=15:
            break
    return rows


def fallback_subject_plans(topic: str):
    """Literal visible subjects only; a fallback is a search, not an approval."""
    if (is_black_sand_topic(topic) or is_glowing_ocean_topic(topic)
            or is_lava_ocean_topic(topic)):
        return deterministic_stock_shots(topic)
    from question_grounding import animal_subjects, research_family
    if research_family(topic) in {"autumn_leaf_color", "lunar_red", "mantis_light", "fungal_ant"}:
        return deterministic_stock_shots(topic)
    animals = animal_subjects(topic)
    visible = animals or (subject_terms(topic) & (FILMABLE_SUBJECTS-ANIMAL_SUBJECTS))
    return [dict(main_character="", object=obj, action="ambient", location="", time="",
                 visual_search_query=query)
            for obj in sorted(visible)
            for query in (obj, obj + " close up", obj + " natural footage")
            if related_to_topic(topic, obj, query)]


def deterministic_stock_shots(topic: str):
    """Grounded seed shots prevent a nonsense/empty LLM reply from ending work
    *before searching the providers*. Never assert footage was found here.

    The high-specificity phrase is kept in each query: do not replace aurora
    with unrelated sky shots or black sand with arbitrary beaches.
    """
    import os
    if os.getenv("PURFFLE_V914_NEW_BATCH")=="1":
        from v914_topics import short_plans
        batch_plans=short_plans(topic)
        if batch_plans:
            return batch_plans
    from autonomous_visual_focus import family,plans
    from autonomous_shorts import enabled as autonomous_enabled
    if autonomous_enabled() and family(topic):
        return plans(topic)
    from shorts_source_preview import visual_plans
    retry_plans=visual_plans(topic)
    if retry_plans:
        return retry_plans
    t = words(topic)
    from question_grounding import research_family
    family = research_family(topic)
    if human_running_topic(topic):
        choices=[("runner",q) for q in (
            "person running outdoors","runner jogging","athlete running track",
            "runner close up","runner in park","marathon runner","runner","jogging")]
    elif soccer_curve_topic(topic):
        choices=[("soccer ball",q) for q in (
            "soccer free kick","soccer player kicking ball","soccer ball goal shot",
            "soccer ball close up","soccer training kicking ball","soccer goalkeeper saving shot","soccer ball")]
    elif polar_bear_topic(topic):
        choices=[("polar bear",q) for q in ("polar bear","polar bear walking","polar bear close up","polar bear swimming")]
    elif family == "autumn_leaf_color":
        choices = [("autumn leaves",q) for q in ("autumn leaves","colorful autumn foliage","red maple leaves","yellow autumn leaves","fall leaves falling","autumn trees orange foliage")]
    elif family == "lunar_red":
        choices = [("moon", q) for q in ("total lunar eclipse blood moon", "red moon lunar eclipse timelapse",
                   "copper red eclipsed moon", "blood moon telescope footage")]
    elif family == "giraffe_drinking":
        choices = [("giraffe", q) for q in ("giraffe drinking water", "giraffe bends down waterhole",
                   "giraffe raises head after drinking", "giraffe close up neck")]
    elif "zebra" in t:
        choices = [("zebra", q) for q in ("zebra", "zebra close up", "zebra stripes", "zebras walking", "zebra herd")]
    elif "dolphin" in t or "delfin" in t:
        choices = [("dolphin", q) for q in ("dolphin jumping", "dolphin leaping", "dolphin underwater",
                    "dolphin close up", "dolphin swimming", "dolphin")]
    elif family == "cat_eyeshine":
        choices = [("cat", q) for q in ("cat glowing eyes night", "cat eyeshine dark", "cat eyes low light", "cat eyes close up")]
    elif family == "flamingo_balance":
        choices = [("flamingo", q) for q in ("flamingo standing one leg", "flamingo in shallow water",
                   "flamingo close up", "flamingos standing", "flamingo resting", "flamingo flock")]
    elif is_lava_ocean_topic(topic):
        # #77 incorrectly picked four generic ocean clips; the visual hook
        # must show lava/volcanic activity or fail before spending on voice.
        choices = [
            ("lava", "lava flowing into ocean"),
            ("lava", "lava ocean entry"),
            ("lava", "volcanic lava coastline"),
            ("volcano", "lava sea steam eruption"),
            ("lava", "lava flow near water"),
            ("volcano", "volcano lava eruption"),
            ("lava", "molten lava flow"),
        ]
    elif is_glowing_ocean_topic(topic):
        # Production #85 selected plain "underwater sea" as alleged blue
        # bioluminescence. Never search generic daytime or dark water as
        # though it showed glowing plankton.
        choices = [
            ("ocean", "bioluminescent ocean waves"),
            ("ocean", "glowing ocean blue night"),
            ("ocean", "bioluminescence glowing sea"),
            ("ocean", "glowing plankton ocean"),
            ("ocean", "blue glowing waves beach"),
            ("ocean", "noctiluca sea sparkle"),
            ("ocean", "bioluminescent dinoflagellates"),
        ]
    elif ("northern" in t and "light" in t) or t & {"aurora", "polarlichter", "polarlicht", "nordlichter", "nordlicht"}:
        choices = [
            ("aurora", "aurora borealis"),
            ("aurora", "northern lights timelapse"),
            ("aurora", "aurora night sky"),
            ("aurora", "aurora over mountains"),
            ("aurora", "green northern lights"),
        ]
    elif 'mantis' in t and 'shrimp' in t:
        choices = [('mantis shrimp',q) for q in ('mantis shrimp underwater','peacock mantis shrimp','mantis shrimp close up','stomatopod underwater')]
    elif t & {'ant'} and any(x in topic.casefold() for x in ('fungus','fungal','zombie','ophiocordyceps')):
        choices = [('ant',q) for q in ('carpenter ant macro','ant crawling leaf','ant close up','ants climbing plant')]
    elif ("space" in t and "telescope" in t) or t & {"weltraumteleskop","weltraumteleskope"}:
        choices = [("space telescope",q) for q in ("Hubble Space Telescope servicing","James Webb Space Telescope assembly",
                   "Hubble telescope deployment","Webb telescope mirror testing","space telescope hardware","space telescope")]
    elif t & {"landslide","erdrutsch","erdrutsche"}:
        choices = [("landslide",q) for q in ("landslide","landslide slope","landslide aftermath","rockslide landslide")]
    elif t & {"geyser", "geysir", "geysire"}:
        choices = [("geyser", q) for q in ("geyser erupting", "geyser steam water",
                   "geothermal geyser", "geyser eruption close up")]
    elif t & {"octopus", "oktopus", "oktopusse", "krake", "kraken"}:
        choices = [("octopus", q) for q in ("octopus underwater", "octopus swimming",
                   "octopus tentacles close up", "octopus on ocean floor")]
    elif "lightning" in t and "thunder" in t:
        # Filmable lightning, not random generic storm scenery or an
        # impossible visual representation of the speed of sound.
        choices = [
            ("lightning", "lightning storm"),
            ("lightning", "lightning strikes night sky"),
            ("lightning", "lightning flashes thunderstorm"),
            ("lightning", "lightning clouds night"),
            ("lightning", "thunderstorm lightning"),
        ]
    elif is_steel_ship_floating_topic(topic):
        # #84: generic "ship outdoors" ranked a mostly-empty seascape first,
        # then an abandoned shipwreck. Search for a visible FLOATING vessel.
        choices = [
            ("ship", "cargo ship sailing at sea"),
            ("ship", "container ship floating water"),
            ("ship", "cargo freighter side view waterline"),
            ("ship", "container ship moving ocean"),
            ("ship", "large cargo ship harbor"),
            ("ship", "ship hull ocean side view"),
            ("ship", "loaded container ship sailing"),
        ]
    elif "whale" in t and (t & {"jump", "leap", "breach", "breaching"}):
        choices = [
            ("whale", "whale breaching ocean"),
            ("whale", "humpback whale jumping"),
            ("whale", "whale jumping sea"),
            ("whale", "humpback whale surface"),
            ("whale", "whale ocean close up"),
        ]
    elif "shark" in t:
        choices = [
            ("shark", "shark swimming underwater close up"),
            ("shark", "shark swimming ocean"),
            ("shark", "shark underwater"),
            ("shark", "shark close up sea"),
        ]
    elif "volcano" in t and not "island" in t:
        choices = [
            ("volcano", "volcano erupting lava"),
            ("lava", "molten lava flow volcano"),
            ("volcano", "volcano eruption close up"),
            ("volcano", "volcano explosive eruption ash plume"),
            ("volcano", "volcano aerial eruption"),
        ]
    elif "iceberg" in t:
        choices = [
            ("iceberg", "iceberg floating ocean"),
            ("iceberg", "iceberg drifting sea"),
            ("glacier", "glacier ice calving"),
            ("iceberg", "iceberg sea aerial"),
            ("iceberg", "iceberg breaking ice"),
        ]
    elif "meteor" in t or "meteorite" in t:
        # Actual meteors only: not CGI or unrelated generic night skies.
        choices = [
            ("meteor", "meteor night sky"),
            ("meteor", "meteor fireball night"),
            ("meteor", "meteor shower night"),
            ("meteor", "meteor entering atmosphere"),
            ("meteor", "shooting star meteor"),
        ]
    elif "turtle" in t:
        # Real sea-turtle footage is illustrative, not evidence of sleeping.
        choices = [
            ("turtle", "sea turtle underwater"),
            ("turtle", "sea turtle swimming"),
            ("turtle", "turtle underwater ocean"),
            ("turtle", "sea turtle close up"),
            ("turtle", "marine turtle diving"),
        ]
    elif is_black_sand_topic(topic):
        choices = [
            ("sand", "black sand beach"),
            ("sand", "black volcanic sand"),
            ("beach", "black sand coastline"),
            ("beach", "black sand waves"),
            ("sand", "black sand shore"),
        ]
    elif ("mirror" in t or "badezimmerspiegel" in t or "spiegel" in t) and (
            "beschlägt" in t or "fog" in t or "foggy" in t or "bathroom" in t):
        choices = [
            ("mirror", "foggy bathroom mirror"),
            ("mirror", "bathroom mirror steam"),
            ("mirror", "wiping foggy mirror"),
            ("shower", "hot shower bathroom"),
            ("mirror", "bathroom mirror condensation"),
            ("shower", "water running shower"),
        ]
    elif ("volcano" in t or "volcanic" in t) and "island" in t:
        # Distinguish an island forming from the unrelated phenomenon of
        # volcanic lightning (old generic fallback misled #71 narration).
        choices = [
            ("volcano", "volcano erupting"),
            ("lava", "volcanic lava"),
            ("island", "volcanic island coastline"),
            ("volcano", "volcano landscape"),
            ("lava", "lava flow ocean coast"),
        ]
    elif "hurricane" in t or "cyclone" in t:
        # Actual cyclone imagery is searched *before* ordinary scenery, which
        # is then only supporting B-roll, not a claim to show the storm's eye.
        choices = [
            ("hurricane", "hurricane satellite clouds"),
            ("hurricane", "hurricane storm footage"),
            ("cyclone", "tropical cyclone satellite"),
            ("hurricane", "hurricane eyewall clouds"),
            ("hurricane", "hurricane over ocean"),
            ("storm", "tropical storm ocean waves"),
        ]
    else:
        # Generic subject-driven query generation across many natural topics.
        # No new science or event claims; topic concepts themselves remain.
        concepts = [name for name, synonyms in ALIASES.items()
                    if words(name) & t]
        if concepts:
            primary = concepts[0]
            phrases = [f"{primary} nature", f"{primary} close up",
                       f"{primary} landscape", f"{primary} footage"]
        else:
            # For filmable subjects outside the curated documentary vocabulary,
            # query the named subject itself before asking Groq for alternatives.
            # Reject opaque/abstract words instead of choosing random stock.
            title_words = re.findall(r"[a-zäöüß]+", str(topic).casefold())
            primary = None
            allowed = (FILMABLE_SUBJECTS-ANIMAL_SUBJECTS) | named_animal_terms(topic)
            for raw in title_words:
                primary = GERMAN_FILMABLE.get(raw)
                if primary and primary in allowed:
                    break
                primary = None
                variants = sorted(words(raw) & allowed)
                if variants:
                    primary = variants[0]
                    break
            if not primary:
                return []
            phrases = [f"{primary} footage", f"{primary} close up",
                       f"{primary} outdoors", f"{primary} documentary"]
        choices = [(primary, q) for q in phrases]
    return [dict(main_character="", object=obj, action="ambient",
                 location="", time="", visual_search_query=query)
            for obj, query in choices]
