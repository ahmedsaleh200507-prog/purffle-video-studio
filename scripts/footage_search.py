"""Fair, bounded provider discovery; downloads and neural checks stay sequential."""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import time


def discover(registry, sources, queries, deadline, *, workers=4):
    sources = list(dict.fromkeys(sources))
    queries = list(dict.fromkeys(q.strip() for q in queries if q.strip()))[:6]
    seen = {source: set() for source in sources}
    pool = ThreadPoolExecutor(max_workers=max(1, min(4, workers)))
    def search(source, query):
        if time.monotonic() >= deadline:
            return []
        client = getattr(registry, 'client', None)
        if hasattr(client, '_context'):
            client._context.deadline = deadline
        return registry.search(source, query)
    try:
        for query in queries:
            if time.monotonic() >= deadline:
                return
            # Return complete provider lists. StrictVisuals must rank ALL
            # candidates before imposing its download limit: a relevant fifth
            # result can outrank four superficially similar first results.
            pending = {pool.submit(search, source, query): source for source in sources
                       if source not in getattr(registry, '_circuit', ())}
            while pending:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                ready, _ = wait(pending, timeout=remaining, return_when=FIRST_COMPLETED)
                if not ready:
                    return
                # Deterministic provider preference when multiple results are ready.
                for future in sorted(ready, key=lambda f: sources.index(pending[f])):
                    source = pending.pop(future)
                    try:
                        candidates = future.result()
                    except Exception as exc:
                        if hasattr(registry, 'event'):
                            registry.event(source, 'search_exception', query, detail=type(exc).__name__)
                        candidates = []
                    fresh = []
                    for candidate in candidates:
                        if candidate.key not in seen[source]:
                            seen[source].add(candidate.key)
                            fresh.append(candidate)
                    yield source, fresh
    finally:
        # Pending requests never survive the stage. Running HTTP calls observe
        # JsonClient's shared scene deadline and bounded connect/read timeouts.
        pool.shutdown(wait=True, cancel_futures=True)


def discover_portrait_first(registry, sources, queries, deadline, deferred, *, workers=4):
    """Across the available providers: portrait first, unknown size next,
    landscape/square last. Reserve a bounded window for fallback downloads.
    Search is shared; no duplicate API searches just to change orientation.
    """
    start=time.monotonic()
    budget=max(0.,deadline-start)
    portrait_deadline=start+budget*.42
    unknown_deadline=start+budget*.58
    unknown=[]
    for source,candidates in discover(registry,sources,queries,portrait_deadline,workers=workers):
        vertical=[]
        for item in candidates:
            w,h=int(item.width or 0),int(item.height or 0)
            if w<=0 or h<=0:
                unknown.append((source,item))
            elif h>w:
                vertical.append(item)
            else:
                deferred.append((source,item))
        if vertical:
            yield source,vertical,"portrait",portrait_deadline
    # Unknown metadata must not be assumed to mean landscape. Check the
    # downloaded file before letting it enter the landscape fallback.
    for source in dict.fromkeys(src for src,_ in unknown):
        yield source,[item for src,item in unknown if src==source],"unknown_orientation",unknown_deadline
    # Measured nonportrait candidates discovered during earlier phases
    # can also be appended by the caller. Keep all candidates unique.
    deferred.sort(key=lambda row:(-min(int(row[1].width or 0),int(row[1].height or 0)),
                                  -max(int(row[1].width or 0),int(row[1].height or 0))))
    for source in dict.fromkeys(src for src,_ in deferred):
        seen=set()
        items=[]
        for src,item in deferred:
            if src==source and item.key not in seen:
                seen.add(item.key)
                items.append(item)
        if items:
            yield source,items,"landscape_fallback",deadline


def topic_source_order(topic, sources):
    """Prioritize relevant existing indexes; never introduce a new provider."""
    from v918_recovery import enabled, source_order
    recovery_order=source_order(topic,sources) if enabled() else None
    if recovery_order is not None:
        return recovery_order
    import re
    from topic_footage import words
    text=str(topic).casefold()
    # Proper nouns (Mars, Venus) are not English plurals. Use raw tokens
    # alongside normalized stock vocabulary for provider routing only.
    terms=words(topic)|set(re.findall(r"[a-zäöüß]+",text))
    from geography_policy import primary_region
    if primary_region(topic):
        preferred=("wikimedia-video","archive-video","nps-video","usgs-video","pixabay","nasa-video")
    elif terms & {"moon","planet","space","rocket","mars","venus","mercury","jupiter","saturn","uranus","neptune","sun","astronaut","eclipse","galaxy","telescope"}:
        preferred=("nasa-video","wikimedia-video","pixabay","coverr-video")
    elif terms & {"volcano","lava","earthquake","geyser","glacier","geology","hurricane","landslide"}:
        preferred=("usgs-video","nps-video","wikimedia-video","pixabay","coverr-video")
    elif terms & {"forest","leaf","leaves","foliage","autumn","river","mountain","waterfall","flower"} or "herbst" in text:
        preferred=("pixabay","freenaturestock-video","wikimedia-video","nps-video","coverr-video")
    else:
        preferred=("pixabay","wikimedia-video","coverr-video","freenaturestock-video")
        from question_grounding import animal_subjects
        if animal_subjects(topic):
            preferred=("pixabay","wikimedia-video","nps-video","archive-video","coverr-video","freenaturestock-video")
            # NASA is not a wildlife catalogue. Do not query astronaut footage
            # for an ordinary terrestrial/marine animal (e.g. mechanical seals).
            sources=[s for s in sources if s!="nasa-video"]
    allowed=[s for s in dict.fromkeys(sources) if "pexels" not in s.casefold()]
    return [s for s in preferred if s in allowed]+[s for s in allowed if s not in preferred]


def theme_provider_sequence(sources,queues,subject_words,*,provider_attempts=None):
    """Prefer a relevant established index over a merely fresh provider hit."""
    from topic_footage import words
    # A generic hit on one word ("cable") must not outrank a provider
    # describing the entire subject ("fiber optic cable").
    from autonomous_shorts import enabled as autonomous_enabled
    def overlap(item):
        actual=words(getattr(item,"text",""))
        actual |= words((getattr(item,"extra",{}) or {}).get("source_title",""))
        return len(subject_words & actual)
    if autonomous_enabled():
        # Keep the strongest complete subject match ahead of partial matches.
        # Among equally relevant providers, rotate toward those that have
        # received fewer real validation attempts across earlier search turns.
        attempts=provider_attempts or {}
        return sorted(sources,key=lambda src:(
            -max((overlap(item) for item in queues[src]),default=0),
            attempts.get(src,0),
            sources.index(src)))
    return sorted(sources,key=lambda src:(
        not any(subject_words & words(getattr(item,"text","")) for item in queues[src]),
        sources.index(src)))

class TopicCandidateCatalog:
    """One per-video candidate catalog. Query results are NOT approvals.
    Each consumer receives fresh copies; duration, license and pixels are
    still checked by StrictVisuals. No signed URL is persisted to disk.
    """
    def __init__(self,registry,topic):
        self.registry=registry
        self.topic=topic
        self.searched=set()
        self.entries={}
        self.query_results={}
        self.excluded=set()
        self.rejected_intervals=set()
        self.validation_attempts = {}
        # Transient errors may be retried on a subsequent recovery pass,
        # not again for the same asset, interval and role in this pool.
        self.attempted_scopes = set()
        self.transient_scopes = set()
        self.retried_scopes = set()
        self.retained_retry_downloads = set()
        self.searches=0
        self.reused=0

    def begin_recovery(self):
        # A timeout is not evidence against a clip. Retry only once, only
        # when a new recovery window actually exists; semantic rejections
        # remain in the existing permanent rejection sets.
        retry=self.transient_scopes-self.retried_scopes
        self.attempted_scopes.difference_update(retry)
        self.retried_scopes.update(retry)
        self.transient_scopes.clear()
        return len(retry)

    def reject_interval(self,subject,key,seconds):
        self.rejected_intervals.add((str(subject).strip().casefold(),key,round(float(seconds),3)))

    def interval_rejected(self,subject,key,seconds):
        return (str(subject).strip().casefold(),key,round(float(seconds),3)) in self.rejected_intervals

    def stats(self):
        return {"unique_provider_queries":self.searches,
                "rejected_exact_intervals":len(self.rejected_intervals),
                "catalog_assets":len({k[2] for k in self.entries}),
                "unique_validation_scopes":len(self.attempted_scopes),
                "reused_candidate_offers":self.reused}

    def batches(self,subject,queries,sources,deadline,*,eligible=lambda item:True, seconds=0.):
        from copy import deepcopy
        from topic_footage import subject_terms,words
        subject=str(subject).casefold().strip()
        subject_words=subject_terms(subject)
        sources=topic_source_order(self.topic,sources)
        enabled=getattr(self.registry,"enabled",None)
        if isinstance(enabled,(list,tuple,set)):
            sources=[source for source in sources if source in enabled]
        import os
        if os.getenv("PURFFLE_NO_ATTRIBUTION")=="1":
            sources=[source for source in sources if source!="coverr-video"]
        offered=set()

        def emit(sources, *, max_rounds=None, fresh_keys=()):
            queues={}
            for source in sources:
                # The same provider asset may appear under several aliases.
                # Reuse only results for the same normalized visible subject;
                # the consumer still checks the current semantic contract.
                rows={key:item for (obj,src,key),item in self.entries.items()
                      if subject_terms(obj)==subject_words and src==source and key not in offered
                      and key not in self.excluded and eligible(item)}
                rows=list(rows.values())
                # Explicit subject tags are a ranking cue, never a proof or
                # eligibility gate. Relevant landscape precedes unrelated HD.
                rows.sort(key=lambda i:(not bool(subject_words & words(getattr(i,"text",""))),
                                        self.validation_attempts.get(i.key,0),
                                        not (i.height>i.width>0),
                                        -min(float(getattr(i,"duration",0) or 0),seconds),
                                        i.key not in fresh_keys,i.rank,-min(i.width or 0,i.height or 0)))
                queues[source]=rows
            # Fresh candidate lists from all available indexes are collected
            # before expensive inference. Prefer a directly named subject
            # over vague tags, without treating metadata as visual proof.
            source_sequence=list(sources)
            if os.getenv("PURFFLE_THEME_BEST_OF")=="1":
                provider_attempts={src:0 for src in source_sequence}
                for (obj,src,key) in self.entries:
                    if src in provider_attempts and subject_terms(obj)==subject_words:
                        provider_attempts[src]+=self.validation_attempts.get(key,0)
                source_sequence=theme_provider_sequence(source_sequence,queues,subject_words,
                    provider_attempts=provider_attempts)
            elif fresh_keys:
                source_sequence.sort(key=lambda src: (
                    not any(i.key in fresh_keys and subject_words & words(getattr(i,"text",""))
                            for i in queues[src]),
                    not any(i.key in fresh_keys for i in queues[src])))
            rounds=0
            while any(queues.values()) and (max_rounds is None or rounds<max_rounds):
                rounds+=1
                for source in source_sequence:
                    if time.monotonic()>=deadline:
                        return
                    rows=queues[source]
                    # Pass the complete provider list to the existing license,
                    # subject, crop and metadata ranker before its download cap.
                    # Two arbitrary entries hid valid candidates in #42.
                    chunk=[i for i in rows if i.key not in offered and i.key not in self.excluded and eligible(i)]
                    rows.clear()
                    if chunk:
                        offered.update(i.key for i in chunk)
                        self.reused+=sum(i.key not in fresh_keys for i in chunk)
                        yield source,[deepcopy(i) for i in chunk],"topic_catalog",deadline

        queries=list(dict.fromkeys(str(q).strip() for q in queries if str(q).strip()))[:6]
        from v918_recovery import enabled, exact_retry_row
        row=exact_retry_row(self.topic) if enabled() else None
        if row and row["subject"] in {"sloth","crocodile"} and "wikimedia-video" in sources:
            from v9_quality import commons_wildlife_queries
            # Rotate one fresh category into each turn, leaving ordinary aliases.
            fresh=[q for q in commons_wildlife_queries(row["subject"]) if ("wikimedia-video",q.casefold()) not in self.searched]
            if fresh:
                queries=[fresh[0],*queries[:5]]
        # Populate every alias already fetched before spending another API
        # request. Previous successful metadata is reusable across cuts.
        for query in queries:
            for source in sources:
                for item in self.query_results.get((source,query.casefold()),()):
                    self.entries.setdefault((subject,source,item.key),item)
        # A new explicit subject variant must actually reach providers before
        # cached generic results consume its entire shot deadline. On a repeat
        # query, cached candidates can still compete without extra requests.
        primary_fresh=any((src,query.casefold()) not in self.searched
            and src not in getattr(self.registry,"_circuit",()) for query in queries for src in sources)
        # A cache count alone is not a usable picture pool. Unknown-length
        # records must not crowd out a fresh subject alias. Reuse a substantial
        # eligible, known-duration pool immediately only when this query set
        # has no previously exhausted alias. Otherwise discover the fresh alias
        # first and merge it with the cache before the existing ranker.
        prior_alias=any((src,query.casefold()) in self.searched
                        for query in queries for src in sources)
        cached_ready=len({key for (obj,src,key),item in self.entries.items()
                         if subject_terms(obj)==subject_words and src in sources
                         and key not in self.excluded and eligible(item)
                         and float(getattr(item,"duration",0) or 0)>=3.25})
        if not primary_fresh or (not prior_alias and cached_ready>=4):
            yield from emit(sources,max_rounds=1)
        for query in queries:
            if time.monotonic()>=deadline:
                return
            for source in sources:
                for item in self.query_results.get((source,query.casefold()),()):
                    self.entries.setdefault((subject,source,item.key),item)
            pending=[s for s in sources if (s,query.casefold()) not in self.searched
                     and s not in getattr(self.registry,"_circuit",())
                     and (not query.startswith("commons-category:") or s=="wikimedia-video")]
            if not pending:
                continue
            # A provider group may take most of the remaining inference time.
            # Harvest a bounded metadata round across all indexes first,
            # then compare candidates. No extra downloads or weaker gates.
            search_deadline=min(deadline,time.monotonic()+18)
            fresh_keys=set()
            for source,items in discover(self.registry,pending,[query],search_deadline):
                self.searched.add((source,query.casefold()))
                self.searches+=1
                self.query_results[(source,query.casefold())]=[deepcopy(item) for item in items]
                for item in items:
                    key=(subject,source,item.key)
                    if key not in self.entries:
                        fresh_keys.add(item.key)
                    self.entries.setdefault(key,deepcopy(item))
            if fresh_keys:
                yield from emit(sources,max_rounds=1,fresh_keys=fresh_keys)

        yield from emit(sources)
