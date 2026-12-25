"""Bounded V9 pilot policy. No synthetic footage or relaxed factual gates."""
import io
import re
import subprocess

def compact_model_order(role, excluded=()):
    # Pinned existing weights; preference is a CPU trial, not a quality ranking.
    orders={
        "writer": ("quality","gemma4e4b","qwen35"),
        "documentary_writer": ("fast","quality","gemma4e4b"),
        "documentary_repair_writer": ("quality","gemma4e4b","fast"),
        "fact_reviewer": ("gemma4e4b","qwen35","quality","fast"),
        "creative_reviewer": ("qwen35","gemma4e4b","quality"),
    }
    # Retry-only CPU profile. Existing pinned models, independent exclusions,
    # and scientific review remain unchanged.
    import os
    if os.getenv("PURFFLE_V913_RECOVERY")=="1":
        orders["writer"]=("gemma4e4b","fast","quality","qwen35")
    blocked=set(excluded)
    return [t for t in orders.get(role,("fast","gemma4e4b","quality","qwen35"))
            if "local:"+t not in blocked and "local-qwen" not in blocked]

def bounded_reference_catalog(passages, max_chars=6500):
    """Select complete literal passages, round-robin across real sources.

    Retain the full evidence object for reporting; no excerpt is invented or
    truncated to fit. This bounds CPU prompt cost for both draft and repair.
    """
    sources={}
    for passage_id,(source_id,quote) in passages.items():
        if isinstance(quote,str) and quote.strip():
            sources.setdefault(source_id,[]).append((passage_id,quote))
    selected=[]; size=0
    while any(sources.values()):
        for rows in sources.values():
            if not rows:
                continue
            passage_id,quote=rows.pop(0)
            cost=len(quote)+len(str(passage_id))+32
            if size+cost<=max_chars:
                selected.append({"id":passage_id,"text":quote})
                size+=cost
    return selected

def recovery_long_searches(subject):
    """Additional concrete discovery terms, not evidence or accepted assets."""
    import os
    if os.getenv("PURFFLE_V914_NEW_BATCH")=="1":
        from v914_topics import by_subject
        row=by_subject(subject)
        if row:
            return tuple(tuple(row["queries"][i:i+4]) for i in range(0,len(row["queries"]),4))
    return {
        "wolf": (("gray wolf wildlife","grey wolves pack","wolf pack Yellowstone winter","wild wolf forest"),
                 ("grey wolf walking grass","wolf family pups","wolf natural habitat","wolf feeding wildlife")),
        "dolphin": (("dolphin underwater wildlife","wild dolphins surface","dolphin marine mammal","dolphin open sea"),
                    ("bottlenose dolphin swimming ocean","spinner dolphins Hawaii","common dolphin pod","Atlantic dolphins"),
                    ("dolphins underwater reef","dolphin surfacing offshore","dolphin pod traveling","dolphin wildlife closeup")),
        "penguin": (("African penguin colony","little penguin wildlife","Magellanic penguin colony","Humboldt penguin walking"),
                    ("king penguin South Georgia","gentoo penguin Falkland Islands","Adelie penguin Antarctica","emperor penguin sea ice"),
                    ("penguin swimming ocean","penguin colony rocky beach","penguin chick feeding","penguins wildlife documentary")),
        "owl": (("owl wildlife natural habitat","barn owl flight","great grey owl hunting","snowy owl tundra"),
                ("long eared owl perched","short eared owl flying","European eagle owl wildlife","owls in forest"),
                ("owl close up wildlife","screech owl","boreal owl","owl wings")),
        "crocodile": (("Nile crocodiles wildlife","crocodile in water natural","saltwater crocodile Australia","crocodile sunning"),
                      ("American crocodile wetland","crocodile riverbank wildlife","crocodile swimming closeup","crocodile hatchlings"),
                      ("crocodile moving land","crocodile safari river","crocodile wildlife park","crocodile mouth closeup")),
        "lion": (("African lions wild pride","lion cubs savanna","lionesses grassland","lions walking Serengeti"),
                 ("lion pride wildlife","lioness grooming cubs","male lion resting","lion hunting wildlife")),
        "horse": (("wild horse herd grassland","mustang horses running","horses grazing meadow","horse foals pasture"),
                  ("horse herd movement","horses interacting paddock","horses grooming","horses drinking water")),
        "giraffe": (("giraffes feeding acacia","giraffe herd savanna","giraffe drinking water","giraffe calves wildlife"),
                    ("Masai giraffe","reticulated giraffe","giraffes walking grassland","giraffe closeup wildlife")),
        "river": (("river valley aerial moving","river flowing over rocks","river meanders aerial","river floodplain landscape"),
                  ("river canyon rapids","river sediment estuary","river delta aerial","river tributary flowing")),
        "forest": (("forest canopy moving aerial","forest wind trees","forest stream flowing","rainforest aerial footage"),
                   ("forest changing seasons","forest path moving camera","forest fog moving","woodland wildlife forest")),
        "cloud": (("cloud timelapse sky","moving cumulonimbus cloud","storm clouds rolling","cumulus cloud timelapse"),
                  ("cirrus clouds moving","stratus cloud layer","clouds timelapse mountain","cloudscape from above"),
                  ("clouds crossing sky","cloud formation timelapse","clouds sunrise motion","weather cloud front")),
        "mountain": (("mountain peaks moving aerial","mountain range drone flight","mountain valley clouds moving","alpine mountain aerial"),
                     ("mountain geological landscape","mountain snow clouds","mountain ridge aerial","mountain river valley")),
    }.get(subject,())

def motion_filter(freeze=False):
    return "blackdetect=d=0.18:pix_th=0.05:pic_th=0.90"+(",freezedetect=n=-50dB:d=1.5" if freeze else "")

def motion_problem(stderr):
    if re.search(r"black_start:",stderr):
        return "black_interval"
    if re.search(r"freeze_start:",stderr):
        return "frozen_interval"
    return ""

def inspect_portrait_text(path,seconds,focus):
    from PIL import Image
    from portrait_layout import focus_filter
    from media_validation import remaining_media_time,ValidationError
    from long_visual_quality import visible_text,text_contaminated,border_bands
    samples=[]
    try:
        for t in (.15,seconds*.5,max(.15,seconds-.18)):
            p=subprocess.run(["ffmpeg","-hide_banner","-nostdin","-v","error","-threads","2",
                "-ss",str(t),"-i",str(path),"-vf",focus_filter(540,960,focus),
                "-frames:v","1","-f","image2pipe","-vcodec","png","-"],capture_output=True,
                timeout=remaining_media_time(10),check=True)
            samples.append(visible_text(Image.open(io.BytesIO(p.stdout)).convert("RGB")))
    except (OSError,ValueError,subprocess.SubprocessError,RuntimeError) as exc:
        raise ValidationError("v9_source_ocr_unavailable") from exc
    if text_contaminated(samples):
        raise ValidationError("v9_source_external_text_or_logo")
    return {"state":"passed","sampled_frames":3}

def varied_allocation(caps,total):
    # Keep every selected shot moving and within its verified interval.
    # A bounded weighted water-fill changes cut rhythm without reusing footage.
    caps=list(map(float,caps)); total=float(total)
    if not caps or min(caps)<=0 or sum(caps)<total+.05:
        return None
    base=min(2.4,total/len(caps))
    allocation=[min(base,c) for c in caps]
    remaining=total-sum(allocation)
    weights=(.7,1.25,.9,1.15)
    active={i for i,c in enumerate(caps) if c-allocation[i]>1e-8}
    while remaining>1e-7 and active:
        denom=sum(weights[i%4] for i in active)
        shares={i:remaining*weights[i%4]/denom for i in active}
        used=0.
        for i in sorted(active):
            take=min(caps[i]-allocation[i],shares[i])
            allocation[i]+=take; used+=take
        remaining-=used
        active={i for i in active if caps[i]-allocation[i]>1e-8}
        if used<1e-9:
            break
    return allocation if abs(sum(allocation)-total)<1e-5 else None

def compact_output_budget(schema,max_tokens):
    fields=set((schema or {}).get("properties",{}))
    limits={frozenset(("title","blocks")):640,
            frozenset(("supported","answers_question","reason")):300,
            frozenset(("blocks",)):400,
            frozenset(("scores","feedback")):450}
    return min(max_tokens,limits.get(frozenset(fields),max_tokens))

def known_mechanism_issue(topic,lines):
    """Regression guard, not a script or a substitute for source review.
    https://www.usgs.gov/faqs/why-glacier-ice-blue
    https://nsidc.org/learn/parts-cryosphere/glaciers/glacier-quick-facts
    """
    from autonomous_visual_focus import family
    if family(topic)!="blue_iceberg":
        return ""
    text=" ".join(lines).casefold()
    # The previously approved answer claimed bending creates blue light.
    # Require the actual preferential absorption mechanism in ordinary words.
    if re.search(r"\b(?:bend\w*|refract\w*|brech\w*)\b",text):
        return "Explain selective absorption, not bending/refraction as the cause of the blue color."
    red=bool(re.search(r"\b(?:red|rot\w*)\b",text))
    absorption=bool(re.search(r"\b(?:absorb\w*|soak\w*|swallow\w*|filter\w*|takes? in|absorbier\w*|schluck\w*|aufnehm\w*)\b",text))
    if not (red and absorption):
        return "Explain the supported main cause in simple words: ice preferentially absorbs red light; fewer bubbles can contribute."
    return ""

def retained_indices(count,rejected):
    # Reports are one-based; never delete all clips just because an unknown
    # or malformed index was received.
    drop={i-1 for i in rejected if type(i) is int and 1<=i<=count}
    return [i for i in range(count) if i not in drop]

def optical_source_excerpt(rows):
    """Select literal complete paragraphs supporting the color mechanism."""
    rows=[" ".join(str(row).split()) for row in rows]
    selected=[]
    for row in rows:
        t=row.casefold()
        if ("ice" in t and "red" in t and "absorb" in t and
                ("blue" in t or "light" in t)):
            selected.append(row)
    if not selected:
        return ""
    # Include adjacent context only where it directly discusses ice bubbles.
    for row in rows:
        t=row.casefold()
        if row not in selected and "ice" in t and "bubbl" in t and "light" in t:
            selected.append(row)
    return " ".join(dict.fromkeys(selected))[:3500]

def long_bank_sufficient(seconds,empty_rounds):
    # The 540s minimum is unchanged; 45s reserve remains mandatory.
    return seconds>=650 or (seconds>=585 and empty_rounds>=2)

def single_chapter_schema(field):
    props=({"narration":{"type":"string"}} if field=="chapters" else
           {"passed":{"type":"boolean"},"reason":{"type":"string"}})
    return {"type":"object","properties":props,"required":list(props),"additionalProperties":False}

# V9.3 objective delivery profile. Creative scores remain advisory; the
# measured duration, verified shots and factual reviews are mandatory.
SHORT_MIN_SECONDS=25.
SHORT_MAX_SECONDS=45.
SHORT_MIN_SHOTS=7
SHORT_MAX_SHOTS=12
SHORT_MAX_CUT=4.5

def retention_enabled():
    import os
    return os.getenv("PURFFLE_V93_RETENTION")=="1"

def retention_min_seconds():
    from v918_recovery import enabled
    return 16. if enabled() else SHORT_MIN_SECONDS

def retention_min_shots():
    from v918_recovery import enabled
    return 4 if enabled() else SHORT_MIN_SHOTS

def retention_duration_ok(seconds):
    import math
    return math.isfinite(float(seconds)) and retention_min_seconds()<=float(seconds)<=SHORT_MAX_SECONDS

def retention_words_ok(lines):
    count=sum(len(re.findall(r"\b[\w'-]+\b",str(line))) for line in lines)
    from v918_recovery import enabled
    return (30 if enabled() else 55)<=count<=120 and len(lines)>=(2 if enabled() else 3) and len(set(" ".join(str(x).casefold().split()) for x in lines))==len(lines)

def retention_preferred_cuts(total):
    import math
    return max(SHORT_MIN_SHOTS,min(SHORT_MAX_SHOTS,math.ceil(float(total)/3.5)))

def retention_pool_ready(capacities,total):
    import math
    caps=[float(x) for x in capacities]
    return (retention_duration_ok(total) and retention_min_shots()<=len(caps)<=SHORT_MAX_SHOTS
            and all(math.isfinite(c) and c>=1.5 for c in caps)
            and sum(min(c,SHORT_MAX_CUT) for c in caps)+1e-6>=float(total)
            and 1.5*len(caps)<=float(total))

def retention_spans(total,capacities):
    if not retention_pool_ready(capacities,total):
        return None
    caps=[min(float(c),SHORT_MAX_CUT) for c in capacities]
    spans=[1.5]*len(caps)
    remaining=float(total)-sum(spans)
    weights=(.7,1.15,.85,1.25,1.)
    active={i for i,c in enumerate(caps) if c-spans[i]>1e-8}
    while remaining>1e-7 and active:
        denom=sum(weights[i%len(weights)] for i in active)
        shares={i:remaining*weights[i%len(weights)]/denom for i in active}
        used=0.
        for i in sorted(active):
            take=min(caps[i]-spans[i],shares[i])
            spans[i]+=take
            used+=take
        remaining-=used
        active={i for i in active if caps[i]-spans[i]>1e-8}
        if used<1e-9:
            break
    return spans if abs(sum(spans)-total)<1e-5 else None

def validate_retention_output(duration,footage):
    # Durations refer to actual output timing; distinct source identifiers
    # AND byte hashes are mandatory. No alternate renderer can bypass this.
    if not retention_duration_ok(duration):
        raise RuntimeError(f"v93_measured_short_duration_outside_{int(retention_min_seconds())}_45")
    rows=footage.get("scenes",[])
    timing=footage.get("visual_timeline",[])
    if not retention_min_shots()<=len(rows)<=SHORT_MAX_SHOTS or len(rows)!=len(timing):
        raise RuntimeError(f"v93_unique_shot_count_outside_{retention_min_shots()}_12")
    ids=[(row.get("source"),str(row.get("id",""))) for row in rows]
    hashes=[row.get("sha256") for row in rows]
    if (any(not a or not b for a,b in ids) or len(set(ids))!=len(rows)
            or any(not h for h in hashes) or len(set(hashes))!=len(rows)):
        raise RuntimeError("v93_duplicate_or_unproven_shot")
    spans=[float(row["duration"]) for row in timing]
    if any(not 1.45<=s<=SHORT_MAX_CUT+.05 for s in spans) or abs(sum(spans)-float(duration))>.15:
        raise RuntimeError("v93_shot_timing_invalid")
    return {"state":"passed","duration":float(duration),"distinct_shots":len(rows),
            "longest_cut":round(max(spans),3),"human_quality":"pending",
            "compact_recovery":float(duration)<SHORT_MIN_SECONDS or len(rows)<SHORT_MIN_SHOTS}

def canonical_spoken_lines(blocks):
    # Apply the renderer's actual pinned cleaning rules BEFORE any claim
    # review. The previous comparison used a different punctuation cleaner.
    from simple_story import normalize_spoken_punctuation
    from purffle_shorts.utils import clean_narration
    return [clean_narration(normalize_spoken_punctuation(b["narration"])) for b in blocks]

def next_retention_word_target(words,seconds,target_seconds=32.):
    """Use actual native Piper timing, not an assumed speech rate."""
    import math
    words=int(words); seconds=float(seconds)
    if words<=0 or not math.isfinite(seconds) or seconds<=.6:
        raise ValueError("invalid measured speech timing")
    return max(65,min(120,round(words*(target_seconds-.6)/(seconds-.6))))

def probe_retention_voice(studio,settings,screenplay,directory):
    """Measure candidate WAV; isolate its report from the selected output."""
    import os
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from purffle_shorts.pipeline import END_PAD
    with TemporaryDirectory(prefix="candidate-voice-",dir=str(directory)) as tmp:
        previous=os.environ.get("VOICE_REPORT")
        os.environ["VOICE_REPORT"]=str(Path(tmp)/"voice-report.json")
        try:
            speech=studio._speak(screenplay,Path(tmp),settings)
            total=round(float(speech.duration)+END_PAD,3)
        finally:
            if previous is None:
                os.environ.pop("VOICE_REPORT",None)
            else:
                os.environ["VOICE_REPORT"]=previous
    return total

def documentary_expansion_target(words,seconds,total,target):
    """Calibrate substantive expansion from native audio; never pad or slow it."""
    import math
    words=int(words); seconds=float(seconds)
    if words<=0 or not math.isfinite(seconds) or seconds<=0:
        raise ValueError("invalid measured chapter voice")
    # Aim for at most 18 extra seconds in one chapter, keeping normal chapter
    # length and requiring a separately approved rewrite.
    extra=min(18.,max(10.,float(target)-float(total)))
    return min(185,max(words+25,round(words*(seconds+extra)/seconds)))

def diverse_writer_exclusions(used,failed,*,editing=False):
    """Try every eligible compact writer before resetting a rotation."""
    available={"local:"+tier for tier in compact_model_order("writer")}
    blocked=(set(failed)|(set(used) if editing else set()))&available
    if blocked==available:
        blocked=set(failed)&available
        if blocked==available:
            blocked=set()
    return blocked

def short_narrative_angle(edit):
    return (
        "Open on a specific visible contrast. Explain the cause in ordinary words.",
        "Open on a concrete surprising observation, give a clue and reveal why it happens.",
        "Use an accurate everyday comparison only if helpful, then reveal a memorable visible payoff.",
        "Start with the strongest specific visual fact; lead naturally to a new supported detail."
    )[min(max(0,int(edit)),3)]

def reserve_picture_ready(capacities,total,spares=2):
    """Check if the pool can survive loss of its strongest two intervals."""
    caps=sorted((min(float(c),SHORT_MAX_CUT) for c in capacities),reverse=True)
    return retention_pool_ready(caps,total) and retention_pool_ready(caps[spares:],total)

def recoverable_model_failure(detail):
    # A transport/runtime failure is not proof of corrupt model weights.
    # Integrity, disk, model availability and license errors stay fail-closed.
    return str(detail) in {"Local Qwen JSON generation failed: RuntimeError",
        "Local Qwen JSON generation failed: ConnectionError",
        "Local Qwen startup timeout","Local response failed requested schema",
        "local_tokenizer_unavailable"}

def restore_retryable_models(order,failed,recover_at,retried,now):
    """Only reopen an independent candidate once, after a bounded cooldown."""
    available=[tier for tier in order if tier not in failed]
    if available:
        return available
    eligible=[tier for tier in order if tier in recover_at and tier not in retried and recover_at[tier]<=now]
    if not eligible:
        return []
    tier=eligible[0]
    failed.discard(tier)
    retried.add(tier)
    recover_at.pop(tier,None)
    return [tier]

def direct_mechanism_kind(topic):
    """Recognize the three observed retrieval failures, not arbitrary subjects."""
    text=str(topic).casefold()
    if re.search(r"\bgoats?\b",text) and re.search(r"\b(?:pupils?|eyes?)\b",text):
        return "goat_pupils"
    if re.search(r"\bducks?\b",text) and re.search(r"\b(?:waterproof\w*|water.repellen\w*|feathers?)\b",text):
        return "duck_feathers"
    if re.search(r"\b(?:airplanes?|aeroplanes?|aircraft|planes?)\b",text) and re.search(r"\bwindows?\b",text) and re.search(r"\bholes?\b",text):
        return "aircraft_window_vent"
    if re.search(r"\bcrows?\b",text) and re.search(r"\bfaces?\b",text):
        return "crow_faces"
    if re.search(r"\bwet\s+sand\b",text) and re.search(r"\bdark\w*\b",text):
        return "wet_sand_optics"
    return None

def direct_mechanism_excerpt(kind,paragraphs):
    """Retain literal relevant paragraphs; never invent a missing mechanism."""
    tests={
        "goat_pupils": (r"\b(?:pupils?|eyes?)\b",r"horizontal\w*|rectangul\w*|elongat\w*",r"predator\w*|panoram\w*|forag\w*|locomotion|rotat\w*"),
        "duck_feathers": (r"feather\w*|plumage",r"waterproof\w*|water.repellen\w*",r"micro.structur\w*|microstructur\w*|preen\w*|barbul\w*|barbs"),
        "aircraft_window_vent": (r"window\w*|pane\w*",r"\b(?:vent|bleed|breather|hole)\w*\b",r"pressure"),
        "wet_sand_optics": (r"sand|grain\w*",r"wet|water",r"reflect\w*|scatter\w*|refract\w*|absorb\w*"),
        "crow_faces": (r"\bcrows?\b",r"faces?|masks?",r"recogn\w*|remember\w*|memori\w*|learn\w*|associat\w*|familiar|discriminat\w*"),
    }
    patterns=tests.get(kind)
    if not patterns:
        return ""
    rows=[]
    for paragraph in paragraphs:
        line=str(paragraph).strip()
        if all(re.search(pattern,line,re.I) for pattern in patterns) and line not in rows:
            rows.append(line)
    # Keep whole paragraphs so a length cut cannot change a factual claim.
    selected=[]; size=0
    for line in rows:
        if size+len(line)+1<=3500:
            selected.append(line); size+=len(line)+1
    return "\n".join(selected)

def extra_long_searches(subject):
    """Bounded new vocabulary for previously starved shared video banks."""
    return {
        "volcano": (("lava fountain","volcanic lava lake","basalt lava flow","volcano crater steam"),
                    ("Kilauea lava","volcanic fissure eruption","volcano aerial crater","volcano ash plume")),
        "dolphin": (("wild bottlenose dolphins","dolphin surfacing","dolphins underwater school","dolphin ocean pod"),
                    ("common dolphin swimming","spinner dolphin","dolphin bow riding","wild dolphins jumping"),
                    ("dolphin school","dolphins swimming sea","wild dolphin underwater","dolphin pod ocean"),
                    ("dolphin mother calf","dolphin dorsal fin","dolphin swimming surface","dolphin wildlife footage")),
        "penguin": (("emperor penguin colony","Adelie penguins","gentoo penguin walking","king penguin colony"),("penguins swimming underwater","penguin chicks","penguin rookery","penguin Antarctic ice"),("penguin diving","chinstrap penguin","penguin feeding chick","penguins on snow"),("penguin wild colony","penguin waddling","penguin rockhopper","penguin shoreline")),
        "owl": (("great horned owl","snowy owl","barn owl hunting","eagle owl flying"),("tawny owl","little owl","burrowing owl","long eared owl"),("owl perched branch","owl eyes close up","owl wing flight","wild owl forest"),("short eared owl","barred owl","great grey owl","owl night wildlife")),
        "crocodile": (("Nile crocodile river bank","saltwater crocodile swimming","American crocodile","crocodile basking"),("crocodile underwater","crocodile eyes close up","crocodile walking","crocodile jaws"),("mugger crocodile","freshwater crocodile","crocodile hatchling","crocodile wetlands"),("wild crocodile river","crocodile floating","crocodile tail swimming","crocodile shore")),
        "glacier": (("glacier calving Alaska","glacier ice wall","glacial crevasse","glacier terminus"),("glacier meltwater","glacier mountain valley","glacier retreat landscape","glacier aerial ice"),("glacier Patagonia","glacier Iceland","glacier Greenland","glacier Alaska"),("glacier moving ice","glacier tongue","glacier moraine","glacier blue ice")),
        "elephant": (("African elephant herd","Asian elephant walking","elephant calf mother","elephant waterhole"),("elephant trunk drinking","elephant dust bathing","elephant savanna herd","elephant crossing river"),("elephant ears close up","elephant feeding grass","elephant forest herd","elephant family walking"),("wild elephants grazing","elephant mud bath","elephant calf playing","elephant bush wildlife")),
    }.get(subject,())

def retry_short_plans(topic):
    from v918_recovery import enabled, exact_retry_row, retry_queries
    row=exact_retry_row(topic) if enabled() else None
    if row:
        return [{"object":row["subject"],"visual_search_query":q,"action":"ambient"} for q in retry_queries(topic)]
    text=str(topic).casefold()
    rows=()
    if "crow" in text:
        obj="crow"; rows=("American crow","carrion crow","hooded crow","crow perched branch","crow walking","crow close up head","crow flock","crow flying")
    elif "goat" in text:
        obj="goat"; rows=("goat eye close up","goat face macro","goat grazing","domestic goat face","domestic goat head","goat herd","goat walking")
    elif "duck" in text:
        obj="duck"; rows=("duck preening feathers","duck water droplets feathers","duck swimming close up","duck shaking water","mallard duck swimming","duck feathers close up","duck bathing")
    elif "pink" in text and "sand" in text:
        obj="pink sand beach"; rows=("pink sand beach Bahamas","pink sand beach Bermuda","pink sand beach Indonesia","pink sand shoreline close up","pink sand beach waves","pink beach sand texture")
        import os
        if os.getenv("PURFFLE_V913_RECOVERY")=="1":
            rows+=("Harbour Island pink sand beach","Horseshoe Bay Bermuda pink sand","Elafonisi pink sand beach","Komodo pink beach shoreline","Tangsi pink beach Lombok","pink sand closeup wet shoreline")
    elif "honey" in text:
        obj="honey"; rows=("honey dripping spoon","honey jar close up","honey pouring","honeycomb honey close up","raw honey","honey dipper macro","honey in glass jar","honey thick syrup")
    elif "window" in text and ("airplane" in text or "aircraft" in text):
        obj="airplane window"; rows=("airplane window close up","aircraft cabin window","plane window pane","airplane passenger window","aircraft window interior","airplane window from cabin")
    elif "wet sand" in text:
        obj="wet sand"; rows=("wet sand shoreline","wet sand close up","waves wetting sand","wet sand footprints","wet sand beach texture","wet dry sand boundary")
    elif "lightning" in text:
        import os
        if os.getenv("PURFFLE_V913_RECOVERY")=="1":
            obj="lightning"; rows=("lightning flash thunderstorm","lightning bolt night sky","cloud to ground lightning","lightning storm distant horizon","lightning flash storm clouds","lightning strikes dark sky","lightning over landscape")
        else:
            return []
    elif "onion" in text:
        obj="onion"; rows=("onion chopping close up","onion slicing","onion cut macro","onion peeling","onion cut in half","onions cutting board","onion knife cutting","onion layers close up")
    else:
        return []
    return [{"object":obj,"visual_search_query":query,"action":"ambient"} for query in rows]

def retry_extension_seconds(retention,repairing,delivery,retry):
    if retention and (repairing or delivery or retry):
        return 900
    return 600 if repairing else 480 if delivery or retry else None

# Exact, bounded scientific taxon/category searches. These are discovery hints,
# never substitutes for the license, source metadata or decoded frame gates.
COMMONS_WILDLIFE_CATEGORIES={
    "dolphin":("Videos of Delphinidae","Tursiops truncatus","Stenella longirostris","Delphinus delphis"),
    "penguin":("Videos of Spheniscidae","Aptenodytes forsteri","Pygoscelis adeliae","Pygoscelis papua"),
    "owl":("Strigidae","Tytonidae","Bubo virginianus","Tyto alba","Bubo scandiacus"),
    "crocodile":("Crocodylidae","Crocodylus niloticus","Crocodylus porosus","Crocodylus acutus"),
    "sloth":("Videos of Pilosa","Bradypus variegatus","Bradypus tridactylus","Choloepus hoffmanni","Choloepus didactylus"),
}
def commons_wildlife_queries(subject):
    return tuple("commons-category:"+name for name in COMMONS_WILDLIFE_CATEGORIES.get(subject,()))

def commons_category_search(query):
    if not str(query).startswith("commons-category:"):
        return None
    category=str(query).split(":",1)[1]
    if category not in {x for group in COMMONS_WILDLIFE_CATEGORIES.values() for x in group}:
        raise ValueError("unapproved wildlife category")
    return 'incategory:"'+category+'" filetype:video'
