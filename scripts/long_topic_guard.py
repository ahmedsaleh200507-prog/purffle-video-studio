"""Opt-in visible-subject safeguards for the three documentary topics."""
import os
import re
import subprocess

def enabled():
    return os.getenv("PURFFLE_LONG_TOPIC_GUARD")=="1"

def match(pattern,text):
    return bool(re.search(pattern,text,re.I))

GRAPHICS=r"\b(?:green[ -]?screen|chroma[ -]?key|stock animation|animated (?:map|graphic)|motion graphics?|title sequence|intro template|logo reveal|watermark|subtitled compilation|compilation|cartoon|cgi|simulation|3d render)\b"
CAR=r"\b(?:cars?|automobil(?:e|es)|automotive|passenger vehicle|sedan|coupe|hatchback|sports car|race car|racing car|motorcar|porsche|ferrari|bmw|mercedes|toyota|honda|ford|volkswagen|audi|lamborghini|mustang|corvette|tesla|chevrolet|hyundai|nissan|mazda|subaru)\b"
OTHER_VEHICLE=r"\b(?:trains?|railway|railroad|locomotive|aircraft|airplanes?|aeroplanes?|aviation|jet engine|turbofan|helicopter|rockets?|spacecraft|space shuttle|nasa|boats?|ships?|marine engine|outboard motor|fire (?:truck|engine)|firefighter|tractor|motorcycle|bus|trucks?)\b"
ORBIT=r"\b(?:iss|international space station|space station|orbit(?:al|ing)?|microgravity|weightless(?:ness)?|spaceflight|space flight|spacewalk|extravehicular|astronaut|cosmonaut|spacecraft|space shuttle)\b"
UNRELATED_SPACE=r"\b(?:waterfalls?|antique map|historic(?:al)? map|world map|cartography|globe animation|atlas|earth map|geographical map|planetarium|museum exhibit|space museum|space cosplay|video game|rocket launch|liftoff|launch pad|launchpad)\b"

def metadata_allowed(slot,subject,text):
    if match(GRAPHICS,text):
        return False
    if slot=="cars":
        return subject in {"car","engine"} and match(CAR,text) and not match(OTHER_VEHICLE,text)
    if slot=="space":
        if match(UNRELATED_SPACE,text) or not match(ORBIT,text):
            return False
        if subject=="earth":
            return match(r"\b(?:earth|planet earth|blue planet)\b",text)
        if subject=="space station":
            return match(r"\b(?:iss|space station)\b",text)
        return subject=="astronaut" and match(r"\b(?:astronauts?|cosmonauts?|crew|spacewalk|microgravity|weightless(?:ness)?)\b",text)
    return True

def scoped_themes(chapter,slot):
    t=chapter["narration"].casefold()
    rows=[]
    def add(subject,*queries):
        rows.extend((subject,q) for q in queries)
    if slot=="space":
        if match(r"spacewalk|outside|repair",t):
            add("astronaut","astronaut spacewalk ISS","astronaut outside space station")
        if match(r"exercise|muscle|treadmill|bone",t):
            add("astronaut","astronaut exercise ISS","astronaut treadmill space station")
        if match(r"food|eat|water|drink|sleep|toilet|wash",t):
            add("astronaut","astronaut eating ISS","astronaut drinking water space station","astronaut sleeping ISS")
        add("astronaut","astronaut inside international space station","astronaut floating microgravity ISS","astronaut working space station","astronaut daily life ISS","astronaut space station","astronaut")
        if match(r"orbit|earth|window|sunrise|station",t):
            add("space station","international space station exterior","space station orbit footage")
        if match(r"earth|window|sunrise|orbit",t):
            add("earth","earth from international space station","earth from orbit ISS")
    elif slot=="cars":
        if match(r"gear|transmission|clutch|shift",t):
            add("car","car gear shift driver","car manual transmission mechanic","car gearbox workshop")
        if match(r"engine|piston|cylinder|fuel|spark|crank",t):
            add("engine","car engine under hood","automotive engine running","car engine mechanic","car engine repair","car engine")
        if match(r"wheel|tire|tyre|brak|grip|road",t):
            add("car","car wheel driving close up","car braking road","car cornering")
        add("car","car driving road","car interior driver","car mechanic workshop","automobile driving","car")
        add("engine","automotive engine under hood","car engine close up")
    else:
        raise ValueError("use existing lion query planner")
    return list(dict.fromkeys(rows))

def visual_guard(frames,slot,subject,matcher,secondary=None):
    if len(frames)!=3:
        raise ValueError("topic guard requires three decoded frames")
    # Green-screen backgrounds are uniformly very saturated, unlike ordinary grass.
    chroma=[]
    for f in frames:
        p=list(f.convert("RGB").resize((64,36)).getdata())
        chroma.append(sum(g>=150 and g-r>=85 and g-b>=85 for r,g,b in p)/len(p))
    if sum(v>=.35 for v in chroma)>=2:
        raise ValueError("green-screen background detected")
    if slot=="cars":
        pos=["A real passenger car driving on a road or parked.","An automobile engine under a car hood or a mechanic working on an automotive engine.","A close-up of a car gearbox, wheel or car interior."]
        neg=["A railway train or locomotive.","An airplane, aircraft jet engine, airplane turbine or helicopter.","A rocket launch, spaceship, or spacecraft engine.","A boat, ship, marine motor, fire truck, bus, or large commercial truck."]
    elif slot=="space":
        pos=["Real footage of astronauts living or working inside the International Space Station.","An astronaut in a spacesuit on a spacewalk in orbit.","Real footage of planet Earth from orbital space or of the International Space Station exterior."]
        neg=["A waterfall, river or landscape filmed from the ground.","An old geographical map, atlas, illustration or animation.","A rocket launching from a launch pad or ascending from Earth.","A museum exhibit, toy, space themed advertisement or title screen."]
    else:
        pos=["Real wild African lion or African savanna wildlife, natural camera footage."]
        neg=["A green screen compositing element, an isolated animal on a solid green background.","A cartoon, illustration, edited graphic, or video title card."]
    pos.extend(["Real live action camera footage of "+subject+"."])
    neg.extend(["An infographic, text-heavy video title, presentation slide or another video's subtitles covering the scene."])
    prompts=pos+neg
    n=len(pos)
    def count(rows,margin):
        return sum(len(x)==len(prompts) and max(x[n:])-max(x[:n])>=margin for x in rows)
    primary=count(matcher._similarities(frames,prompts),.012)
    if primary<2:
        return {"state":"no_explicit_contradiction","primary_negative_frames":primary}
    if secondary is None:
        from siglip_review import score as secondary
    try:
        independent=count(secondary(frames,prompts),.5)
    except Exception:
        return {"state":"primary_warning","primary_negative_frames":primary}
    if independent>=2:
        raise ValueError("two-model visible subject or graphics contradiction")
    return {"state":"primary_warning","primary_negative_frames":primary,"secondary_negative_frames":independent}

def screen_dark(path,span):
    # Reject actual black intervals before a clip can enter the reusable bank.
    p=subprocess.run(["ffmpeg","-hide_banner","-nostdin","-v","info","-threads","2",
        "-filter_threads","1","-xerror","-i",str(path),"-t",str(span),"-an",
        "-vf","scale=160:-2,blackdetect=d=0.35:pix_th=0.05:pic_th=0.90","-f","null","-"],
        capture_output=True,text=True,timeout=60,check=True)
    if "black_start:" in p.stderr:
        raise ValueError("candidate contains a black interval")
