"""Bounded free second-source retrieval. All returned text is actual API data."""
import json
import re
from urllib.parse import quote

def research_queries(topic, language="en"):
    """General shortened query variants, retaining the question's main nouns."""
    from topic_footage import words, STOP
    clean = re.sub(r"[?!.]+$", "", str(topic)).strip()
    tokens = [w for w in re.findall(r"[\wäöüß]+", clean.casefold())
              if w not in STOP and w not in {"warum","wie","was","sind","die","der","das","wir","uns"}]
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

def europe_pmc_sources(client, topic, language="en", *, exclude_urls=()):
    import requests
    from question_grounding import reference_relevant, answer_signal, has_answer_intent
    from topic_footage import words, STOP
    tokens = [w for w in re.findall(r"[A-Za-z]+", str(topic).lower())
              if w not in STOP and len(w)>2]
    if language != "en" or len(tokens)<2:
        return []
    # Search title/abstract rather than trusting web snippets or a guessed URL.
    query = " AND ".join(f'TITLE_ABS:"{w}"' for w in tokens[:5])
    results=[]
    for candidate_query in dict.fromkeys((query, " AND ".join(
            f'TITLE_ABS:"{w}"' for w in (tokens[:1]+tokens[-2:])))):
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
                if re.fullmatch(r"[0-9]+",pmid):
                    url="https://pubmed.ncbi.nlm.nih.gov/"+pmid+"/"
                elif re.fullmatch(r"PMC[0-9]+",pmcid):
                    url="https://pmc.ncbi.nlm.nih.gov/articles/"+pmcid+"/"
                else:
                    continue
                if url in exclude_urls or len(abstract)<180 or not title:
                    continue
                if not reference_relevant(topic,title,abstract):
                    continue
                shared=(words(topic)-STOP)&words(title+" "+abstract)
                if len(shared)<2:
                    continue
                if has_answer_intent(topic) and not answer_signal(topic,abstract):
                    continue
                score=len(shared)+3*answer_signal(topic,abstract)
                results.append((score,url,title,abstract[:3100]))
        except (requests.RequestException,OSError,ValueError,TypeError,AttributeError,RuntimeError):
            continue
        if results:
            break
    result=[]; seen=set()
    for _,url,title,abstract in sorted(results,key=lambda x:-x[0]):
        if url in seen:
            continue
        seen.add(url)
        result.append({"id":"research-"+str(len(result)+1),"title":title,"url":url,
            "tier":"research_abstract","excerpt":abstract,
            "license":"Source publication terms; use as reference only"})
        if len(result)>=2:
            break
    return result
