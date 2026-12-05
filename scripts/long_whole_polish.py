"""Resume the exact three complete narratives and repair real editorial weaknesses.

Only long-form code. The saved blind ranking and negative GPT-OSS verdicts
are revalidated, not regenerated or reinterpreted as approval. A bounded,
source-aware author polish is evaluated by the same independent editor.
"""
import itertools
from pathlib import Path
from production_checkpoint import read,write,signature

def restore_editor_checkpoint(whole,data,directory,prior_scope):
    from local_llm import MODELS,WRITER_TEAM,local_model_id
    folder=Path(directory)
    team=whole.team
    items={}
    styles={}
    reports=read(folder/"restored-writers.json")
    report=read(folder/"editorial-report.json")
    details=read(folder/"whole-blind-ranking.json")
    if not isinstance(reports,list) or len(reports)!=len(WRITER_TEAM) or not isinstance(report,dict):
        raise ValueError("missing prior whole editor checkpoint")
    by_tier={r["tier"]:r for r in reports}
    if set(by_tier)!=set(WRITER_TEAM):
        raise ValueError("prior writer coverage incomplete")
    for tier in WRITER_TEAM:
        root=folder/"restored"/tier
        candidate=team.load_bundle(root/"candidate.json",data["scope"])
        raw=team.load_bundle(root/"original-whole-draft.json",data["scope"])
        story=whole.validate_story(candidate["story"],data["scope"])
        proof=candidate["timing_proof"]
        entry=by_tier[tier]
        if (candidate.get("tier")!=tier or candidate.get("model")!=local_model_id(tier)
            or candidate.get("model_sha256")!=MODELS[tier][2]
            or candidate.get("writing_policy")!=whole.POLICY
            or candidate.get("research_sha256")!=signature(data)
            or candidate.get("writer_recovery_scope")!=prior_scope
            or candidate.get("story_sha256")!=signature(story)
            or candidate.get("original_draft_sha256")!=signature(raw)
            or raw.get("tier")!=tier or set(raw["raw"])!={"story"}
            or whole.canonical(raw["raw"]["story"])!=story
            or entry.get("state")!="restored" or entry.get("story_sha256")!=signature(story)
            or entry.get("timing_proof")!=proof or read(root/"measured-duration.json")!=proof):
            raise ValueError("prior whole draft identity mismatch")
        whole.validate_duration_proof(story,data["scope"],proof,require_duration=False)
        items[tier]=candidate
    ranking=report["ranking"]
    if ranking.get("method")!="complete_story_pairwise" or ranking.get("comparisons")!=details:
        raise ValueError("prior blind comparisons differ from report")
    if not isinstance(details,list) or len(details)!=3:
        raise ValueError("prior blind comparison coverage missing")
    ids={"1","2","3"}
    comparisons=set()
    score_lists={key:[] for key in ids}
    selectors=set()
    forbidden={local_model_id(t) for t in WRITER_TEAM}|{"local:gptoss20b"}
    for detail in details:
        pair=detail["anonymous_pair"]
        key=frozenset(pair)
        rows=detail["ranking"]
        models=set(detail["models"])
        if (len(pair)!=2 or not key<=ids or len(key)!=2 or key in comparisons
            or not models or models&forbidden or len(rows)!=2
            or {r["id"] for r in rows}!=key):
            raise ValueError("invalid prior anonymous comparison")
        comparisons.add(key)
        selectors.update(models)
        for row in rows:
            if not isinstance(row.get("reason"),str) or not row["reason"].strip():
                raise ValueError("missing prior comparison reason")
            score_lists[row["id"]].append(team.weighted_score(row["scores"]))
    if selectors!=set(ranking["selector_models"]) or comparisons!={frozenset(x) for x in itertools.combinations(ids,2)}:
        raise ValueError("prior selector coverage or identity invalid")
    entries=ranking["ranked"]
    model_tiers={v["model"]:k for k,v in items.items()}
    if len(entries)!=3 or {e["model"] for e in entries}!=set(model_tiers):
        raise ValueError("prior ranking writer coverage invalid")
    # The historical artifact did not separately persist the anonymous
    # ID mapping. The real ordered pair-score arrays uniquely identify it
    # in this run. Reject ambiguity rather than invent a correspondence.
    matches=[]
    for perm in itertools.permutations(sorted(ids)):
        if all(e["whole_comparison_scores"]==score_lists[k] for e,k in zip(entries,perm)):
            matches.append(perm)
    if len(matches)!=1:
        raise ValueError("prior anonymous score mapping is not unique")
    for e in entries:
        scores=e["whole_comparison_scores"]
        if e["mean_score"]!=round(sum(scores)/len(scores),2):
            raise ValueError("prior score arithmetic invalid")
    ranked=[model_tiers[e["model"]] for e in entries]
    if entries!=sorted(entries,key=lambda e:(e["mean_score"],min(e["whole_comparison_scores"])),reverse=True):
        raise ValueError("prior ranked order invalid")
    for attempt in report["attempts"]:
        tier=attempt["tier"]
        if tier not in items or tier in styles:
            raise ValueError("prior style coverage invalid")
        story=items[tier]["story"]
        style=attempt["style"]
        score=team.weighted_score(style["scores"])
        if (attempt.get("story")!=story or attempt.get("original_story_sha256")!=signature(story)
            or style.get("story_sha256")!=signature(story)
            or attempt.get("timing_proof")!=items[tier]["timing_proof"]
            or style.get("models")!=["local:gptoss20b"] or style.get("weighted_score")!=score
            or style.get("state")!="rejected"
            or (score>=85 and min(style["scores"].values())>=8 and style["has_concrete_surprise"])):
            raise ValueError("prior independent style verdict differs from exact draft")
        styles[tier]=style
    if set(styles)!=set(items):
        raise ValueError("missing prior negative style verdict")
    write(whole.OUT/"reused-editor-checkpoint.json",{"state":"validated_original_drafts_and_negative_reviews",
          "origin":prior_scope,"research_sha256":signature(data),"ranking":ranking,"styles":styles,
          "candidate_sha256":{k:signature(v) for k,v in items.items()}})
    return items,ranked,ranking,styles

def apply_revisions(whole,story,identity,raw):
    """Replace only declared, disjoint sentence ranges; no hidden rewrite."""
    units=whole.sentences(story)
    rows=raw["revisions"]
    if set(raw)!={"revisions","editorial_summary"} or not isinstance(rows,list) or not 2<=len(rows)<=8 or not raw["editorial_summary"].strip():
        raise ValueError("need two to eight explicit editorial ranges")
    changes=[]
    for row in rows:
        if set(row)!={"first_sentence","last_sentence","replacement","reason"}:
            raise ValueError("invalid editorial range fields")
        first,last=row["first_sentence"],row["last_sentence"]
        if not isinstance(first,str) or not isinstance(last,str) or not first.isdigit() or not last.isdigit():
            raise ValueError("invalid editorial range identity")
        a,b=int(first)-1,int(last)
        if not 0<=a<b<=len(units) or b-a>18:
            raise ValueError("editorial range exceeds bounded scope")
        replacement=whole.canonical(row["replacement"])
        if not row["reason"].strip() or (replacement and replacement[-1] not in '.!?\"”’'):
            raise ValueError("editorial replacement must end naturally")
        old=" ".join(units[a:b])
        if replacement==old:
            raise ValueError("editorial range unchanged")
        changes.append((a,b,replacement))
    changes.sort()
    if any(b>c for (a,b,_),(c,d,_) in zip(changes,changes[1:])):
        raise ValueError("editorial ranges overlap")
    covered=sum(whole.count_words(" ".join(units[a:b])) for a,b,_ in changes)
    if covered>whole.count_words(story)*.45:
        raise ValueError("editorial ranges cover more than 45 percent of original")
    # A rejected opening and repetitive conclusion need concrete fixes,
    # not a score-only retry of unchanged prose.
    if changes[0][0]>2 or changes[-1][1]<len(units)-2:
        raise ValueError("polish must address opening and final payoff")
    out=[]
    cursor=0
    for a,b,replacement in changes:
        out.extend(units[cursor:a])
        if replacement:
            out.append(replacement)
        cursor=b
    out.extend(units[cursor:])
    revised=whole.validate_story(" ".join(out),identity)
    if revised==story:
        raise ValueError("polish did not change story")
    return revised,covered

def polish_story(whole,data,story,tier,style):
    from science_sources import relevant_extract
    units=whole.sentences(story)
    ids=[str(i+1) for i in range(len(units))]
    team=whole.team
    schema=team.obj({"editorial_summary":team.STR,"revisions":team.arr(team.obj({
        "first_sentence":team.enum(ids),"last_sentence":team.enum(ids),
        "replacement":team.STR,"reason":team.STR}))})
    refs=[]
    for i,src in enumerate(data["sources"][:7]):
        text=relevant_extract(src["excerpt"],data["scope"]["topic"],(),limit=1500 if i<2 else 600)
        if text:
            refs.append({"id":src["id"],"title":src["title"],"excerpt":text})
    payload={"topic":data["scope"]["topic"],"language":data["scope"]["language"],
             "previous_editor_feedback":style["revision"],
             "previous_editor_marked_sentences":style["weak_sentences"],
             "story_sentences":{key:unit for key,unit in zip(ids,units)},
             "references":refs}
    notes=""
    attempts=[]
    for i in range(2):
        raw=whole.exact_whole_completion(tier,
            "You wrote this complete documentary. Now perform a real editorial polish, not a new outline or a full rewrite. "
            "Return two to eight disjoint replacements of existing contiguous sentence ranges, using the exact supplied sentence numbers. Each range covers at most 18 original sentences. "
            "The total edited ranges must cover no more than 45 percent of the original words. Leave all other text untouched. "
            "Make the first seconds concrete, vivid, surprising and immediately relevant to the exact question, instead of abstract exposition or generic king-of-the-jungle language. "
            "Keep one compelling story arc. Simplify jargon into native, natural speech; remove overblown metaphors, repeated teamwork messages, and unnecessary moralizing. "
            "Replace the final repetitive summary with a short, memorable, specific payoff that answers the opening and adds meaning. "
            "Address substantive overstatements, guarantees, dubious numerical claims and exceptional observations presented as general behavior. Use only actual supplied references; qualify local studies. "
            "The previous editor's advice is advisory and may misnumber sentences or be scientifically mistaken. Do not copy its suggested facts, incorrect terminology or quotations blindly. "
            "A replacement may be empty to remove pure filler, but keep a complete substantive story. Do not artificially pad to meet ten minutes. "
            "Prioritize a captivating, precise hook, sustained discovery and payoff. Preserve good existing details. "
            "Return only the JSON editorial summary and actual replacement ranges, not commentary in the spoken text. "
            +("Correct the previous invalid edit: "+notes if notes else ""),
            payload,schema,max_tokens=2500,temperature=.3)
        attempts.append({"attempt":i+1,"original_story_sha256":signature(story),"raw":raw})
        try:
            revised,covered=apply_revisions(whole,story,data["scope"],raw)
        except (ValueError,TypeError,KeyError,AttributeError) as exc:
            notes=str(exc)[:180]
            attempts[-1].update(state="rejected",reason=notes)
            write(whole.OUT/f"whole-polish-{tier}.json",attempts)
            if i:
                raise
            continue
        attempts[-1].update(state="accepted_for_independent_review",covered_original_words=covered,
                            revised_story_sha256=signature(revised),revised_story=revised)
        write(whole.OUT/f"whole-polish-{tier}.json",attempts)
        return revised
    raise RuntimeError("whole polish exhausted")
