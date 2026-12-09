from autonomous_editorial import writer_brief,needs_polish,prefer_revision
from editorial_quality import WEIGHTS

def style(score,**kw):
    return {"state":"reviewed","scores":dict.fromkeys(WEIGHTS,score),
            "weighted_score":score*10,"structure_advisories":{},**kw}

def test_writer_brief_keeps_facts_and_hook():
    s=writer_brief()
    assert "three DIFFERENT truthful openings" in s
    assert "retrieved passage IDs" in s
    assert "Paraphrase independently" in s

def test_advisory_missing_never_blocks_or_requests_polish():
    assert not needs_polish({"state":"unavailable"})
    assert not prefer_revision(style(7),{"state":"unavailable"})

def test_polish_only_when_useful():
    assert needs_polish(style(7))
    assert not needs_polish(style(8))
    assert prefer_revision(style(7),style(8))
    assert not prefer_revision(style(8),style(7))
    revised=style(9)
    revised["scores"]["complete_exact_answer"]=5
    assert not prefer_revision(style(8),revised)

def test_advisory_generic_hook():
    s=style(9)
    s["structure_advisories"]={"hook":"generic"}
    assert needs_polish(s)
    assert not prefer_revision(style(8),s)

def test_real_review_schema_and_scores(monkeypatch):
    from autonomous_editorial import review
    class Fake:
        def complete_json(self,system,user,schema):
            return {"scores":dict.fromkeys(WEIGHTS,8),"feedback":"More concrete ending"}
    result=review(Fake(),"Why?","en",["A specific opening.","A specific ending."])
    assert result["weighted_score"]==80
    assert result["state"]=="reviewed"
    class Broken:
        def complete_json(self,*args): raise RuntimeError("offline")
    assert review(Broken(),"Why?","en",["A sentence."])["state"]=="unavailable"


def test_plain_language_editor_preserves_claims_and_citations():
    from autonomous_editorial import plain_language_brief
    prompt=plain_language_brief()
    assert "do not add new facts" in prompt
    assert "existing passage IDs" in prompt
    assert "short everyday words" in prompt

def test_academic_jargon_is_advisory_even_without_score():
    from autonomous_editorial import readability_advisories
    issues=readability_advisories(["Elongated filaments act as a dry lubricant to reduce aerodynamic noise."])
    assert "natural_spoken_language" in issues
    assert readability_advisories(["Soft feathers help wings move more quietly."])=={}
    previous={"state":"unavailable","structure_advisories":issues}
    revised={"state":"unavailable","structure_advisories":{}}
    assert needs_polish(previous)
    assert prefer_revision(previous,revised)
    assert not prefer_revision(revised,previous)

def test_same_score_prefers_fewer_style_issues():
    old=style(8)
    old["structure_advisories"]={"natural_spoken_language":"jargon"}
    assert prefer_revision(old,style(8))


def test_quality_target_requires_all_dimensions_and_no_advisories():
    from autonomous_editorial import quality_target_met
    assert quality_target_met(style(8))
    assert not quality_target_met(style(7))
    weak=style(9)
    weak["scores"]["hook"]=7
    assert not quality_target_met(weak)
    assert needs_polish(weak)
    assert not quality_target_met({"state":"unavailable"})
    assert not needs_polish({"state":"unavailable"})
    high=style(9)
    high["structure_advisories"]={"hook":"generic"}
    assert not quality_target_met(high)

def test_quality_lock_rejects_regression_even_with_higher_total():
    baseline=style(8)
    baseline["scores"]["hook"]=9
    baseline["weighted_score"]=82
    candidate=style(9)
    candidate["scores"]["hook"]=8
    assert not prefer_revision(baseline,candidate)
    assert prefer_revision(baseline,style(9))
    weak=style(7)
    weak["scores"]["natural_spoken_language"]=8
    candidate=style(8)
    candidate["scores"]["natural_spoken_language"]=7
    assert not prefer_revision(weak,candidate)


def test_candidate_budget_is_bounded_and_opt_in(monkeypatch):
    from autonomous_editorial import candidate_budget
    monkeypatch.delenv("PURFFLE_AUDIENCE_CANDIDATES",raising=False)
    assert candidate_budget(44)==1
    assert candidate_budget(20)==0
    monkeypatch.setenv("PURFFLE_AUDIENCE_CANDIDATES","1")
    assert candidate_budget(44)==3
    assert candidate_budget(20)==0

def test_distinct_candidate_angles_keep_source_constraints():
    from autonomous_editorial import candidate_brief
    briefs=[candidate_brief(i) for i in range(3)]
    assert len(set(briefs))==3
    assert "everyday observation" in briefs[1]
    assert "concrete contrast" in briefs[2]
    assert all("passage IDs" in b for b in briefs)
    assert all("No invented" in b for b in briefs[1:])


def test_substantial_gain_before_target_not_blocked_by_weak_hook():
    old=style(4)
    old["scores"]["hook"]=6
    new=style(6)
    new["scores"]["hook"]=4
    assert prefer_revision(old,new)

def test_casual_brief_uses_plain_language_and_real_evidence():
    from autonomous_editorial import casual_facts_brief
    prompt=casual_facts_brief()
    assert "25-45 everyday words" in prompt
    assert "No made-up claims" in prompt
    assert "real retrieved passage IDs" in prompt


def test_repeated_information_is_detected():
    from autonomous_editorial import readability_advisories
    assert "repeated_information" in readability_advisories([
        "The shell bursts when pressure builds inside.",
        "The shell bursts when pressure builds inside."
    ])
    assert "repeated_information" not in readability_advisories([
        "Water turns into steam when heated.",
        "The pressure eventually breaks the shell."
    ])
