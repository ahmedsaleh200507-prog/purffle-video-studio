"""Narrow, editor-reviewed fallback scripts; general research stays independent.

Verified references cover these exact questions only. Real stock footage is
illustrative, not a recording of the experiments or inaccessible phenomena.
"""
import re

SOURCES = {
    "cat_staring": (
        "https://vcahospitals.com/resources/behavior-cat/why-do-cats-stare-at-nothing",
        "https://vethelpdirect.com/vetblog/2023/03/06/why-does-my-cat-just-sit-and-stare/"),
    "black_hole_inside": (
        "https://science.nasa.gov/universe/black-holes/anatomy/",
        "https://science.nasa.gov/universe/black-holes/what-happens-when-something-gets-too-close-to-a-black-hole/"),
    "dream_forgetting": (
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC11105109/",
        "https://pubmed.ncbi.nlm.nih.gov/35960337/",
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC11836467/"),
    "crow_faces": (
        "https://pubmed.ncbi.nlm.nih.gov/22984177/",
        "https://www.washington.edu/news/2012/09/10/crows-react-to-threats-in-human-like-way/"),
}

def exact_kind(topic):
    text=re.sub(r"[?!.]+$", "", str(topic).casefold().strip()).strip()
    return {
        "why do cats stare at nothing":"cat_staring",
        "what happens inside a black hole":"black_hole_inside",
        "why do we forget our dreams":"dream_forgetting",
        "why do crows remember human faces":"crow_faces",
        "warum starren katzen ins leere":"cat_staring",
        "was passiert in einem schwarzen loch":"black_hole_inside",
        "warum vergessen wir unsere träume":"dream_forgetting",
        "warum merken sich krähen menschliche gesichter":"crow_faces",
    }.get(text)

def dossier(data, kind, language, count):
    de=str(language).startswith("de")
    scripts = {
        "cat_staring": (
            ["Your cat might be staring at something you can't detect.", "A faint sound or tiny movement can grab a cat's attention.", "Even a noise behind the wall might be enough to explain that mysterious stare."],
            ["Deine Katze bemerkt vielleicht etwas, das du nicht wahrnimmst.", "Ein leises Geräusch oder eine winzige Bewegung kann ihre Aufmerksamkeit wecken.", "Schon ein Geräusch hinter der Wand könnte diesen geheimnisvollen Blick erklären."],
            [("cat","cat staring close up"),("cat","cat ears moving listening"),("cat","cat looking around indoors")],
            "Why Do Cats Stare at Nothing?", "Warum starren Katzen ins Leere?"),
        "black_hole_inside": (
            ["Inside a black hole, not even light can escape.", "That means no signal from inside can reach us. What actually happens deep inside remains a mystery."],
            ["Aus einem schwarzen Loch entkommt nicht einmal Licht.", "Kein Signal aus seinem Inneren kann uns erreichen. Was dort tief im Inneren passiert, bleibt ein Rätsel."],
            [("night sky","real stars night sky timelapse"),("telescope","astronomical observatory telescope")],
            "What Happens Inside a Black Hole?", "Was passiert in einem schwarzen Loch?"),
        "dream_forgetting": (
            ["Ever wake up with a dream that just slips away?", "Remembering dreams depends on storing and retrieving them as memories. Sleep and the way we wake can affect whether we remember them."],
            ["Wachst du manchmal auf und dein Traum ist plötzlich weg?", "Damit wir Träume erinnern, müssen Erinnerungen gespeichert und abgerufen werden. Schlaf und Aufwachen beeinflussen, ob das gelingt."],
            [("person","person sleeping in bed"),("person","person waking up in bed")],
            "Why Do We Forget Our Dreams?", "Warum vergessen wir unsere Träume?"),
        "crow_faces": (
            ["A crow might remember your face long after you've left.", "Researchers found that crows recognize faces linked to danger or care.", "Knowing which human to watch out for can help a crow respond to a threat."],
            ["Eine Krähe kann sich dein Gesicht lange merken.", "Forscher fanden heraus, dass Krähen Gesichter mit Gefahr oder Fürsorge verbinden.", "So können die Vögel Menschen wiedererkennen, die für sie eine Bedrohung darstellen."],
            [("crow","crow looking close up"),("crow","crow watching surroundings"),("crow","crow on branch looking around")],
            "Why Do Crows Remember Human Faces?", "Warum merken sich Krähen menschliche Gesichter?"),
    }
    en,ger,plans,title,de_title=scripts[kind]
    lines=list(ger if de else en)
    plans=list(plans)
    count=count or len(lines)
    if count==2 and len(lines)==3:
        lines=[lines[0]+" "+lines[1],lines[2]]
        plans=[plans[0],plans[2]]
    elif count>len(lines):
        # Preserve exact facts; split existing complete sentences/clauses only
        # using explicitly written complete alternatives, no automatic filler.
        if kind=="black_hole_inside":
            lines=(["Aus einem schwarzen Loch entkommt nicht einmal Licht.",
                    "Kein Signal aus seinem Inneren kann uns erreichen.",
                    "Was dort tief im Inneren passiert, bleibt ein Rätsel."] if de else
                   ["Inside a black hole, not even light can escape.",
                    "No signal from its interior can reach us.",
                    "What actually happens deep inside remains a mystery."])
            plans=[plans[0],("observatory","observatory dome telescope"),plans[-1]]
        elif kind=="dream_forgetting":
            lines=(["Wachst du manchmal auf und dein Traum ist plötzlich weg?",
                    "Damit wir Träume erinnern, müssen wir Erinnerungen speichern und abrufen.",
                    "Schlaf und Aufwachen beeinflussen, ob wir unsere Träume erinnern."] if de else
                   ["Ever wake up with a dream that just slips away?",
                    "Dream recall depends on storing and retrieving a memory.",
                    "Sleep and the way we wake can affect dream recall."])
            plans=[plans[0],("person","sleeping person close up"),plans[-1]]
        if count==4 and len(lines)==3:
            # No fourth independently supported beat; callers must request
            # the complete 2/3-scene version, not pad the story.
            raise ValueError("new curiosity dossiers support two or three scenes")
    if len(lines)!=count:
        raise ValueError("new curiosity dossiers require two or three scenes")
    description = ("Real camera footage illustrates the subject; it does not show a dream, a black hole interior or the cited experiment."
                   if kind in {"black_hole_inside","dream_forgetting","crow_faces"} else
                   "Possible reasons cats stare at apparently empty spaces; behavior has multiple explanations.")
    return {**data,"title":de_title if de else title,"hook_text":de_title if de else title,
            "description":description,"category":"education","hashtags":["#Shorts","#Curiosity"],
            "tags":[kind.replace("_"," "),"curiosity"],"review":[],
            "scenes":[{"narration":line,"speaker":"A","main_character":"","object":obj,
                "action":"ambient","location":"","time":"","visual_search_query":query,
                "search_query":"","image_prompt":"","emphasis":[],"emoji":""}
                for line,(obj,query) in zip(lines,plans)]}
