"""Explicit topic recovery previews, with source-linked original paraphrases.
No claim of independent model approval. This path is off in ordinary production.
"""
import os
import re
from pathlib import Path

METHOD="source_linked_editor_preview"
ROWS={
"why can t penguins fly":(
"penguin","penguin swimming underwater",
"https://www.allaboutbirds.org/news/why-cant-penguins-fly",
"Cornell Lab of Ornithology: Why Can’t Penguins Fly?",
"Penguin wings are short and rigid, specialized to propel them through water. Their dense, muscular bodies and stiff flippers are adapted to swimming and diving instead of aerial flight.",
("Penguins have wings, but they are built for a different kind of travel.","Their short, stiff wings push them through water, not air.","A penguin is too heavy for those small wings to lift it into the sky. Underwater, the same wings become powerful flippers.")),
"why does the ocean glow blue at night":(
"ocean", "bioluminescent ocean waves",
"https://scripps.ucsd.edu/news/red-tide-brings-bioluminescence-san-diego-beaches",
"Scripps Institution of Oceanography: Red Tide Brings Bioluminescence to San Diego Beaches",
"Some microscopic plankton produce blue flashes when disturbed by moving water. Dense concentrations of these organisms can cause waves to glow at night.",
("Imagine a wave lighting up like a neon sign.","Tiny living organisms in the water can flash blue when the waves disturb them.","When enough of these plankton gather, each breaking wave can light up the shore.")),
"why is the sunset blue on mars":(
"mars","Mars rover sunset",
"https://science.nasa.gov/resource/sunset-in-mars-gale-crater/",
"NASA Science: Sunset in Mars' Gale Crater",
"Fine dust in the Martian atmosphere allows blue light to pass through more efficiently than longer wavelengths. At sunset the blue color near the Sun is especially noticeable.",
("On Mars, the sunset can look blue instead of red.","Fine dust in the Martian air lets blue light travel through more effectively than red light.","As the Sun sinks, that dust makes the blue near the Sun stand out.")),
"why can t you cry normally in space":(
"astronaut","astronaut floating space station",
"https://blog.education.nationalgeographic.org/2013/04/10/the-tears-of-an-astronaut/",
"National Geographic Education: The Tears of an Astronaut",
"In orbital microgravity, surface tension holds tears against an astronaut's face instead of tears falling away. Chris Hadfield demonstrated this for the Canadian Space Agency.",
("You can cry in space, but your tears won't roll down your cheeks.","In orbit, there is very little effective gravity to pull them down. Surface tension holds the water together against your face.","Instead of falling, the tears gather into a blob you can wipe away.")),
"why do sports cars have spoilers":(
"car","sports car rear spoiler",
"https://link.springer.com/article/10.1186/s42774-020-00054-7",
"Advances in Aerodynamics: Drag reduction by application of aerodynamic devices in a race car",
"A spoiler changes airflow over the vehicle and can reduce aerodynamic lift. A rear wing is a distinct aerodynamic device that can create downward force. Aerodynamic changes can affect drag as well.",
("That little lip on the back of a sports car isn't just decoration.","A spoiler changes how air flows off the car. It can reduce the lift that makes the rear tires feel lighter at speed.","A rear wing works differently, but both can help keep the car planted.")),
"why do crocodiles swallow stones":(
"crocodile","crocodile swimming",
"https://pubmed.ncbi.nlm.nih.gov/41485110/",
"Veterinary Record: Radiographic evaluation of gastroliths in juvenile saltwater crocodiles",
"Stones in crocodile stomachs may reduce buoyancy as crocodiles grow, potentially helping extend dives. Multiple explanations have been proposed and the exact function is not settled.",
("Some crocodiles swallow stones that stay in their stomachs.","Scientists think the extra weight may help them stay underwater longer by reducing how easily they float.","It's a possible advantage for hunting beneath the surface, though researchers are still investigating why they do it.")),
}

def row(topic,language):
    if os.getenv("PURFFLE_SHORTS_SOURCE_PREVIEW")!="1" or language!="en":
        return None
    return ROWS.get(re.sub(r"[^a-z]+"," ",str(topic).casefold()).strip())

def evidence_for(topic,language):
    data=row(topic,language)
    if data is None:
        return None
    from science_sources import Evidence
    _,_,url,title,excerpt,_=data
    return Evidence(topic,({"id":"editor-ref-1","url":url,"title":title,"excerpt":excerpt,
        "tier":"editor_source_summary","excerpt_kind":"original_paraphrase_not_verbatim"},),METHOD)

def draft(topic,language,evidence,*,compact=False):
    data=row(topic,language)
    if data is None or evidence!=evidence_for(topic,language):
        raise ValueError("preview requires exact topic and source dossier")
    subject,query,_,_,_,lines=data
    if compact:
        lines=COMPACT.get(topic_key(topic))
        if lines is None:
            raise ValueError("no source-linked compact alternative for this topic")
    from purffle_shorts import script
    from purffle_shorts.topics import Topic
    from theme_story import use_theme
    from hybrid_visual import use_hybrid
    payload={"topic":topic,"title":topic,"hook_text":topic,"description":"Source-linked review preview.",
      "category":"education","hashtags":["#Shorts","#Science"],"tags":[subject],"review":[],
      "scenes":[{"narration":line,"speaker":"A","search_query":query,"image_prompt":"",
        "main_character":"","object":subject,"action":"ambient","location":"","time":"",
        "visual_search_query":query,"emphasis":[],"emoji":""} for line in lines]}
    with use_theme(),use_hybrid():
        screenplay=script.normalize(payload,topic,"facts",language)
    if [str(s.narration) for s in screenplay.scenes]!=list(lines):
        raise ValueError("source preview changed exact narration")
    return screenplay,Topic(topic,"manual"),"source_linked_preview"

def record(screenplay,topic,language,evidence,report_dir):
    from batch import write_json
    from science_sources import _report
    folder=Path(report_dir)
    _report(Path(os.getenv("SCIENCE_REPORT",str(folder/"science-report.json"))),evidence,
        "source_linked_preview_independent_review_not_completed")
    write_json(folder/"editorial-quality-report.json",{"state":"preview_unapproved","selected_attempt":1,
        "publication_ready":False,"attempts":[{"attempt":1,"state":"preview_unapproved",
        "editorial_target_met":False,"scores":{},"narration":[str(s.narration) for s in screenplay.scenes],
        "independent_claim_review":{"state":"not_completed"}}]})
    dest=Path(os.getenv("PURFFLE_REVIEWED_SCRIPT",str(folder/"reviewed-script.json")))
    write_json(dest,{"topic":topic,"language":language,"reviewed":False,"publication_ready":False,
        "scenes":[{"narration":str(s.narration),**{k:str(getattr(s,k,"") or "") for k in
        ("main_character","object","action","location","time","visual_search_query")}} for s in screenplay.scenes]})

QUERIES={
"why can t penguins fly":("penguin",("penguin swimming underwater","penguin diving","penguin swimming","penguin colony","penguin walking","penguin","penguins")),
"why does the ocean glow blue at night":("ocean",("bioluminescent ocean waves","sea sparkle bioluminescence","noctiluca scintillans glowing ocean waves","bioluminescent ocean beach night","glowing dinoflagellates ocean","bioluminescence blue sea waves","bioluminescent ocean plankton")),
"why is the sunset blue on mars":("mars",("Mars rover blue sunset","Mars sunset Curiosity rover","Mars sunset Perseverance rover","Mars sunset Spirit rover","Mars Gale crater rover footage","Mars surface rover panorama footage")),
"why can t you cry normally in space":("astronaut",("astronaut crying in space Chris Hadfield","astronaut water surface tension ISS","astronaut floating space station","astronaut inside ISS","astronaut drinking water ISS","astronaut microgravity","astronaut working space station","astronaut")),
"why do sports cars have spoilers":("car",("sports car rear spoiler","race car rear wing","Porsche GT3 car rear wing","sports car driving rear view","sports car driving","race car driving track","sports car cornering","sports car","car")),
}
COMPACT={
"why can t penguins fly":("Penguins have wings built for swimming, not flying.","Their short, stiff flippers push them through water, but cannot lift their heavy bodies into the air."),
"why do sports cars have spoilers":("A spoiler changes airflow over the car.","Less lift can help the rear tires grip the road at speed."),
"why can t you cry normally in space":("Tears don't fall in orbit.","Surface tension holds the water together, so tears gather in a blob on your face."),
"why is the sunset blue on mars":("Mars can have blue sunsets.","Fine atmospheric dust lets blue light travel more effectively near the setting Sun."),
"why does the ocean glow blue at night":("Some waves glow blue at night.","Microscopic plankton flash when moving water disturbs them, lighting up the shore."),
}
def topic_key(topic):
    return re.sub(r"[^a-z]+"," ",str(topic).casefold()).strip()
def visual_retry(topic):
    return os.getenv("PURFFLE_SHORTS_SOURCE_PREVIEW")=="1" and os.getenv("PURFFLE_SHORTS_VISUAL_RETRY")=="1" and topic_key(topic) in QUERIES
def visual_plans(topic):
    if not visual_retry(topic):
        return []
    subject,queries=QUERIES[topic_key(topic)]
    return [dict(main_character="",object=subject,action="ambient",location="",time="",visual_search_query=q) for q in queries]
def related_preview(topic,obj,query):
    if not visual_retry(topic):
        return False
    subject,queries=QUERIES[topic_key(topic)]
    return str(obj).casefold().strip()==subject and str(query).casefold().strip() in {q.casefold() for q in queries}
