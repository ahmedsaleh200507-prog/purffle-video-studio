"""Reviewed source locations for recurring lookup gaps. No embedded facts or scripts."""
import re

RULES=(
    (r"\b(?:phones?|smartphones?|iphones?|handys?)\b",r"\b(?:batter\w*|akku\w*)\b",r"\b(?:cold|freez\w*|winter|kälte|kalt\w*)\b",(
        "https://support.apple.com/en-us/101575",
        "https://support.apple.com/en-us/118431",
        "https://www.batteryuniversity.com/article/bu-502-discharging-at-high-and-low-temperatures/")),
    (r"\b(?:airplanes?|planes?|aircraft|flugzeug\w*)\b",r"\b(?:windows?|fenster\w*)\b",r"\b(?:holes?|loch|löcher)\b",(
        "https://howthingsfly.si.edu/ask-an-explainer/why-dont-windows-planes-shatter-due-pressure-difference-inside-and-outside-cabin",)),
    (r"\b(?:cats?|katzen?)\b",r"\b(?:pupils?|pupillen?)\b",r"\b(?:vertical|slit|senkrecht\w*|vertikal\w*|schlitz\w*)\b",(
        "https://news.berkeley.edu/2015/08/07/pupil-shape-and-ecological-niche/",
        "https://pubmed.ncbi.nlm.nih.gov/26601232/")),
    (r"\b(?:popcorn|popping corn)\b",r"\b(?:pop\w*|explod\w*|platz\w*)\b",r".",(
        "https://www.sciencebuddies.org/stem-activities/explore-the-pop-in-popcorn",
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC4345489/",
        "https://www.kqed.org/science/1920633/video-why-does-popcorn-pop")),
    (r"\b(?:headphones?|earbuds?|kopfhörer)\b",r"\b(?:noise.cancel\w*|anc|geräuschunterdrück\w*)\b",r".",(
        "https://physicscommunication.ie/how-do-noise-cancelling-headphones-block-out-noise/",
        "https://openstax.org/books/university-physics-volume-1/pages/17-4-normal-modes-of-a-standing-sound-wave",
        "https://phys.unsw.edu.au/jw/musFAQ.html")),
)

def reviewed_urls(topic):
    return next((urls for a,b,c,urls in RULES if all(re.search(p,str(topic),re.I) for p in (a,b,c))),())
