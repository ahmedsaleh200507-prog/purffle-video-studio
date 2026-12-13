"""Opt-in audience-first long documentary pilot, isolated from Shorts."""
import os
import re
import unicodedata

CHAPTERS = 8
MIN_SECONDS = 180
MAX_SECONDS = 720
MIN_WORDS = 560

def enabled():
    return os.getenv("PURFFLE_LONG_AUDIENCE_V2") == "1"

def normalize_visual(value):
    """Repair typography, not the subject's identity."""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[‐‑‒–—]", "-", text)
    text = re.sub(r"[‘’]", "'", text)
    text = re.sub(r"[,/():]", " ", text)
    return " ".join(text.split()).strip(" -'")

def validate_outline(raw):
    from long_generic import OUTLINE_SCHEMA
    rows = raw.get("sections") if isinstance(raw, dict) else None
    if not isinstance(rows,list) or len(rows)!=CHAPTERS:
        raise ValueError("outline needs exactly eight chapters")
    output=[]
    seen=set()
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"title","visual_subject","visual_search_query"}:
            raise ValueError("outline requires title, subject and query")
        title=" ".join(str(row["title"]).split())
        subject=normalize_visual(row["visual_subject"]).lower()
        query=normalize_visual(row["visual_search_query"]).lower()
        if not 5<=len(title)<=120 or title.casefold() in seen:
            raise ValueError("unique meaningful chapter titles required")
        if not re.fullmatch(r"[a-z0-9][a-z0-9 '\-]{2,49}",subject) or len(subject.split())>5:
            raise ValueError("invalid visual subject: "+subject[:50])
        if not re.fullmatch(r"[a-z0-9][a-z0-9 '\-]{3,99}",query) or len(query.split())>12:
            raise ValueError("invalid visual query: "+query[:100])
        if not set(subject.split()) <= set(query.split()):
            query=subject+" "+query
            if len(query)>100 or len(query.split())>12:
                query=subject
        output.append(dict(title=title,visual_subject=subject,visual_search_query=query))
        seen.add(title.casefold())
    return output

def validate_chapter(raw):
    from long_script import count_words
    rows=raw.get("chapters") if isinstance(raw,dict) else None
    if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict):
        raise ValueError("one chapter required")
    row=rows[0]
    narration=" ".join(str(row.get("narration","")).split())
    n=count_words(narration)
    if not 70<=n<=180:
        raise ValueError(f"chapter has {n} words; rewrite to about 95")
    if not re.search(r"[.!?][\"']?$",narration) or re.search(r"\b(?:subscribe|like this video|abonnier\w*)\b",narration,re.I):
        raise ValueError("complete narration, no channel prompts")
    return narration

def request(client,prompt,schema,name,validator):
    from long_generic import _completion
    feedback=""
    for attempt in range(3):
        try:
            return validator(_completion(client,prompt+feedback,schema,name,max_tokens=2600,fallback=attempt==2))
        except (ValueError,TypeError,KeyError,IndexError) as exc:
            feedback="\nCorrect this previous rejection: "+str(exc)[:180]+". Return the corrected complete JSON."
            print("[LONG V2 REPAIR]",name,attempt+1,str(exc)[:180],flush=True)
    raise RuntimeError(name+" exhausted: "+feedback)

def build(topic,language,client=None):
    from long_generic import OUTLINE_SCHEMA, LANGUAGES
    from long_script import CHAPTER_SCHEMA
    from production_checkpoint import get_script_part,put_script_part
    if client is None:
        from long_llm import get_long_client
        client=get_long_client()
    identity=[topic,language,"audience-v2"]
    outline=get_script_part("audience-outline",identity)
    if outline is None:
        outline=request(client,
            f"Plan exactly eight distinct chapters for a gripping true documentary about {topic!r}. "
            f"Titles in {LANGUAGES[language]}. Begin with a concrete surprising observation, give a useful answer immediately, "
            "then reveal increasingly surprising related facts and consequences. Finish with a satisfying payoff, not a recap. "
            "Each section must introduce a new idea and a filmable subject. Use common real footage subjects, no imaginary scenes. "
            "Use simple ASCII English nouns for visual_subject (one to four words) and visual_search_query containing those words. "
            "Output sections array with exactly title, visual_subject, visual_search_query for each chapter.",
            OUTLINE_SCHEMA,"audience_outline",validate_outline)
        put_script_part("audience-outline",identity,outline)
    else:
        outline=validate_outline({"sections":outline})
    written=[]
    for i,section in enumerate(outline):
        key=f"audience-chapter-{i+1}"
        chapter_id=[*identity,section]
        narration=get_script_part(key,chapter_id)
        if narration is None:
            # Give the writer the entire narrative arc and earlier text, not
            # seven disconnected prompts that repeat the opening.
            previous="\n".join(x["narration"] for x in written)[-5500:]
            narration=request(client,
                f"Write ONLY chapter {i+1} of eight for a true documentary about {topic!r}. "
                f"Language {LANGUAGES[language]}. Chapter: {section['title']}. "
                f"Full arc: {', '.join(x['title'] for x in outline)}. "
                f"Previous narration (never repeat): {previous or 'none'}. "
                "Aim for 85-105 spoken words, around seven short sentences. Use ordinary conversational words, concrete observations, "
                "a surprising fact or contrast, a clear explanation and a natural transition. Deliver value in the opening sentence. "
                "No fake cliffhangers, sensational invented claims, unverified statistics, invented sources, quotations or repetition. "
                "Never imply stock footage depicts a specific event. End with a payoff only in chapter eight. "
                "Return a chapters array with exactly one object containing title and narration.",
                CHAPTER_SCHEMA,"audience_chapter",validate_chapter)
            put_script_part(key,chapter_id,narration)
        written.append(dict(section,narration=narration))
        print(f"[LONG V2 SCRIPT] {i+1}/{CHAPTERS}",flush=True)
    return written

def allocate_picture_seconds(capacities,total):
    """Use distinct measured motion; balance cuts, never pad or freeze."""
    caps=[float(x) for x in capacities]
    if not caps or min(caps)<=0 or sum(caps)<total+.05:
        return None
    if os.getenv("PURFFLE_V9_PILOT")=="1":
        from v9_quality import varied_allocation
        return varied_allocation(caps,total)
    remaining=float(total)
    allocation=[0.0]*len(caps)
    active=set(range(len(caps)))
    while active:
        share=remaining/len(active)
        limited=[i for i in active if caps[i]<share]
        if not limited:
            for i in active: allocation[i]=share
            break
        for i in limited:
            allocation[i]=caps[i]
            remaining-=caps[i]
            active.remove(i)
    return allocation
