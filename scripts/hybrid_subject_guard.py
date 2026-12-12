"""Narrow, multi-frame subject checks for observed Hybrid false positives.

No extra model dependency. Scores are comparative, not calibrated probabilities.
Optional single-frame captions can corroborate a clear conflict, never certify motion.
"""
import re
import math

PROFILES = {
    "seal": {
        "positive": ("A clearly visible true seal with no external ear flaps, in real camera footage.", "A real grey seal or harbor seal with a rounded head, swimming or resting."),
        "negative": ("A sea lion with visible external ear flaps and long front flippers.", "A fur seal or walrus, not a true seal.", "Empty water or an unrecognizable distant animal."),
        "caption_positive": r"\b(?:grey seals?|gray seals?|harbou?r seals?|true seals?|seals?)\b",
        "caption_negative": r"\b(?:sea[ -]?lions?|fur seals?|walrus(?:es)?)\b",
    },
    "zebra": {
        "positive": ("A clearly visible real zebra with black and white striped fur.", "Real zebras with unmistakable striped bodies in a natural setting."),
        "negative": ("A herd of ordinary horses with no black and white stripes.", "Sheep or goats grazing in a pasture.", "Elk or deer with antlers.", "A distant landscape with tiny indistinguishable animals."),
        "caption_positive": r"\b(?:zebras?|striped equids?)\b",
        "caption_negative": r"\b(?:horses?|sheep|goats?|elk|deer|cattle|cows?)\b",
    },
    "dolphin": {
        "positive": ("Clearly visible real dolphins with identifiable curved dorsal fins and slender bodies.", "A close or medium view of a dolphin swimming or leaping in seawater."),
        "negative": ("A large sperm whale or humpback whale swimming.", "An ordinary shark or fish.", "A distant aerial view of grey ocean water with tiny indistinct shapes.", "Empty ocean surface with ripples and no discernible marine animal."),
        "caption_positive": r"\b(?:dolphins?|porpoises?)\b",
        "caption_negative": r"\b(?:sperm whale|humpback whale|blue whale|sharks?|empty ocean)\b",
    },
    "cat_eyeshine": {
        "positive": ("A real domestic cat in darkness with visibly bright reflective glowing pupils.", "A cat at night with two luminous reflective eyes."),
        "negative": ("A domestic cat with ordinary non-glowing eyes in daylight.", "A sleeping cat with closed eyes.", "A road reflector or artificial light without a cat."),
        "caption_positive": r"\b(?:glowing eyes|reflective eyes|eyeshine|eyes glow|eyes glowing|eyes shine|luminous eyes)\b",
        "caption_negative": r"\b(?:daylight|closed eyes|road reflector|street light|sleeping cat)\b",
    },
    "flamingo": {
        "positive": ("A real pink flamingo with long legs and a curved bill.", "Real flamingos standing or wading in water."),
        "negative": ("A duck, swan or other waterbird without flamingo features.", "An empty pond or vegetation without a flamingo.", "A diagram or illustration of a bird."),
        "caption_positive": r"\bflamingos?\b",
        "caption_negative": r"\b(?:ducks?|swans?|geese|goose|diagram|illustration)\b",
    },
    "flamingo_one_leg": {
        "positive": ("A real flamingo standing on one visible supporting leg, its other leg tucked up.", "A pink flamingo resting balanced on one leg."),
        "negative": ("A flamingo walking or standing on both legs.", "A duck or other waterbird.", "A closeup of a flamingo head with no visible legs."),
        "caption_positive": r"\b(?:one leg|one-legged|single leg)\b",
        "caption_negative": r"\b(?:both legs|two legs|walking|duck|swan)\b",
    },
    "mantis_shrimp": {
        "positive": ("A real mantis shrimp (stomatopod) underwater with stalked eyes and raptorial front limbs.",
                     "A real peacock mantis shrimp on the seabed."),
        "negative": ("A jellyfish drifting in seawater.", "Ice cubes or bubbles in water.",
                     "An ordinary fish, prawn or lobster, not a mantis shrimp."),
        "caption_positive": r"\b(?:mantis shrimp|stomatopod|peacock mantis|fangschreckenkrebs)\b",
        "caption_negative": r"\b(?:jellyfish|sea jelly|ice cubes?|icy water|ice water|fish|lobster|prawn|krill)\b",
    },
    "zombie_ant": {
        "positive": ("A real ant with six legs and elbowed antennae crawling on a leaf.",
                     "A real ant infected by Ophiocordyceps fungus on vegetation."),
        "negative": ("A woodpecker or other bird on a tree.", "A spider or beetle rather than an ant.",
                     "An empty forest or a mushroom without an ant."),
        "caption_positive": r"\b(?:ants?|carpenter ants?)\b",
        "caption_negative": r"\b(?:woodpeckers?|birds?|spiders?|beetles?|butterfl(?:y|ies)|moths?)\b",
    },
    'ocean_glow': {
        'positive': ('Real blue bioluminescent plankton visibly glowing in dark seawater.', 'Real blue luminous waves on a beach at night.'),
        'negative': ('Ordinary ocean waves in daylight.', 'Dark ocean waves with no visible blue light.', 'A blue lit swimming pool or blue reflected artificial light.'),
        'caption_positive': r'\b(?:bioluminescen\w*|glowing waves|glowing water|glowing plankton)\b',
        'caption_negative': r'\b(?:daylight|sunlit|swimming pool|artificial light)\b',
    },
    'lava_ocean': {
        'positive': ('Real molten lava flowing into the sea at the coastline with steam.', 'A volcanic coastline with flowing hot red lava and seawater.'),
        'negative': ('Ocean waves on dark rocks with no molten lava.', 'An inland volcano with no sea or coastline.', 'A lava lamp or animated lava.'),
        'caption_positive': r'\b(?:lava|molten rock)\b',
        'caption_negative': r'\b(?:lava lamp|animation|inland volcano)\b',
    },
    'aurora': {
        'positive': ('Real bright green aurora borealis curtains in a night sky.', 'Real luminous northern lights bands across the stars.'),
        'negative': ('A normal starry night sky without aurora.', 'A sunset or sunrise over mountains.', 'Artificial neon lights or colored clouds.'),
        'caption_positive': r'\b(?:aurora|northern lights)\b',
        'caption_negative': r'\b(?:sunset|sunrise|neon light|artificial light)\b',
    },
    'octopus': {
        'positive': ('A real octopus underwater with eight flexible arms and suckers.', 'A real octopus crawling over the ocean floor.'),
        'negative': ('A fish with fins and scales.', 'A cuttlefish with an elongated body and lateral fins.', 'A squid swimming with long tentacles and fins.'),
        'caption_positive': r'\b(?:octopus|octopuses)\b',
        'caption_negative': r'\b(?:fish|cuttlefish|squid)\b',
    },
    "space_telescope": {
        "positive": ("Real space telescope hardware, an orbital observatory with a visible optical mirror or spacecraft telescope.",
                     "Real Hubble or James Webb space telescope during assembly, servicing or spaceflight."),
        "negative": ("A ground based radio telescope dish or antenna in a field.", "A rocket launch without a visible telescope.",
                     "An exterior drone view of a research institute or office building.", "A press conference, diagram or computer animation."),
        "caption_positive": r"\b(?:space telescope|orbital telescope|hubble(?: space telescope)?|james webb(?: space telescope)?|jwst|neowise telescope)\b",
        "caption_negative": r"\b(?:radio telescope|radio antenna|satellite dish|observatory dish|ground.based telescope|rocket launch|office building|research institute|drone footage|press conference|animation|diagram|poster|banner|flagpole|signboard)\b",
        "strict_caption": True,
    },
    "polar_bear": {
        "positive":("A real white polar bear, Ursus maritimus, walking, swimming or resting.",
                    "A clearly recognizable polar bear in live action footage."),
        "negative":("A brown or grizzly bear.","An American or Asian black bear.",
                    "An empty snowy landscape or white plush toy."),
        "caption_positive":r"\b(?:polar bears?|white bears?)\b",
        "caption_negative":r"\b(?:brown bear|grizzly|black bear|panda|plush|toy bear)\b",
    },
    'geyser': {
        'positive': ('A natural geothermal geyser shooting hot water and steam from the ground.', 'A steaming natural geyser pool at a geothermal site.'),
        'negative': ('Rain droplets on a window or glass.', 'A waterfall or ordinary river.', 'A manmade fountain or sprinkler.'),
        'caption_positive': r'\b(?:geyser|geothermal vent|geothermal pool)\b',
        'caption_negative': r'\b(?:rain|window|glass|waterfall|sprinkler|manmade fountain)\b',
    },
    "mirror_condensation": {
        "positive": ("A real fogged bathroom mirror covered in condensation droplets.",
                     "A real bathroom mirror with visible steam or a hand wiping condensation."),
        "negative": ("A hand drawing letters with a marker on a glass board or screen.",
                     "A person holding a pen and writing on a transparent board.",
                     "A clear mirror or unrelated glass surface without condensation."),
        "caption_positive": r"\b(?:fogged mirror|foggy mirror|steamy mirror|condensation|water droplets|wiping.*mirror)\b",
        "caption_negative": r"\b(?:marker|writing on a board|writing.*word|writing.*screen|pen.*writing)\b",
    },
    "black_sand": {
        "positive": ("A real beach covered in fine black volcanic sand.",
                     "Ocean waves washing onto a dark black sandy shore."),
        "negative": ("A beach covered in rounded pebbles and stones rather than sand.",
                     "A pale beige or golden sandy beach.",
                     "A rocky coastline without a visible black sand beach.",),
        "caption_positive": r"\b(?:black sand|dark sand|black sandy|dark sandy|black volcanic sand)\b",
        "caption_negative": r"\b(?:pebbles?|golden sand|white sand|beige sand|rocky coast|rounded stones|coastal road|rugged.*rocky)\b",
    },
    "autumn_leaf_color": {
        "positive": ("Real autumn foliage with clearly visible yellow, orange or red leaves.",
                     "Colorful autumn leaves on trees, on the ground, or falling through the air."),
        "negative": ("A waterfall in a lush green forest with no visible autumn foliage.",
                     "A summer forest of green trees with no yellow orange or red leaves.",
                     "A river or mountain landscape without colorful autumn leaves."),
        "caption_positive": r"\b(?:autumn|fall foliage|yellow leaves|orange leaves|red leaves|colorful leaves|golden leaves|golden foliage)\b",
        "caption_negative": r"\b(?:waterfalls?|lush green|green forest|green foliage|summer forest)\b",
    },
    "cat_staring": {
        "positive": ("A real video frame of a domestic pet cat.",
                     "A house cat or kitten looking around."),
        "negative": ("A wild tiger with striped fur.",
                     "A lion or other large wild feline.",
                     "A leopard, jaguar or cheetah in the wild.",
                     "An empty street, balcony, parking area or building without a recognizable pet cat."),
        "caption_positive": r"\b(?:cat|cats|kitten|kittens|feline pet)\b",
        "caption_negative": r"\b(?:tigers?|lions?|leopards?|jaguars?|cheetahs?|cougars?|pumas?|panthers?|lynx|big cats?)\b",
    },
    "dream_forgetting": {
        "positive": ("A real person sleeping or resting with eyes closed in bed.",
                     "A person waking from sleep in bed, opening eyes or stretching."),
        "negative": ("A person exercising with gym equipment or lifting weights.",
                     "A person working at a desk or walking outdoors.",
                     "An awake person sitting in a gym or office or a speaker addressing a political rally."),
        "caption_positive": r"\b(?:sleep\w*|asleep|waking|wake up|bed|bedroom|nap(?:ping)?)\b",
        "caption_negative": r"\b(?:gym|exercise\w*|workout|weightlifting|leg press|treadmill|office|working at a desk|political event|political rally|podium|audience|standing on the stage|campaign rally)\b",
    },
}


# A coarse class is neither species proof nor an explicit wrong species.
# Keep actual lookalikes (e.g. raven vs crow) as negative evidence.
_BIRD_SPECIES = frozenset("penguin owl eagle crow raven flamingo hummingbird woodpecker duck swan goose parrot pelican stork sparrow peacock".split())
_FISH_SPECIES = frozenset("shark eel salmon tuna goldfish clownfish seahorse".split())

def broad_animal_labels(animal):
    if animal in _BIRD_SPECIES:
        return {"bird"}
    if animal in _FISH_SPECIES:
        return {"fish"}
    return set()

def profile_for(topic, *, opening=False,theme_only=False):
    from curiosity_reference_dossiers import exact_kind
    from topic_footage import is_black_sand_topic, is_glowing_ocean_topic, is_lava_ocean_topic, words
    terms = words(topic)
    normalized = str(topic).casefold()
    from autonomous_visual_focus import profile
    from autonomous_shorts import enabled as autonomous_enabled
    focused=profile(topic) if autonomous_enabled() else None
    if focused:
        return focused
    from question_grounding import research_family
    family = research_family(topic)
    from topic_footage import human_running_topic
    if human_running_topic(topic):
        return {"positive":("Real camera footage of a human runner jogging or running on a path or track.",
                            "A real athlete actively running, with visible running motion or stride."),
                "negative":("A person standing still or sitting.","A person walking casually, not running.",
                            "An empty road or landscape.","An animated runner, illustration or graphic."),
                "caption_positive":r"\b(?:running|runners?|jogging|joggers?|sprinting|marathon)\b",
                "caption_negative":r"\b(?:standing still|sitting|empty road|empty track|cartoon|animation)\b"}
    if (re.search(r"\b(?:autumn|fall|herbst)\b",normalized) and
            re.search(r"\b(?:leaves|leaf|foliage|blätter|laub)\b",normalized)):
        return PROFILES["autumn_leaf_color"]
    if family == "cat_eyeshine":
        return PROFILES["cat_eyeshine" if opening and not theme_only else "cat_staring"]
    if family == "flamingo_balance":
        return PROFILES["flamingo_one_leg" if opening and not theme_only else "flamingo"]
    if ({"mantis", "shrimp"} <= terms or "stomatopod" in terms
            or "fangschreckenkrebs" in normalized):
        return PROFILES["mantis_shrimp"]
    if (("ant" in terms or "ants" in terms or "ameise" in normalized)
            and re.search(r"zombie|fungus|fungal|ophiocordyceps|pilz", normalized)):
        return PROFILES["zombie_ant"]
    if is_glowing_ocean_topic(topic):
        return PROFILES['ocean_glow']
    if is_lava_ocean_topic(topic):
        if theme_only:
            return {"positive":("Real red molten lava flowing over volcanic rock.","A real volcanic eruption or lava field with visible hot molten rock."),
                    "negative":("Empty ocean waves without volcanic lava.","A lava lamp or animated lava."),
                    "caption_positive":r"\b(?:lava(?!\s+lamp)|molten rock|volcanic eruption)\b",
                    "caption_negative":r"\b(?:lava lamp|animation|empty ocean)\b"}
        return PROFILES['lava_ocean']
    if ('northern' in terms and 'light' in terms) or terms & {'aurora','polarlicht','polarlichter','nordlicht','nordlichter'}:
        return PROFILES['aurora']
    if terms & {'octopus','oktopus','oktopusse','krake','kraken'}:
        return PROFILES['octopus']
    if ({"space","telescope"} <= terms or "weltraumteleskop" in normalized):
        return PROFILES["space_telescope"]
    from topic_footage import polar_bear_topic
    if polar_bear_topic(topic):
        return PROFILES["polar_bear"]
    if terms & {'geyser','geysir','geysire'}:
        return PROFILES['geyser']
    if is_black_sand_topic(topic):
        return PROFILES["black_sand"]
    from fact_checked_topics import verified_documentary_kind
    if verified_documentary_kind(topic) == "mirror_condensation":
        if theme_only:
            return {"positive":("A real bathroom mirror with or without condensation.","A real mirror above a bathroom sink."),
                    "negative":("An empty bathroom without a mirror.","A hand writing on a transparent board with a marker."),
                    "caption_positive":r"\b(?:mirror|mirrors)\b",
                    "caption_negative":r"\b(?:marker|writing on a board|writing on a screen)\b"}
        return PROFILES["mirror_condensation"]
    existing = PROFILES.get(exact_kind(topic))
    if existing:
        return existing
    # All clearly named single-animal topics get an actual subject check,
    # rather than treating generic wildlife, herd or landscape as evidence.
    from question_grounding import animal_subjects
    animals = animal_subjects(topic)
    if len(animals) != 1:
        return None
    animal = next(iter(animals))
    if animal in PROFILES:
        return PROFILES[animal]
    from question_grounding import _ANIMALS
    other = sorted(_ANIMALS - animals)
    alternatives = [w for w in other if w != animal and w not in broad_animal_labels(animal)]
    irregular={"wolf":"wolves","mouse":"mice","goose":"geese","fly":"flies"}
    def noun_pattern(name):
        return "(?:"+re.escape(name)+r"(?:s|es)?"+("|"+irregular[name] if name in irregular else "")+")"
    return {
        "positive": (f"A clearly visible real {animal} in natural live action footage.", f"A recognizable {animal} in a close or medium view."),
        "negative": ("An empty natural landscape or water surface without a visible animal.", "A distant view with tiny unrecognizable animals.", f"An animal of a different species, not a {animal}."),
        "caption_positive": r"\b" + noun_pattern(animal) + r"\b",
        "caption_negative": r"\b(?:" + "|".join(noun_pattern(w) for w in alternatives if w!="fly") + r")\b",
        "generic_animal": True,
    }

def explicit_subject_metadata_conflict(topic, metadata):
    """Only explicit alternative subjects, not missing words or a low score."""
    profile=profile_for(topic,theme_only=True)
    if profile is not PROFILES["space_telescope"]:
        return False
    text=str(metadata).casefold()
    # A facility name is not an image of the instrument. A real instrument
    # being assembled inside a facility is still eligible for pixel checks.
    facility=re.search(r"\b(?:drone footage|aerial view|exterior)\b.{0,160}\b(?:institute|facility|building)\b",text)
    facility=facility or re.search(r"\bspace telescope science institute facility\b",text)
    ground=re.search(r"\b(?:radio telescope|radio antenna|ground.based telescope|satellite dish)\b",text)
    actual=re.search(r"\b(?:hubble|james webb|jwst|neowise|orbital telescope)\b",text)
    return bool(facility or (ground and not actual))

def animal_metadata_conflict(topic, metadata):
    """Explicit wrong species tags cannot be rescued by a generic herd score."""
    from autonomous_shorts import enabled as autonomous_enabled
    from autonomous_visual_focus import wrong_subject
    if autonomous_enabled() and wrong_subject(topic,metadata):
        return True
    from question_grounding import animal_subjects
    from topic_footage import words,polar_bear_topic
    if polar_bear_topic(topic):
        tags=words(metadata)
        return bool(tags & {"brown","grizzly","black","panda"}) and not {"polar","bear"}<=tags
    animals = animal_subjects(topic)
    if len(animals) != 1:
        return False
    animal = next(iter(animals))
    if animal not in {"zebra","dolphin","hummingbird","chameleon","crow"}:
        return False
    tags = words(metadata)
    alternatives = {"zebra":{"horse","sheep","goat","elk","deer","cow","cattle"},
                    "dolphin":{"whale","shark"},
                    "hummingbird":{"waterfall","drone","snowball","blossom","bloom","flower","tree","forest"},
                    "chameleon":{"snake","iguana","gecko","frog","robot"},
                    "crow":{"jackdaw","raven","magpie"}}[animal]
    acceptable = {animal} | ({"porpoise"} if animal=="dolphin" else set())
    return bool(tags & alternatives) and not bool(tags & acceptable)

def subject_too_small(match):
    """Use existing accepted detector boxes, when available, as a conservative
    visibility check. Unknown detector results are not fabricated evidence."""
    framing = match.get("object_framing") or {}
    boxes = framing.get("sampled_boxes") or []
    if len(boxes) < 2:
        return False
    areas = [max(0., b[2]-b[0])*max(0., b[3]-b[1]) for b in boxes if len(b)==4]
    return len(areas)>=2 and max(areas)<.022


def caption_state(profile, text):
    text = str(text).casefold()
    # Mixed or negated descriptions are ambiguous, not grounds to reject.
    if re.search(r"\b(?:not|no|without|unlike|looks like|possibly|perhaps|might)\b", text):
        return "uncertain"
    yes = bool(re.search(profile["caption_positive"], text))
    no = bool(re.search(profile["caption_negative"], text))
    if no and (not yes or "big cat" in text):
        return "contradicted"
    return "corroborated" if yes and not no else "uncertain"


def contrast_review(profile, frames, scorer):
    if len(frames) < 3:
        raise ValueError("hybrid subject check requires three decoded crop frames")
    positives, negatives = profile["positive"], profile["negative"]
    captions = [*positives, *negatives]
    rows = scorer(frames, captions)
    if len(rows) != len(frames) or any(len(row) != len(captions) for row in rows):
        raise ValueError("hybrid subject score shape invalid")
    margins = []
    for row in rows:
        scores = [float(s) for s in row]
        if not all(math.isfinite(s) for s in scores):
            raise ValueError("hybrid subject score is non-finite")
        margins.append(max(scores[:len(positives)]) - max(scores[len(positives):]))
    majority = len(rows)//2 + 1
    conflict = sum(m <= -.015 for m in margins)
    support = sum(m >= .004 for m in margins)
    state = ("contradicted" if conflict >= majority else
             "corroborated" if support >= majority else "uncertain")
    return {"state": state, "margins": [round(m, 5) for m in margins],
            "supporting_frames": support, "contradicting_frames": conflict,
            "reason": "multi_frame_explicit_alternative" if state=="contradicted" else "sampled_contrast",
            "scope": "uncalibrated cropped frame comparisons, not action or origin proof"}


def review_candidate(profile, frames, matcher, spec, *, captions=True):
    contrast = contrast_review(profile, frames, matcher._similarities)
    if contrast["state"] == "contradicted":
        return contrast, {"state": "not_needed_clip_contradiction"}
    if not captions:
        return contrast, {"state":"deferred_to_shortlist"}
    from visual_language_review import observe
    try:
        positive = (lambda text: caption_state(profile, text) == "corroborated")
        review = observe(frames, spec.object, spec.visual_search_query,
            positive_caption=positive if contrast["state"]=="corroborated" else None)
    except Exception as exc:
        review = {"state": "unavailable", "error_type": type(exc).__name__}
    return apply_caption_votes(profile, contrast, review), review


def apply_caption_votes(profile, contrast, review):
    contrast = dict(contrast)
    votes = {name: caption_state(profile, row.get("caption", ""))
             for name, row in review.get("models", {}).items()
             if row.get("state") == "observed"}
    contrast["caption_votes"] = votes
    if votes.get("florence") == votes.get("qwen") == "contradicted":
        contrast.update(state="contradicted", reason="two_caption_models_explicit_conflict")
    elif "contradicted" in votes.values():
        contrast.update(state="uncertain", reason="single_caption_conflict")
    return contrast
