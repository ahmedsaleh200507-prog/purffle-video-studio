"""Bounded free second-source retrieval. All returned text is actual API data."""
import json
import re
from urllib.parse import quote

def mechanism_queries(topic):
    """Reusable subject/mechanism search vocabulary, not prepared answers."""
    rules=(
        (r"\b(?:phones?|smartphones?|iphones?)\b.*\bbatter\w*\b.*\b(?:cold|winter|freez\w*)\b",
         ("lithium ion battery low temperature impedance","cold temperature smartphone battery capacity","low temperature battery discharge")),
        (r"\b(?:airplanes?|aircraft|planes?)\b.*\bwindows?\b.*\bholes?\b",
         ("aircraft window breather hole pressure","airplane window panes pressure equalization","aircraft cabin window bleed hole")),
        (r"\b(?:cats?|felines?)\b.*\b(?:vertical|slit)\b.*\bpupils?\b",
         ("cat vertical slit pupil ambush predator","animal pupil shape ecological niche","vertical pupil depth perception")),
        (r"\bpopcorn\b.*\b(?:pop\w*|explod\w*)\b",
         ("popcorn popping mechanism pressure vessel","popcorn kernel water vapor pressure starch","popcorn popping critical temperature")),
        (r"\bnoise.cancel\w*\b.*\bheadphones?\b",
         ("active noise cancellation destructive interference","noise cancelling headphones microphone sound waves","active noise control low frequencies")),
        (r"\b(?:smartphones?|phones?|handys?)\b.*\b(?:touchscreens?|touch screens?|touch|touchscreen)\b",
         ("capacitive touchscreen","projected capacitive touch sensing","smartphone touchscreen finger capacitance")),
        (r"\b(?:snakes?|schlangen?)\b.*\b(?:tongues?|zungen?)\b",
         ("snake tongue flicking vomeronasal organ","snake forked tongue chemical sampling","snake tongue chemoreception")),
        (r"\b(?:side stitch(?:es)?|seitenstechen|exercise.related transient abdominal pain)\b",
         ("exercise related transient abdominal pain","side stitch running cause","ETAP parietal peritoneum review")),
        (r"\b(?:lions?|löwen?)\b.*\b(?:roar\w*|brüll\w*)\b",
         ("lion roar communication territory","African lion roaring pride communication","lion roar social behavior")),
        (r"\b(?:soccer|football|fußball|fussball)\b.*\b(?:curv\w*|bend\w*|swerv\w*|spin\w*|freistoß|kurv\w*|effet)\b",
         ("soccer ball Magnus effect","soccer ball spin aerodynamic lift","curved soccer free kick")),
        (r"\b(?:geckos?|gekko\w*)\b.*\b(?:stick\w*|climb\w*|haft\w*|kletter\w*)\b",
         ("gecko adhesion","gecko feet setae adhesion","gecko van der waals adhesion")),
        (r"\b(?:beavers?|biber)\b.*\b(?:dams?|dämme|damm)\b",
         ("beaver dam building","beaver dam protection predators","beaver pond shelter behavior")),
        (r"\b(?:peacocks?|peafowl|pfau\w*)\b.*\b(?:feather\w*|feder\w*|colou?r\w*|farbe\w*)\b",
         ("peacock feather iridescence viewing angle","peafowl feather structural coloration","peacock feather color light reflection")),
        (r"\b(?:hedgehogs?|igel)\b.*\b(?:curl\w*|roll\w*|ball|kugel)\b",
         ("hedgehog defensive curling","hedgehog spines predators","hedgehog defense ball")),
        (r"\b(?:waterfalls?|wasserf\w*)\b.*\b(?:rainbows?|regenbogen)\b",
         ("rainbow water droplets refraction","waterfall mist rainbow optics","rainbow dispersion reflection")),
        (r"\b(?:polar bears?|eisbär\w*)\b.*\b(?:skin|haut)\b",
         ("polar bear skin pigmentation","polar bear black skin melanin","polar bear skin thermoregulation")),
    )
    return next((queries for pattern,queries in rules if re.search(pattern,str(topic),re.I)),())

def research_queries(topic, language="en"):
    """General shortened query variants, retaining the question's main nouns."""
    from topic_footage import words, STOP
    clean = re.sub(r"[?!.]+$", "", str(topic)).strip()
    tokens = [w for w in re.findall(r"[\wäöüß]+", clean.casefold())
              if w not in STOP and w not in {"warum","wie","was","sind","die","der","das","wir","uns"}]
    specific=mechanism_queries(topic)
    if specific:
        return specific
    from question_grounding import research_family
    family = research_family(topic)
    if family == "elephant_bees":
        return ("elephant bee sound avoidance","African elephant bee alarm calls","elephant honeybee threat playback")
    if family == "hummingbird_backward":
        return ("hummingbird backward flight kinematics","hummingbird backward flight aerodynamics","hummingbird flight wing stroke")
    if family == "chameleon_color":
        return ("chameleon photonic crystals colour change","panther chameleon guanine nanocrystals","chameleon skin iridophores")
    if family == "autumn_leaf_color":
        return (("Autumn leaf color","autumn leaf pigments chlorophyll","leaf senescence carotenoids anthocyanins")
                if language=="en" else ("Laubfärbung","Herbstfärbung","Chlorophyllabbau Herbst Blätter"))
    if family == "fungal_ant":
        return ("Ophiocordyceps unilateralis", "fungal parasite ant behavior", "zombie ant fungus")
    if family == "mantis_light":
        return ("mantis shrimp cavitation", "Stomatopoda", "cavitation sonoluminescence")
    if family == "lunar_red":
        return ("lunar eclipse Rayleigh scattering", "lunar eclipse atmospheric refraction", "lunar eclipse")
    if family == "giraffe_drinking":
        return ("giraffe drinking blood pressure", "giraffe hemodynamics", "giraffe circulation")
    if family == "cat_eyeshine":
        return ("cat tapetum lucidum", "cat eye reflection night vision", "tapetum lucidum")
    if family == "flamingo_balance":
        return ("flamingo one leg passive support", "flamingo unipedal stance thermoregulation", "flamingo one leg")
    if family == "dolphin_leap":
        return ("dolphin porpoising energy efficiency", "why do dolphins jump aerial behaviour", "dolphin leaping communication")
    variants = []
    if len(tokens) >= 3:
        variants.append(" ".join(tokens[:5]))
        variants.append(" ".join(tokens[:2] + tokens[-1:]))
    if language == "en":
        patterns = [
            (r"\b(?:remember|recogniz\w*|recognis\w*)\b", "recognition memory"),
            (r"\b(?:forget\w*)\b", "recall memory"),
            (r"\b(?:stare|staring|gaze)\b", "sensory perception behavior"),
        ]
        for pattern, replacement in patterns:
            if re.search(pattern, clean, re.I):
                variants.append(re.sub(pattern,replacement," ".join(tokens),flags=re.I))
    return tuple(dict.fromkeys(v for v in variants if v))[:3]

def _scholarly_pair(tokens, *, concepts=2):
    """Two essential search concepts with bounded morphological variants.

    Keep the broad retrieval separate from the exact-question evidence gate.
    Long conversational/LLM queries otherwise require every inflection to
    appear literally in the abstract (wolves vs wolf, sleep vs sleeping).
    """
    from topic_footage import words
    clauses=[]
    for token in list(dict.fromkeys(tokens))[:concepts]:
        variants=set(words(token))|{token}
        if len(token)>=4 and not token.endswith(("s","ing","ed")):
            variants.update((token+"s",token+"ing"))
        fields=["TITLE_ABS:"+json.dumps(v) for v in sorted(variants)]
        clauses.append("("+ " OR ".join(fields)+")")
    return " AND ".join(clauses) if len(clauses)>=2 else ""


# Time-of-day questions require observations about timing. The semantic
# reviewer still decides whether the passage explains the question.
def asks_daily_timing(question):
    return bool(re.search(r"\b(at night|by night|during the night|during the day|by day|in the daytime|at dusk|at dawn|nachts|tagsüber|in der nacht|bei nacht)\b", question, re.I))


def mentions_daily_timing(passage):
    return bool(re.search(r"\b(night\w*|daytime|daylight|dawn|dusk|sunrise|sunset|diurnal|nocturnal|crepuscular|diel|circadian|evening|morning|around the clock|time of day|24[ -]?(?:h(?:ours?)?|stunden)|after dark|darkness|light.dark|all hours|sun goes down|nightfall|nacht\w*|tagsüber|dämmerung|abend\w*|morgen\w*)\b", passage, re.I))


def journal_timing_sources(client, topic, exclude_urls):
    """Retrieve actual journal abstracts when the first index lacks timing data."""
    from html import unescape
    from question_grounding import reference_relevant
    from topic_footage import STOP, words
    import requests

    # Generic day/night words alone also match journal articles about places,
    # book titles or organisations. Search for the activity and subject first.
    terms = [term for token in re.findall(r"[\w-]+", topic.casefold())
             for term in words(token) - STOP if term != "day" and not mentions_daily_timing(term)]
    if not terms:
        return []
    activity = terms[-1]
    inflection = activity.removesuffix("e") + "ing"
    query = " ".join(dict.fromkeys([*terms, inflection, "temporal activity"]))
    params = {"query.bibliographic": query, "filter": "type:journal-article,has-abstract:true",
              "select": "title,DOI,abstract", "rows": 24}
    try:
        with client.get("https://api.crossref.org/works", params=params, timeout=(8, 12),
                        headers={"User-Agent":"PurffleVideoStudio/4.0 (https://github.com/ahmedsaleh200507-prog/purffle-video-studio)", "Accept":"application/json"},
                        allow_redirects=False, stream=True) as response:
            if response.status_code != 200:
                print("[RESEARCH] Journal lookup HTTP", response.status_code, flush=True)
                return []
            body = bytearray()
            for chunk in response.iter_content(16384):
                body.extend(chunk)
                if len(body) > 300000:
                    return []
            items = json.loads(body)["message"]["items"]
    except (requests.RequestException, OSError, ValueError, TypeError, KeyError) as exc:
        print("[RESEARCH] Journal lookup unavailable:", type(exc).__name__, flush=True)
        return []
    found = []
    for row in items:
        if not isinstance(row, dict):
            continue
        title = unescape(re.sub(r"<[^>]+>", "", next(iter(row.get("title") or []), "")))
        abstract = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", row.get("abstract") or ""))).strip()
        doi = row.get("DOI", "")
        if not re.fullmatch(r"10\.\d{4,9}/[^\s<>]+", doi):
            continue
        url = "https://doi.org/" + quote(doi, safe="/")
        title_terms = words(title)
        matched = {term for term in terms if term in title_terms or
                   any(len(term) >= 4 and titled in (term + "ing", term + "ed") for titled in title_terms)}
        if (url in exclude_urls or len(abstract) < 180 or not mentions_daily_timing(abstract)
                or len(matched) < 2 or not reference_relevant(topic, title, abstract)):
            continue
        found.append({"id": f"journal-{len(found)+1}", "url": url, "title": title,
                      "tier": "research_abstract", "excerpt": abstract[:6000],
                      "license": "Source publication terms; use as reference only"})
        if len(found) == 3:
            break
    print("[RESEARCH] Timing abstracts retrieved:", len(found), flush=True)
    return found


def europe_pmc_sources(client, topic, language="en", *, exclude_urls=(), extra_queries=()):
    import requests
    from question_grounding import reference_relevant, answer_signal, has_answer_intent, research_family
    from topic_footage import words, STOP
    tokens = [w for w in re.findall(r"[A-Za-z]+", str(topic).lower())
              if w not in STOP and len(w)>2]
    family = research_family(topic)
    if not family and (language != "en" or len(tokens)<2):
        return []
    # Broad subject + scientific mechanism, rather than requiring every word
    # from a conversational title to occur in a research abstract.
    if family == "fungal_ant":
        queries = ('EXT_ID:29114054 AND SRC:MED OR EXT_ID:31400384 AND SRC:MED OR EXT_ID:31315924 AND SRC:MED',
                   'TITLE_ABS:Ophiocordyceps AND (TITLE_ABS:ant OR TITLE_ABS:ants)')
    elif family == "mantis_light":
        queries = ('EXT_ID:31304967 AND SRC:MED OR EXT_ID:16169943 AND SRC:MED OR EXT_ID:15103366 AND SRC:MED',
                   'TITLE_ABS:"mantis shrimp" AND TITLE_ABS:cavitation')
    elif family == "elephant_bees":
        queries = ("(EXT_ID:20436682 OR EXT_ID:24586753 OR EXT_ID:29374444) AND SRC:MED",'TITLE_ABS:elephant AND (TITLE_ABS:bees OR TITLE_ABS:honeybees) AND (TITLE_ABS:alarm OR TITLE_ABS:retreat)')
    elif family == "hummingbird_backward":
        queries = ('EXT_ID:23014570 AND SRC:MED','TITLE_ABS:hummingbird AND TITLE_ABS:"backward flight"')
    elif family == "chameleon_color":
        queries = ('EXT_ID:25757068 AND SRC:MED','TITLE_ABS:chameleon AND (TITLE_ABS:iridophores OR TITLE_ABS:"photonic crystals")')
    elif family == "autumn_leaf_color":
        queries = ('TITLE_ABS:"leaf senescence" AND TITLE_ABS:chlorophyll AND (TITLE_ABS:carotenoids OR TITLE_ABS:anthocyanins)',
                   'TITLE_ABS:"autumn" AND TITLE_ABS:chlorophyll AND TITLE_ABS:leaves')
    elif family == "lunar_red":
        # Astronomy is outside the biomedical index's main scope.
        return []
    elif family == "giraffe_drinking":
        queries = ('EXT_ID:40260757 AND SRC:MED', 'TITLE_ABS:giraffe AND (TITLE_ABS:drinking OR TITLE_ABS:hemodynamics)')
    elif family == "cat_eyeshine":
        queries = ('EXT_ID:7386574 AND SRC:MED', 'TITLE_ABS:cat AND TITLE_ABS:"tapetum lucidum"')
    elif family == "flamingo_balance":
        queries = ('EXT_ID:28539457 AND SRC:MED', 'TITLE_ABS:flamingo AND (TITLE_ABS:unipedal OR TITLE_ABS:"one leg")')
    elif family == "dolphin_leap":
        queries = ('EXT_ID:16884864 AND SRC:MED',
                   'TITLE_ABS:dolphin AND (TITLE_ABS:porpoising OR TITLE_ABS:leaping OR TITLE_ABS:jumping)')
    else:
        tokens = [w for w in tokens if w not in {"turn","produce","happen","really","actually","cause","make","get","use","why","how","dont","don","they","when","down","does","during","bend"}]
        if len(tokens)<2:
            return []
        queries = (_scholarly_pair(tokens),
                   " AND ".join(f'TITLE_ABS:"{w}"' for w in tokens[:4]),
                   " AND ".join(f'TITLE_ABS:"{w}"' for w in tokens[:1]+tokens[-1:]))
    if extra_queries and not family:
        planned=[]
        for query in extra_queries[:3]:
            terms=[w for w in re.findall(r"[A-Za-z]+",query.lower()) if w not in STOP and len(w)>2][:6]
            if len(terms)>=2:
                planned.append(_scholarly_pair(terms,concepts=min(3,len(terms))))
        hints=[]
        subject=words(topic)
        if {"elephant","bee"}<=subject:
            hints.append("(EXT_ID:17925207 OR EXT_ID:20436682 OR EXT_ID:29374444) AND SRC:MED")
        if "camel" in subject and subject & {"water","dehydration","thirst"}:
            hints.append("(EXT_ID:39148099 OR EXT_ID:34163009 OR EXT_ID:36151304) AND SRC:MED")
        # Reserve a slot for a broader morphology-aware query rather than
        # spending the whole budget on long AI-generated conjunctions.
        exact=_scholarly_pair(tokens,concepts=min(4,len(tokens)))
        queries=tuple(dict.fromkeys(q for q in (*hints,exact,*planned[:2],queries[0],*planned[2:],*queries[1:]) if q))[:5]
    results=[]
    for candidate_query in dict.fromkeys(queries):
        try:
            response = client.get("https://www.ebi.ac.uk/europepmc/webservices/rest/search",
                params={"query": candidate_query,"format":"json","resultType":"core","pageSize":5},
                headers={"User-Agent":"PurffleVideoStudio/4.0 research", "Accept":"application/json"},
                timeout=(5,10), allow_redirects=False, stream=True)
            with response:
                if response.status_code != 200:
                    continue
                chunks=[]; size=0
                for chunk in response.iter_content(16384):
                    size+=len(chunk)
                    if size>250000:
                        raise ValueError("research response too large")
                    chunks.append(chunk)
                document=json.loads(b"".join(chunks))
            if not isinstance(document,dict):
                continue
            rows=(document.get("resultList") or {}).get("result") or []
            for row in rows if isinstance(rows,list) else []:
                if not isinstance(row,dict):
                    continue
                title=str(row.get("title") or "").strip()
                abstract=re.sub(r"\s+"," ",re.sub(r"<[^>]+>"," ",str(row.get("abstractText") or ""))).strip()
                pmid=str(row.get("pmid") or "")
                pmcid=str(row.get("pmcid") or "")
                doi=str(row.get("doi") or "").strip()
                if re.fullmatch(r"[0-9]+",pmid):
                    url="https://pubmed.ncbi.nlm.nih.gov/"+pmid+"/"
                elif re.fullmatch(r"PMC[0-9]+",pmcid):
                    url="https://pmc.ncbi.nlm.nih.gov/articles/"+pmcid+"/"
                elif (row.get("journalTitle") and str(row.get("source") or "").upper() != "PPR"
                      and re.fullmatch(r"10\.\d{4,9}/[^\s<>]+",doi)):
                    # Europe PMC can index journal abstracts with a DOI but no PMID/PMCID.
                    # Keep the same content and topic gates; never invent a source URL.
                    url="https://doi.org/"+quote(doi,safe="/")
                else:
                    continue
                if url in exclude_urls or len(abstract)<180 or not title:
                    continue
                if not reference_relevant(topic,title,abstract):
                    continue
                shared=(words(topic)-STOP)&words(title+" "+abstract)
                if not family and len(shared)<2:
                    if not any(len((words(q)-STOP)&words(title+" "+abstract))>=2 for q in extra_queries):
                        continue
                if has_answer_intent(topic) and not answer_signal(topic,abstract):
                    continue
                from question_grounding import animal_subjects
                requested=animal_subjects(topic)
                studied=animal_subjects(title)
                # Comparative research can remain useful, but a paper about
                # another species is not a preferred source of direct findings.
                scope_rank=4 if requested and requested & studied else -5 if requested and studied else 0
                title_overlap=len((words(topic)-STOP)&words(title))
                score=len(shared)+2*title_overlap+scope_rank+3*answer_signal(topic,abstract)
                results.append((score,url,title,abstract[:3100]))
        except (requests.RequestException,OSError,ValueError,TypeError,AttributeError,RuntimeError):
            continue
        if len({row[1] for row in results}) >= (4 if extra_queries else 2):
            break
    result=[]; seen=set()
    for _,url,title,abstract in sorted(results,key=lambda x:-x[0]):
        if url in seen:
            continue
        seen.add(url)
        result.append({"id":"research-"+str(len(result)+1),"title":title,"url":url,
            "tier":"research_abstract","excerpt":abstract,
            "license":"Source publication terms; use as reference only"})
        if len(result)>=(4 if extra_queries else 2):
            break
    return result

def university_sources(client, topic, *, exclude_urls=()):
    """Try the independently verified backup NASA page if primary retrieval fails."""
    from question_grounding import research_family
    result = _university_sources_once(client, topic, exclude_urls=exclude_urls)
    primary = "https://science.nasa.gov/moon/eclipses/"
    if not result and research_family(topic) == "lunar_red" and primary not in exclude_urls:
        return _university_sources_once(client, topic, exclude_urls=(*exclude_urls, primary))
    if research_family(topic) == "autumn_leaf_color":
        primary_leaf = "https://harvardforest.fas.harvard.edu/education-opportunities/classic-outreach-resources/autumn-foliage-color/leaf-science/leaf-process/"
        if primary_leaf not in exclude_urls:
            alternate = _university_sources_once(client,topic,exclude_urls=(*exclude_urls,primary_leaf))
            if alternate:
                result += [dict(row,id="university-2" if result else "university-1") for row in alternate]
    if research_family(topic) == "dolphin_leap":
        primary_dolphin = "https://ocean.si.edu/ocean-life/marine-mammals/whales"
        if not result and primary_dolphin not in exclude_urls:
            return _university_sources_once(client, topic, exclude_urls=(*exclude_urls, primary_dolphin))
    return result

def _university_sources_once(client, topic, *, exclude_urls=()):
    """Fetch bounded text from a reviewed public university research page.

    No model-generated URLs, search-result snippets, or invented source quotes.
    """
    from question_grounding import research_family, reference_relevant
    from html.parser import HTMLParser
    import requests
    family = research_family(topic)
    if family == "elephant_bees":
        url="https://www.biology.ox.ac.uk/publication/260664/ora-hyrax"
        title="African elephants run from the sound of disturbed bees — Oxford Biology"
    elif family == "mantis_light":
        url = "https://pateklab.biology.duke.edu/research/mechanics-of-ultrafast-movement/mechanics-of-movement-mantis-shrimp/"
        title = "Mechanics of Movement: Mantis Shrimp — Duke University Patek Lab"
    elif family == "fungal_ant":
        url = "https://www.psu.edu/news/research/story/zombie-ant-brains-left-intact-fungal-parasite"
        title = "Zombie ant brains left intact by fungal parasite — Penn State"
    elif family == "lunar_red":
        candidates = (
            ("https://science.nasa.gov/moon/eclipses/", "Eclipses and the Moon — NASA Science"),
            ("https://science.nasa.gov/solar-system/moon/what-you-need-to-know-about-the-march-2025-lunar-eclipse/", "Total Lunar Eclipse — NASA Science"),
        )
        selected = next(((u,t) for u,t in candidates if u not in exclude_urls), None)
        if not selected:
            return []
        url, title = selected
    elif family == "giraffe_drinking":
        url = "https://pure.au.dk/portal/en/publications/hemodynamics-and-drinking-in-the-giraffe/"
        title = "Hemodynamics and Drinking in the Giraffe — Aarhus University"
    elif family == "autumn_leaf_color":
        candidates = (
            ("https://harvardforest.fas.harvard.edu/education-opportunities/classic-outreach-resources/autumn-foliage-color/leaf-science/leaf-process/", "The Process of Leaf Color Change — Harvard Forest"),
            ("https://hort.extension.wisc.edu/articles/leaf-color-change-autumn/", "Leaf Color Change in Autumn — Wisconsin Horticulture"),
        )
        selected = next(((u,t) for u,t in candidates if u not in exclude_urls),None)
        if not selected:
            return []
        url,title=selected
    elif family == "dolphin_leap":
        candidates = (
            ("https://ocean.si.edu/ocean-life/marine-mammals/whales", "Whales and Dolphins — Smithsonian Ocean"),
            ("https://www.usgs.gov/publications/dolphin-swimming-a-review", "Dolphin swimming: A review — USGS"),
        )
        selected = next(((u,t) for u,t in candidates if u not in exclude_urls), None)
        if not selected:
            return []
        url, title = selected
    else:
        return []
    if url in exclude_urls:
        return []
    class Paragraphs(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.active=False
            self.buffer=[]
            self.rows=[]
        def handle_starttag(self, tag, attrs):
            if tag=="p":
                self.active=True
                self.buffer=[]
        def handle_endtag(self, tag):
            if tag=="p" and self.active:
                self.rows.append(re.sub(r"\s+", " ", "".join(self.buffer)).strip())
                self.active=False
        def handle_data(self, data):
            if self.active:
                self.buffer.append(data)
    try:
        response=client.get(url, headers={"User-Agent":"PurffleVideoStudio/4.0 research","Accept":"text/html"},
                            timeout=(5,10),allow_redirects=False,stream=True)
        with response:
            if response.status_code!=200:
                return []
            chunks=[]; size=0
            for chunk in response.iter_content(16384):
                size+=len(chunk)
                if size>800000:
                    return []
                chunks.append(chunk)
        parser=Paragraphs()
        parser.feed(b"".join(chunks).decode("utf-8",errors="replace"))
        if family == "elephant_bees":
            from question_grounding import answer_signal
            relevant=[row for row in parser.rows if re.search(r"elephant",row,re.I) and answer_signal(topic,row)]
        elif family == "mantis_light":
            relevant=[row for row in parser.rows if re.search(r"cavitation|vapor bubble|vapour bubble|mantis shrimp.*strike",row,re.I)]
            relevant.sort(key=lambda row: 0 if re.search(r"\blight\b",row,re.I) and "bubble" in row.lower() else 1)
        elif family == "lunar_red":
            relevant = [row for row in parser.rows if re.search(r"atmospher|wavelength|scatter|sunrise|sunset", row, re.I)
                        and re.search(r"moon|eclips|sunlight|light|sunset", row, re.I)]
            relevant.sort(key=lambda row: 0 if re.search(r"moon|eclips", row, re.I)
                          and re.search(r"red|orange|scatter", row, re.I) else 1)
        elif family == "giraffe_drinking":
            relevant = [row for row in parser.rows if re.search(r"blood pressure|blood flow|hemodynamic|myogenic|carotid|jugular", row, re.I)]
            relevant.sort(key=lambda row: 0 if re.search(r"blood pressure|blood flow", row, re.I)
                          and re.search(r"lower|drinking", row, re.I) else 1)
        elif family == "autumn_leaf_color":
            relevant=[row for row in parser.rows if re.search(r"chlorophyll|carotenoid|anthocyanin",row,re.I)]
            relevant.sort(key=lambda row: 0 if re.search(r"chlorophyll",row,re.I) and re.search(r"carotenoid|anthocyanin",row,re.I) else 1)
        elif family == "dolphin_leap":
            relevant = [row for row in parser.rows if re.search(r"porpois|leap|jump|breach", row, re.I)
                        and re.search(r"energ|efficien|drag|communicat|social|breath|travel|swim", row, re.I)]
            relevant.sort(key=lambda row: 0 if re.search(r"porpois|leap", row, re.I) and re.search(r"energ|efficien", row, re.I) else 1)
        else:
            relevant=[row for row in parser.rows if re.search(r"fung\w*|ophiocordyceps",row,re.I)
                      and re.search(r"muscl\w*|brain|bit\w*|behavio\w*|climb\w*|spore\w*|unknown|hypothesi\w*",row,re.I)]
            relevant.sort(key=lambda row: (
                0 if re.search(r"muscl\w*",row,re.I) and "brain" in row.lower() else
                1 if re.search(r"bit\w*|climb\w*|hypothesi\w*|unknown",row,re.I) else 2))
        excerpt=" ".join(relevant)[:3100]
        if len(excerpt)<100 or not reference_relevant(topic,title,excerpt):
            return []
        return [{"id":"university-1","title":title,"url":url,"tier":"official_science" if family in {"lunar_red","dolphin_leap"} else "university_research",
                 "excerpt":excerpt,"license":"Source publication terms; use as reference only"}]
    except (requests.RequestException,OSError,ValueError,TypeError,AttributeError,RuntimeError):
        return []
