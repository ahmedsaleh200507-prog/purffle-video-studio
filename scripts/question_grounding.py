"""Conservative question/domain grounding for educational videos; no new API."""
import re
from topic_footage import words, ANIMAL_SUBJECTS, named_animal_terms

_ENTERTAINMENT = re.compile(r"\b(?:rock band|music group|musical group|motorcycle club|video game|computer game|television series|animated(?: science fiction| comedy| television)* film|television film|animated feature|sitcom|studio album|fictional character|film series|rockband|computerspiel|fernsehserie|musikalbum)\b", re.I)
_ENTERTAINMENT_TITLE = re.compile(r"\((?:[^)]*\b(?:band|album|song|film|video game|game|TV series|Fernsehserie|Lied|Computerspiel)\b[^)]*)\)", re.I)
_ENTERTAINMENT_TOPIC = re.compile(r"\b(?:band|album|song|film|movie|game|music|musik|lied|spiel|motorcycle|motorrad)\b", re.I)
_ANIMALS = ANIMAL_SUBJECTS
def research_family(topic):
    """Known scientific synonyms, not a replacement for the user's question."""
    t = str(topic).casefold()
    if (re.search(r"\b(?:ducks?|ducklings?|enten?)\b",t)
            and re.search(r"\b(?:float\w*|sink\w*|buoyan\w*|schwimm\w*|sink\w*|auftrieb)\b",t)
            and not re.search(r"\b(?:rubber|toy|plastic|bath toy|gummi|spielzeug|plastik)\b",t)):
        return "duck_buoyancy"
    if re.search(r"\b(?:elephants?|elefanten?)\b",t) and re.search(r"\b(?:bees?|honeybees?|bienen?)\b",t) and re.search(r"fear|afraid|scare|avoid|retreat|angst|fürcht|flieh",t):
        return "elephant_bees"
    if re.search(r"\b(?:hummingbirds?|kolibris?)\b",t) and re.search(r"backward|reverse|rückwärts|rueckwaerts",t):
        return "hummingbird_backward"
    if re.search(r"\b(?:chameleons?|chamäleons?)\b",t) and re.search(r"colou?r|farbe|färb",t):
        return "chameleon_color"
    if re.search(r"\b(?:autumn|fall|herbst)\b",t) and re.search(r"\b(?:leaf|leaves|foliage|laub|blätter)\b",t):
        return "autumn_leaf_color"
    if re.search(r"\b(?:ants?|ameisen)\b", t) and re.search(r"fung\w*|pilz\w*|zombi\w*|ophiocordyceps", t):
        return "fungal_ant"
    if re.search(r"mantis shrimp|stomatopod\w*|fangschreckenkrebs\w*", t) and re.search(r"light|flash|cavitation|licht|blitz|kavitation", t):
        return "mantis_light"
    if re.search(r"\b(?:moon|mond|blutmond)\b", t) and re.search(r"eclips|finsternis", t) and re.search(r"red|blood|rot|röt|blut", t):
        return "lunar_red"
    if re.search(r"\b(?:giraffes?|giraffen?)\b", t) and re.search(r"drink|trink|faint|ohnmacht|blood pressure|blutdruck|bend|beug", t):
        return "giraffe_drinking"
    if re.search(r"\b(?:cats?|katzen?)\b", t) and re.search(r"eye|augen", t) and re.search(r"glow|shin|reflect|dark|night|leucht|dunkel|nacht", t):
        return "cat_eyeshine"
    if re.search(r"\bflamingos?\b", t) and re.search(r"one leg|one-legged|ein(?:em|es)? bein", t):
        return "flamingo_balance"
    if re.search(r"\b(?:dolphins?|delfine?)\b", t) and re.search(r"jump|leap|breach|porpois|spring|sprung", t):
        return "dolphin_leap"
    return None

def side_stitch_topic(topic):
    return bool(re.search(r"\b(?:side stitch(?:es)?|seitenstechen|exercise.related transient abdominal pain)\b",str(topic),re.I))

def research_subject_matches(topic, text):
    if side_stitch_topic(topic):
        return bool(re.search(r"\b(?:side stitch(?:es)?|seitenstechen|exercise.related transient abdominal pain|side cramp|side ache)\b",str(text),re.I))
    family = research_family(topic)
    text = str(text).casefold()
    if family == "duck_buoyancy":
        return bool(re.search(r"\b(?:ducks?|ducklings?|waterfowl|mallards?|anseriformes|enten?)\b",text))
    if family == "elephant_bees":
        return bool(re.search(r"elephant|loxodonta|elephas|elefant",text) and re.search(r"bee|apis|biene",text))
    if family == "hummingbird_backward":
        return bool(re.search(r"hummingbird|trochilid|kolibri|calypte",text))
    if family == "chameleon_color":
        return bool(re.search(r"chameleon|chamäleon|furcifer",text))
    if family == "autumn_leaf_color":
        return bool(re.search(r"\b(?:leaf|leaves|foliage|laub|blätter|blatt)\b",text))
    if family == "fungal_ant":
        return bool(re.search(r"\b(?:ants?|ameisen)\b", text) and re.search(r"fung\w*|pilz\w*|ophiocordyceps", text))
    if family == "mantis_light":
        return bool(re.search(r"mantis shrimp|stomatopod\w*|odontodactylus|fangschreckenkrebs\w*", text))
    if family == "lunar_red":
        return bool(re.search(r"\b(?:moon|mond|blutmond|lunar|mondfinsternis)\b", text) and re.search(r"eclips|finsternis", text))
    if family == "giraffe_drinking":
        return bool(re.search(r"\b(?:giraffes?|giraffen?)\b", text))
    if family == "cat_eyeshine":
        return bool(re.search(r"\b(?:cats?|feline\w*|katzen?)\b|tapetum lucidum", text))
    if family == "flamingo_balance":
        return bool(re.search(r"flamingo\w*|phoenicopter\w*", text))
    if family == "dolphin_leap":
        return bool(re.search(r"dolphin\w*|delfin\w*|tursiops|delphin\w*", text))
    return True

_INTENT = (
    (re.compile(r"\b(?:side stitch(?:es)?|seitenstechen|exercise.related transient abdominal pain)\b",re.I),
     re.compile(r"\b(?:exercise|abdominal|peritone\w*|diaphragm|irritat\w*|cause|ursache|bauchfell|belastung)\b",re.I)),
    (re.compile(r"\b(?:lions?|löwen?)\b.*\b(?:roar\w*|brüll\w*)\b",re.I),
     re.compile(r"\b(?:communicat\w*|territor\w*|pride|warn\w*|rival\w*|rudel|revier\w*)\b",re.I)),
    (re.compile(r"\b(?:soccer|football|fußball|fussball)\b.*\b(?:curv\w*|bend\w*|swerv\w*|spin\w*|freistoß|kurv\w*|effet)\b",re.I),
     re.compile(r"\b(?:magnus|aerodynamic\w*|air flow|airflow|spin\w*|rotation|luftström\w*|drall)\b",re.I)),
    (re.compile(r"\b(?:geckos?|gekko\w*)\b.*\b(?:stick\w*|climb\w*|haft\w*|kletter\w*)\b",re.I),
     re.compile(r"\b(?:adhes\w*|setae|spatula\w*|van der waals|haft\w*)\b",re.I)),
    (re.compile(r"\b(?:beavers?|biber)\b.*\b(?:dams?|dämme|damm)\b",re.I),
     re.compile(r"\b(?:predat\w*|protect\w*|shelter|safe\w*|deep water|schutz|räuber|feinde)\b",re.I)),
    (re.compile(r"\b(?:peacocks?|peafowl|pfau\w*)\b.*\b(?:feather\w*|feder\w*|colou?r\w*|farbe\w*)\b",re.I),
     re.compile(r"\b(?:iridescen\w*|structural colo[u]?r|photonic|interferen\w*|reflect\w*|strukturfarb\w*|lichtbrech\w*)\b",re.I)),
    (re.compile(r"\b(?:hedgehogs?|igel)\b.*\b(?:curl\w*|roll\w*|ball|kugel)\b",re.I),
     re.compile(r"\b(?:defen\w*|protect\w*|predat\w*|spines?|stachel\w*|schutz|feinde)\b",re.I)),
    (re.compile(r"\b(?:waterfalls?|wasserf\w*)\b.*\b(?:rainbows?|regenbogen)\b",re.I),
     re.compile(r"\b(?:refra\w*|dispers\w*|reflect\w*|lichtbrech\w*)\b",re.I)),
    (re.compile(r"\b(?:polar bears?|eisbär\w*)\b.*\b(?:skin|haut)\b",re.I),
     re.compile(r"\b(?:melanin|pigment\w*|black skin|dark skin|schwarze haut|dunkle haut)\b",re.I)),
    (re.compile(r"\b(?:ships?\s+float|schiffe?\s+schwimm\w*|schwimm\w*\s+schiffe?)\b", re.I),
     re.compile(r"\b(?:buoyan\w*|displac\w*|density|auftrieb\w*|verdräng\w*|dichte)\b", re.I)),
    (re.compile(r"\b(?:star(?:e|es|ing)|gaze|staring)\b", re.I),
     re.compile(r"\b(?:hear\w*|sound\w*|movement\w*|vision|sens\w*|shadow\w*|noise\w*|attention)\b", re.I)),
    (re.compile(r"\b(?:remember\w*|recogniz\w*|recognis\w*|facial recognition)\b.*\b(?:face\w*|human\w*|people)\b", re.I),
     re.compile(r"\b(?:recogniz\w*|recognis\w*|remember\w*|learn\w*|memory|threat\w*)\b", re.I)),
    (re.compile(r"\b(?:dream\w*).*\b(?:forget\w*|recall|memory)\b|\b(?:forget\w*|recall|memory).*\bdream\w*\b", re.I),
     re.compile(r"\b(?:recall|memory|remember\w*|forget\w*|awak\w*|retriev\w*|encod\w*)\b", re.I)),
    (re.compile(r"\b(?:inside|within|fall into)\b.*\bblack hole\b|\bblack hole\b.*\b(?:inside|interior)\b", re.I),
     re.compile(r"\b(?:event horizon|escape|interior|inside|singularit\w*|gravity)\b", re.I)),
    (re.compile(r"\b(?:forever|immortal|immortality|eternal life)\b", re.I),
     re.compile(r"\b(?:aging|ageing|age|rejuvenat\w*|life cycle|lifespan|immortal\w*|polyp|regenerat\w*|death|die|longevity)\b", re.I)),
    (re.compile(r"\b(?:freez\w*|cold|warmth|stay warm)\b", re.I),
     re.compile(r"\b(?:cold|heat|warm\w*|insulat\w*|temperature|feathers|hudd\w*|fat|fur|freez\w*)\b", re.I)),
)

def animal_subjects(topic):
    return named_animal_terms(topic)

def named_domain_collision(topic, title, excerpt):
    """Explicit named operation/clinical collision for animal questions."""
    if not animal_subjects(topic):
        return False
    # A legitimate question about an operation or clinical study is different.
    if re.search(r"\b(?:operation|military|hospital|clinic\w*|patient\w*|krieg|krankenhaus|klinik\w*)\b", topic, re.I):
        return False
    lead = title + " " + excerpt[:1200]
    named_operation = re.search(r"\b(?i:operation)\s+[A-Z][\w-]+(?:\s+[A-Z][\w-]+)?", title)
    clinical = re.search(r"\b(?:hospital|inpatient|clinical|patient safety|medical center|health care campus|krankenhaus|patienten)\b", lead, re.I)
    operational = re.search(r"\b(?:relocation|evacuation|hostilities|military|risk management|verlegung|evakuierung)\b", lead, re.I)
    return bool(named_operation and (clinical or operational))


def reference_relevant(topic, title, excerpt):
    """Reject explicit wrong-domain meanings, not every ambiguous title."""
    if named_domain_collision(topic,title,excerpt):
        return False
    # Animal-name overlap alone is not evidence about a living animal.
    # Preserve legitimate toy/model questions and articles about real birds
    # that merely mention a toy elsewhere in their text.
    if animal_subjects(topic) and not re.search(r"\b(?:toy|toys|rubber|plastic|robot\w*|figurine\w*|spielzeug|gummi|plastik)\b",topic,re.I):
        if re.search(r"\b(?:rubber duck\w*|plastic duck\w*|bath toys?|toy animals?|toy ducks?|robotic ducks?|gummiente\w*|spielzeugente\w*)\b",title,re.I):
            return False
        if re.search(r"\b(?:is|are)\s+(?:an?\s+)?(?:toy|bath toy|rubber toy|plastic toy)\b",excerpt[:300],re.I):
            return False
    if (re.search(r"\((?:disambiguation|begriffsklärung)\)\s*$", title, re.I)
            or re.search(r"\b(?:may(?: also)? refer to|can(?: also)? refer to)\s*:", excerpt[:400], re.I)):
        return False
    if not _ENTERTAINMENT_TOPIC.search(topic):
        if _ENTERTAINMENT_TITLE.search(title) or _ENTERTAINMENT.search(title):
            return False
        # Only definition/lead: a biological article may legitimately mention a film later.
        lead = excerpt[:300]
        if animal_subjects(topic) and re.search(r"\b(?:legend|folklore|fable|mythical|fictional)\b", title + " " + lead, re.I) and not re.search(r"\b(?:legend|folklore|fable|myth)\b", topic, re.I):
            return False
        if re.search(r"\b(?:was|were|is|are|ist|war|waren)\b.{0,80}" + _ENTERTAINMENT.pattern, lead, re.I):
            return False
    # A generic pair of words such as northern/light is not evidence
    # about the aurora. Require the physical phenomenon in the actual text.
    if re.search(r"\b(?:auroras?|northern lights|southern lights|nordlicht(?:er)?|polarlicht(?:er)?)\b",topic,re.I):
        if not re.search(r"\b(?:auroras?|northern lights|southern lights|nordlicht(?:er)?|polarlicht(?:er)?)\b",title+" "+excerpt,re.I):
            return False
        if not re.search(r"\b(?:atmospher\w*|magnet\w*|solar wind|electrons?|sonnenwind|elektronen?|polarlicht(?:er)?)\b",excerpt,re.I):
            return False
    if re.search(r"\b(?:landslides?|erdrutsche?|hangrutsche?)\b",topic,re.I) and re.search(r"\b(?:election|victory|wahl|wahlsieg)\b",title,re.I):
        return False
    if research_family(topic) == "lunar_red" and re.search(r"prophec|astrolog|apocalyp|prophezei|horoskop", title, re.I):
        return False
    if research_family(topic) == "cat_eyeshine" and re.search(r"road|roadway|traffic|pavement|studs?|straße|fahrbahn", title, re.I):
        return False
    # A clinical flamingo balance test or a robotic dolphin is not an
    # animal physiology paper, even if its abstract mentions the animal.
    family = research_family(topic)
    if family in {"flamingo_balance","cat_eyeshine","dolphin_leap","hummingbird_backward","chameleon_color"}:
        if not research_subject_matches(topic,title):
            return False
        if re.search(r"\b(?:robotic|robot|bionic|bioinspired|transistors?|adolescent girls|patients|clinical trial)\b",title,re.I) and not re.search(r"robot|bionic|clinical",topic,re.I):
            return False
    if not research_subject_matches(topic, title + ' ' + excerpt):
        return False
    subjects = animal_subjects(topic)
    if subjects and not subjects & words(title + " " + excerpt):
        return False
    # Known question intents need actual answer vocabulary, not a bare noun.
    if has_answer_intent(topic) and not answer_signal(topic, excerpt):
        return False
    return True

def has_answer_intent(topic):
    return bool(research_family(topic)) or any(request.search(topic) for request, _ in _INTENT)

def answer_signal(topic, text):
    family = research_family(topic)
    if family == "duck_buoyancy":
        return int(bool(re.search(r"\b(?:float\w*|afloat|buoyan\w*|body density|auftrieb|schwimm\w*)\b",text,re.I)
                        and re.search(r"\b(?:air sacs?|trapped air|trap\w* air|air.{0,30}feathers?|feathers?.{0,30}air|low.{0,15}density|waterproof\w*|preen\w*|luft\w*|gefieder)\b",text,re.I)))
    if family == "elephant_bees":
        return int(bool(re.search(r"bee|apis|biene",text,re.I) and re.search(r"retreat|avoid|flight|flee|run|alarm|sting|threat|move\w* away|disturb|flieh|stich|flucht",text,re.I)))
    if family == "hummingbird_backward":
        return int(bool(re.search(r"backward|reverse|rückwärts|rueckwaerts",text,re.I) and re.search(r"kinematic|wing|stroke|body angle|lift|aerodynamic|flügel|flügelbewegung|flugmechanik",text,re.I)))
    if family == "chameleon_color":
        return int(bool(re.search(r"guanine|iridophor|chromatophor|photonic|pigment|guaninkristall",text,re.I) and re.search(r"reflect|wavelength|spacing|lattice|rearrang|structural colo[u]?r|reflekt|wellenläng|abstand",text,re.I)))
    if family == "autumn_leaf_color":
        return int(bool(re.search(r"chlorophyll",text,re.I) and
                        re.search(r"carotenoid|anthocyan|pigment|farbstoff|karotinoid",text,re.I) and
                        re.search(r"autumn|fall|senescen|herbst|abbau|break\s*down|zerf[aä]ll",text,re.I)))
    if family == "fungal_ant":
        return int(bool(re.search(r"manipulat\w*|behavio[u]?r\w*|muscle\w*|mandibl\w*|climb\w*|biting|verhalten|muskel\w*", text, re.I)))
    if family == "mantis_light":
        # The requested outcome is light, not merely an impact or a shell.
        return int(bool(re.search(r"cavitat\w*|kavitation|bubble\w*|blasen|sonoluminescen\w*", text, re.I) and re.search(r"\b(?:light|flash\w*|licht\w*|blitz\w*|sonoluminescen\w*)\b", text, re.I)))
    if family == "lunar_red":
        # Red colour, atmospheric filtering/scattering and light are all needed.
        return int(bool(re.search(r"atmospher|atmosphär|lufthülle|earth.s air|planet.s air|atmospheric rim", text, re.I)
                        and re.search(r"scatter|filter|wavelength|streu|wellenläng|refract|brech", text, re.I)
                        and re.search(r"red|orange|rot|röt", text, re.I)
                        and re.search(r"light|sunlight|licht|sonnenlicht", text, re.I)))
    if family == "giraffe_drinking":
        return int(bool(re.search(r"blood pressure|blood flow|blutdruck|blutfluss|perfusion|circulat|kreislauf", text, re.I)
                        and re.search(r"lower|drink|head down|bend|trink|senk|beug", text, re.I)
                        and re.search(r"resistan|arter|regulat|constrict|unchanged|heart rate|myogenic|vessel|reflex|steady|stable|maintain|gefäß|regulier|herzfrequenz|gleich", text, re.I)))
    if family == "cat_eyeshine":
        return int(bool(re.search(r"tapetum|reflective layer|reflect\w*|spiegelschicht|reflekt", text, re.I)
                        and re.search(r"retina|receptor|eye|vision|light|netzhaut|auge|licht", text, re.I)))
    if family == "flamingo_balance":
        return int(bool(re.search(r"one leg|one-legged|unipedal|single.leg|einbein|einem bein", text, re.I)
                        and re.search(r"heat|thermoregulat|warm|muscl|passiv|joint|balance|gravity|wärme|gelenk|muskel|gleichgewicht", text, re.I)))
    if family == "dolphin_leap":
        return int(bool(re.search(r"jump|leap|breach|porpois|aerial|spring|sprung", text, re.I)
                        and re.search(r"energ|efficien|drag|resistan|communicat|signal|social|play|breath|forag|travel|widerstand|kommunik|atm|spiel", text, re.I)))
    return sum(bool(answer.search(text)) for request, answer in _INTENT if request.search(topic))

def narration_relevant(topic, narration):
    text = " ".join(narration)
    if not research_subject_matches(topic, text) or (research_family(topic) and not answer_signal(topic,text)):
        return False
    if not _ENTERTAINMENT_TOPIC.search(topic) and _ENTERTAINMENT.search(text):
        return False
    subjects = animal_subjects(topic)
    if subjects and not subjects & words(text):
        return False
    for request, answer in _INTENT:
        if request.search(topic) and not answer.search(text):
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
    generic = {"ice", "ice shelf", "ocean water", "ocean depth", "water", "snow", "sea", "ocean", "sky", "background", "path", "park path", "empty park path", "wall", "tree branch"}
    if animal in words(character) and obj.casefold().strip() in generic:
        query = query if animal in words(query) else animal
        return {**scene, "object": animal, "main_character": "", "visual_search_query": query}
    return scene

def wildlife_dossier(data, kind, language, count):
    de = str(language).startswith("de")
    if kind == "immortal_jellyfish":
        title = "Können Quallen ewig leben?" if de else "Can Jellyfish Live Forever?"
        lines = (
            ["Eine winzige Qualle kann ihr Leben quasi zurückspulen.",
             "Bei Stress kann sie zu einer früheren Lebensform zurückkehren und wieder zur Qualle heranwachsen.",
             "Aber wenn ein anderes Tier sie frisst, ist das Spiel vorbei."] if de else
            ["What if you could grow young again? One tiny jellyfish can reverse its life cycle.",
             "Under stress, it can go back to an early stage of life and grow into a jellyfish again.",
             "Sounds like a superpower. But if another animal eats it, game over."])
        obj = "jellyfish"
        queries = ["jellyfish underwater close up", "Turritopsis dohrnii jellyfish", "jellyfish swimming underwater"]
        description = "The life cycle of Turritopsis dohrnii. Jellyfish footage may be illustrative; it does not identify the species or show the reversal."
    else:
        title = "Warum frieren Pinguine nicht?" if de else "Why Do Penguins Never Freeze?"
        lines = (
            ["Kaiserpinguine haben einen Trick gegen die eisige Kälte.",
             "Dicke Federn und Körperfett halten die Wärme im Körper.",
             "Bei eisiger Kälte bilden sie eine Gruppe wie eine lebende Decke. Die Tiere wechseln ihre Plätze, damit auch die am Rand sich aufwärmen können."] if de else
            ["How do emperor penguins survive bitter cold? They have a clever team trick.",
             "Thick feathers and body fat help keep heat inside. When it gets really cold, they crowd together like a living blanket.",
             "The penguins change places, giving those on the chilly outside a turn in the warmer middle."])
        obj = "penguin"
        queries = ["emperor penguins snow colony", "emperor penguin feathers close up", "emperor penguin huddle group snow"]
        description = "Cold adaptations of emperor penguins. Related penguin footage may illustrate the subject rather than a specific colony."
    if count == 2:
        lines = [lines[0] + " " + lines[1], lines[2]]
        queries = [queries[0], queries[2]]
    elif count == 4:
        if kind == "immortal_jellyfish":
            lines = (["Eine winzige Qualle kann ihr Leben quasi zurückspulen.",
                      "Bei Stress kann sie zu einer frühen Lebensform zurückkehren.",
                      "Daraus kann wieder eine Qualle heranwachsen, als würde sie neu anfangen.",
                      "Aber wenn ein anderes Tier sie frisst, ist das Spiel vorbei."] if de else
                     ["What if growing old could be reversed? One tiny jellyfish can do it.",
                      "Under stress, it can return to an early stage of life.",
                      "Then it can grow into a jellyfish all over again.",
                      "But if another animal eats it, game over. Immortal does not mean invincible."])
        else:
            lines = (["Kaiserpinguine haben einen cleveren Trick gegen eisige Kälte.",
                      "Dicke Federn und Körperfett halten die Wärme im Körper.",
                      "Bei eisiger Kälte drängen sie sich zusammen wie eine lebende Decke.",
                      "Sie wechseln ihre Plätze, damit auch die Pinguine am kalten Rand sich aufwärmen können."] if de else
                     ["Emperor penguins have a clever trick for surviving bitter cold.",
                      "Thick feathers and body fat help keep heat inside.",
                      "When it gets really cold, they crowd together like a living blanket.",
                      "They change places, so even the penguins on the chilly outside get a chance to warm up."])
        queries = [queries[0], queries[1],
                   "penguins huddling together" if obj == "penguin" else obj + " close up", queries[2]]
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


def scope_general_references(topic, sources):
    """Keep broad explanations ahead of unasked application-specific wiki pages.

    Only omit a specialized community reference when a general subject
    article is present. Independent scientific sources are untouched.
    """
    from topic_footage import STOP
    terms=words(topic)-STOP
    rows=[row for row in sources if row.get("tier")!="community_edited_reference"
          or reference_relevant(topic,str(row.get("title","")),str(row.get("excerpt","")))]
    if not re.search(r"\b(?:why|how|warum|wie)\b",topic,re.I):
        return rows
    direct=[words(row.get("title",""))-STOP for row in rows
            if row.get("tier")=="community_edited_reference"
            and len(str(row.get("excerpt","")))>=180]
    direct=[part for part in direct if part and part<=terms]
    def unasked_application(row):
        if row.get("tier")!="community_edited_reference":
            return False
        title=str(row.get("title",""))
        named=words(title)-STOP
        return bool(re.search(r"\b(?:on|in|for|at|among|within|auf|im|bei|für)\b",title,re.I)
                    and any(base<named and not ((named-base)&terms) for base in direct))
    return [row for row in rows if not unasked_application(row)]
