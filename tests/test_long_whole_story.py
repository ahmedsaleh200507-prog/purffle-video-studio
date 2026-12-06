import pytest
import long_whole_story as whole

def sample_story():
    # 14 groups * 5 sentences * 23 words: 1610 actual words.
    return " ".join(
        " ".join([f"Observation{i}"]+["spoken"]*21+["detail."])
        for i in range(70))

def test_partition_preserves_every_spoken_word():
    story=sample_story()
    blocks=whole.partition_story(story,"en")
    assert len(blocks)==14
    assert " ".join(blocks)==story
    assert all(80<=whole.count_words(b)<=155 for b in blocks)

def test_partition_cannot_change_narration():
    story=sample_story()
    blocks=whole.partition_story(story,"en")
    blocks[0]=blocks[0].replace("Observation0","Invented")
    with pytest.raises(ValueError,match="changed spoken text"):
        whole.check_partition(story,blocks,"en")

def test_whole_writer_has_no_chapter_outline():
    data={"scope":{"topic":"How do lions hunt?","language":"en"},
          "sources":[{"id":"r1","title":"Lion","excerpt":"Lions live in groups. Lions hunt prey."}]}
    payload=whole.writer_reference_payload(data)
    assert set(payload)=={"topic","language","references"}
    assert "outline" not in payload and "chapters" not in payload

def test_full_story_length_gate_and_duplicate_rejection():
    identity={"topic":"How do lions hunt?","language":"en"}
    with pytest.raises(ValueError):
        whole.validate_story("Too short.",identity)
    repeated=" ".join(["Lions hunt in groups and find food together."]*180)
    with pytest.raises(ValueError):
        whole.validate_story(repeated,identity)

def test_partition_keeps_closing_quotes():
    assert whole.sentences('A lion roars. "Watch closely!" It moves.')==[
        "A lion roars.",'"Watch closely!"',"It moves."]

def test_whole_candidate_requires_exact_provenance(tmp_path):
    from local_llm import WRITER_TEAM
    data={"scope":{"topic":"How do lions hunt?","language":"en"}}
    with pytest.raises(RuntimeError,match="two complete independent"):
        whole.candidates(data,tmp_path)


def test_language_specific_word_targets_are_advisory():
    assert whole.narration_target("en")["target_words"]==1770
    assert whole.narration_target("de")["target_words"]==1600
    assert whole.narration_target("en")["word_range_is_advisory"]
    assert whole.narration_target("en")["duration_is_advisory"]
    assert whole.narration_target("de")["duration_bounds_seconds"]==[540,660]

def test_old_1750_cap_does_not_reject_complete_1805_word_story(monkeypatch):
    units=[" ".join([f"Observation{i}"]+["spoken"]*17+["detail."]) for i in range(95)]
    story=" ".join(units)
    assert whole.count_words(story)==1805
    monkeypatch.setattr(whole,"preflight_issues",lambda *a:[])
    identity={"topic":"How do lions hunt?","language":"en"}
    assert whole.validate_story(story,identity)==story

def test_voice_duration_proof_must_match_exact_story_and_duration(monkeypatch):
    from production_checkpoint import signature
    import local_voice
    story=sample_story()
    identity={"topic":"How do lions hunt?","language":"en"}
    blocks=whole.partition_story(story,"en")
    monkeypatch.setattr(local_voice,"provenance",lambda language:{"model":"test-voice","model_sha256":"a"*64})
    proof={"state":"actual_piper_duration_passed","story_sha256":signature(story),
           "words":whole.count_words(story),"seconds":602,
           "voice_model":"test-voice","voice_model_sha256":"a"*64,
           "segments":[{"text_sha256":signature(b),"seconds":602/len(blocks),"wav_sha256":"b"*64} for b in blocks]}
    assert whole.validate_duration_proof(story,identity,proof)==proof
    for bad in ({**proof,"seconds":661},{**proof,"story_sha256":"wrong"},{**proof,"voice_model":"wrong"}):
        with pytest.raises(ValueError):
            whole.validate_duration_proof(story,identity,bad)


def _event(content="",thought="",finish=None):
    import json
    return "data: "+json.dumps({"choices":[{"index":0,
        "delta":{"content":content,"reasoning_content":thought},
        "finish_reason":finish}]})

def test_whole_stream_assembles_only_complete_narration():
    events=[_event(thought="internal"),_event('{"story":'),
            _event('"A lion hunts."}'),_event(finish="stop"),"data: [DONE]"]
    seen=[]
    result=whole.collect_whole_stream(events,1000,clock=lambda:0,
                                      progress=lambda record,partial:seen.append(record))
    assert result["message"]["content"]=='{"story":"A lion hunts."}'
    assert result["finish_reason"]=="stop"
    assert seen[-1]["state"]=="complete_stream"
    assert seen[-1]["reasoning_chars"]==8

@pytest.mark.parametrize("events",[
    [_event('{"story":"unfinished'),"data: [DONE]"],
    [_event('{"story":"A lion hunts."}'),_event(finish="length"),"data: [DONE]"],
    [_event('{"story":"A lion hunts."}'),_event(finish="stop")],
    [_event(finish="stop"),"data: [DONE]"],
])
def test_whole_stream_rejects_partial_or_abnormal_stop(events):
    with pytest.raises(ValueError):
        whole.collect_whole_stream(events,1000,clock=lambda:0)

def test_whole_stream_idle_and_total_deadlines_are_bounded():
    for deadline,ticks in [(1000,[0,301,301]),(100,[0,101,101])]:
        clock=iter(ticks)
        with pytest.raises(TimeoutError):
            whole.collect_whole_stream([_event("late")],deadline,
                clock=lambda:next(clock))


def test_natural_partition_not_fixed_fourteen():
    story=" ".join(" ".join([f"Observation{i}"]+["spoken"]*17+["detail."]) for i in range(71))
    assert whole.count_words(story)==1349
    blocks=whole.partition_story(story,"en")
    assert len(blocks)!=14
    assert " ".join(blocks)==story
    assert all(80<=whole.count_words(b)<=155 for b in blocks)

def test_variable_outline_keeps_old_strict_default():
    from long_generic import validate_outline
    raw={"sections":[{"title":f"Distinct title {i}","visual_subject":"lion","visual_search_query":"lion close up"} for i in range(12)]}
    with pytest.raises(ValueError):
        validate_outline(raw)
    assert len(validate_outline(raw,variable=True))==12

def test_variable_fact_coverage_includes_odd_last_segment(monkeypatch):
    story=" ".join(" ".join([f"Observation{i}"]+["spoken"]*17+["detail."]) for i in range(66))
    data={"scope":{"language":"en"},"sources":[]}
    seen=[]
    monkeypatch.setattr(whole,"audit_groups",lambda d,b:[[] for i in range(0,len(b),2)])
    monkeypatch.setattr(whole.team,"fact_pair",lambda llm,identity,chapters,references,offset,excluded:seen.append((offset,len(chapters))) or {"state":"passed"})
    monkeypatch.setattr(whole,"write",lambda *a:None)
    blocks,groups,facts=whole.fact_review(None,data,story,set())
    assert sum(n for _,n in seen)==len(blocks)
    assert len(facts)==(len(blocks)+1)//2


@pytest.mark.parametrize("seconds",[469.31,523.087,621.61,672.0])
def test_actual_voice_duration_is_advisory_but_proof_remains_mandatory(monkeypatch,seconds):
    from production_checkpoint import signature
    import local_voice
    story=sample_story()
    identity={"topic":"How do lions hunt?","language":"en"}
    blocks=whole.partition_story(story,"en")
    monkeypatch.setattr(local_voice,"provenance",lambda language:{"model":"test-voice","model_sha256":"a"*64})
    state="actual_piper_duration_passed" if 540<=seconds<=660 else "actual_piper_duration_outside_target"
    proof={"state":state,"story_sha256":signature(story),
           "words":whole.count_words(story),"seconds":seconds,
           "voice_model":"test-voice","voice_model_sha256":"a"*64,
           "segments":[{"text_sha256":signature(b),"seconds":seconds/len(blocks),"wav_sha256":"b"*64} for b in blocks]}
    assert whole.validate_duration_proof(story,identity,proof)==proof
    if not 540<=seconds<=660:
        with pytest.raises(ValueError):
            whole.validate_duration_proof(story,identity,proof,require_duration=True)
    with pytest.raises(ValueError):
        whole.validate_duration_proof(story,identity,{**proof,"seconds":seconds+5})

def test_recovery_does_not_need_two_stories_inside_duration_target(tmp_path,monkeypatch):
    from local_llm import WRITER_TEAM
    from production_checkpoint import signature
    story=sample_story()
    durations=dict(zip(WRITER_TEAM,[523.0,622.0,469.0]))
    def recover(data,directory,tier,scope):
        seconds=durations[tier]
        return {"story":story,"story_sha256":signature(story),
                "timing_proof":{"state":"actual_piper_duration_passed" if 540<=seconds<=660 else "actual_piper_duration_outside_target",
                                "seconds":seconds}}
    monkeypatch.setattr(whole,"OUT",tmp_path/"out")
    monkeypatch.setattr(whole,"recover_writer",recover)
    items=whole.resume_all_writers({},tmp_path/"input",{})
    assert set(items)==set(WRITER_TEAM)

def test_editor_considers_short_story_and_keeps_style_gate(tmp_path,monkeypatch):
    from local_llm import WRITER_TEAM,local_model_id
    story=sample_story()
    tier=WRITER_TEAM[0]
    items={tier:{"story":story,"model":local_model_id(tier),
                 "timing_proof":{"state":"actual_piper_duration_outside_target","seconds":469.0}}}
    data={"scope":{"topic":"How do lions hunt?","language":"en"}}
    monkeypatch.setattr(whole,"OUT",tmp_path)
    monkeypatch.setattr(whole,"blind_rank",lambda *a:([tier],{"selector_models":["local:independent"]}))
    monkeypatch.setattr(whole,"validate_duration_proof",lambda *a,**k:None)
    seen=[]
    def style(llm,identity,spoken,excluded,references=None):
        seen.append(spoken)
        return {"state":"rejected","weighted_score":81,"weak_sentences":[]}
    monkeypatch.setattr(whole,"style_review",style)
    import long_whole_polish
    monkeypatch.setattr(long_whole_polish,"polish_story",lambda *a: (_ for _ in ()).throw(ValueError("mock rejected repair")))
    monkeypatch.setattr(whole,"fact_review",lambda *a:pytest.fail("rejected style must not reach fact approval"))
    with pytest.raises(RuntimeError,match="independent style and factual gates"):
        whole.edit(None,data,items)
    assert seen==[story]


def test_polish_changes_only_declared_ranges_and_preserves_every_other_sentence(monkeypatch):
    from long_whole_polish import apply_revisions
    story=sample_story()
    identity={"topic":"How do lions hunt?","language":"en"}
    monkeypatch.setattr(whole,"validate_story",lambda story,identity:story)
    original=whole.sentences(story)
    raw={"editorial_summary":"Improve hook and payoff","revisions":[
        {"first_sentence":"1","last_sentence":"2","replacement":"A better opening.","reason":"Clear hook"},
        {"first_sentence":"69","last_sentence":"70","replacement":"A better ending.","reason":"Specific payoff"}]}
    revised,covered=apply_revisions(whole,story,identity,raw)
    assert revised==" ".join(["A better opening."]+original[2:68]+["A better ending."])
    assert covered==92

def test_historical_polish_rejects_overlap_but_has_no_edit_budget(monkeypatch):
    from long_whole_polish import apply_revisions
    monkeypatch.setattr(whole,"validate_story",lambda story,identity:story)
    story=sample_story()
    identity={"topic":"How do lions hunt?","language":"en"}
    def row(a,b):
        return {"first_sentence":str(a),"last_sentence":str(b),"replacement":"New sentence.","reason":"Edit"}
    with pytest.raises(ValueError,match="overlap"):
        apply_revisions(whole,story,identity,{"revisions":[row(1,8),row(7,12)]})
    rows=[row(i,i) for i in range(1,11)]+[row(11,60)]
    revised,covered=apply_revisions(whole,story,identity,{"revisions":rows})
    assert covered>whole.count_words(story)*.45
    assert revised!=story
    original=whole.sentences(story)
    same={"first_sentence":"1","last_sentence":"1","replacement":original[0],"reason":"unchanged"}
    revised,covered=apply_revisions(whole,story,identity,{"revisions":[same,row(2,2)]})
    assert revised.startswith(original[0]+" New sentence.")
    assert covered==23

def test_recovered_negative_editor_review_is_not_replayed_as_approval(tmp_path,monkeypatch):
    from local_llm import WRITER_TEAM,local_model_id
    story=sample_story()
    tier=WRITER_TEAM[0]
    items={tier:{"story":story,"model":local_model_id(tier),
                 "timing_proof":{"state":"actual_piper_duration_outside_target","seconds":469.0}}}
    identity={"topic":"How do lions hunt?","language":"en"}
    saved={"state":"rejected","weighted_score":80,"weak_sentences":[],"revision":"Tighten hook."}
    monkeypatch.setattr(whole,"OUT",tmp_path)
    monkeypatch.setattr(whole,"validate_duration_proof",lambda *a,**k:None)
    monkeypatch.setattr(whole,"blind_rank",lambda *a:pytest.fail("saved blind comparison must not rerun"))
    monkeypatch.setattr(whole,"style_review",lambda *a:pytest.fail("unchanged negative draft must not be rescored"))
    monkeypatch.setattr(whole,"fact_review",lambda *a:pytest.fail("unapproved story must not reach factual approval"))
    import long_whole_polish
    seen=[]
    def reject_polish(*args):
        seen.append(args[-1])
        raise ValueError("invalid polish")
    monkeypatch.setattr(long_whole_polish,"polish_story",reject_polish)
    with pytest.raises(RuntimeError,match="independent style and factual gates"):
        whole.edit(None,{"scope":identity},items,recovered=([tier],{"selector_models":["local:independent"]},{tier:saved}))
    assert seen==[saved]

def test_full_author_revision_has_no_sentence_scope_or_edit_budget(monkeypatch,tmp_path):
    import long_whole_polish as polish
    story=sample_story()
    revised=story.replace("spoken","clear")
    data={"scope":{"topic":"How do lions hunt?","language":"en"},"sources":[]}
    monkeypatch.setattr(whole,"OUT",tmp_path)
    monkeypatch.delenv("PURFFLE_WHOLE_POLISH_RECOVERY",raising=False)
    monkeypatch.setattr(whole,"validate_story",lambda text,identity:text)
    def complete(tier,system,payload,schema,**kwargs):
        assert payload["original_story"]==story
        assert payload["editor_feedback"]=="Improve flow."
        assert schema==whole.SCHEMA
        assert "story_sentences" not in payload and "editable_sentences" not in payload
        return {"story":revised}
    monkeypatch.setattr(whole,"exact_whole_completion",complete)
    assert polish.polish_story(whole,data,story,"gemma412b",{"revision":"Improve flow."})==revised

def test_full_polish_cannot_rescore_same_words(monkeypatch):
    from long_whole_polish import validate_revised_story
    story=sample_story()
    monkeypatch.setattr(whole,"validate_story",lambda text,identity:text)
    for unchanged in (story,story.upper(),story.replace(".","!")):
        with pytest.raises(ValueError,match="did not change"):
            validate_revised_story(whole,story,{},{"story":unchanged})

def test_long_stream_separate_first_token_and_progress_budgets():
    events=[_event('{"story":"A lion hunts."}'),_event(finish="stop"),"data: [DONE]"]
    ticks=iter([0,420,421,422,423])
    result=whole.collect_whole_stream(events,1000,clock=lambda:next(ticks),first_token_seconds=720)
    assert result["finish_reason"]=="stop"
    ticks=iter([0,420,721,722])
    with pytest.raises(TimeoutError):
        whole.collect_whole_stream(events,1000,clock=lambda:next(ticks),first_token_seconds=720)


def test_style_anchors_resolve_real_sentences_and_sources():
    units={"1":"A lion stalks its prey.","2":"A pride can split into smaller groups."}
    refs=[{"id":"ref-1","title":"Research","excerpt":"Lion prides fragment into small hunting groups."}]
    raw={"dimension_reasons":{k:"Concrete reason" for k in whole.team.WEIGHTS},
         "dimension_sentence_ids":{k:"1" for k in whole.team.WEIGHTS},
         "has_concrete_surprise":True,"surprise_example":"Small groups",
         "surprise_sentence_id":"2","surprise_source_id":"ref-1"}
    result=whole.validate_style_evidence(raw,units,refs)
    assert result["dimension_evidence"]["hook"]==units["1"]
    assert result["surprise_evidence"]==units["2"]
    assert result["surprise_reference"]==refs[0]
    raw["dimension_sentence_ids"]["hook"]="999"
    with pytest.raises(ValueError,match="dimension evidence"):
        whole.validate_style_evidence(raw,units,refs)


def test_latest_revision_recovery_verifies_exact_negative_checkpoint(tmp_path,monkeypatch):
    from production_checkpoint import signature,write
    from long_whole_polish import recover_latest_revision
    original=sample_story()
    revised=original.replace("spoken","clear")
    tier="gemma412b"
    original_style={"state":"rejected"}
    scores={k:6 for k in whole.team.WEIGHTS}
    style={"state":"rejected","story_sha256":signature(revised),"models":["local:gptoss20b"],
           "scores":scores,"weighted_score":whole.team.weighted_score(scores)}
    checkpoint={"ranking":{"ranked":[]},"research_sha256":"test"}
    directory=tmp_path/"prior"
    out=tmp_path/"out"
    monkeypatch.setattr(whole,"OUT",out)
    monkeypatch.setattr(whole,"validate_story",lambda text,identity:text)
    monkeypatch.setenv("PURFFLE_WHOLE_LATEST_RECOVERY",str(directory))
    write(out/"reused-editor-checkpoint.json",checkpoint)
    write(directory/"reused-editor-checkpoint.json",checkpoint)
    entry={"tier":tier,"original_story_sha256":signature(original),"story":revised,
           "repair_story":revised,"style":style,"repair_review":style,"original_style":original_style}
    write(directory/"editorial-report.json",{"ranking":checkpoint["ranking"],"attempts":[entry]})
    row={"state":"accepted_for_independent_review","original_story_sha256":signature(original),
         "raw":{"story":revised},"revised_story":revised,"revised_story_sha256":signature(revised)}
    write(directory/f"whole-polish-{tier}.json",[row])
    assert recover_latest_revision(whole,{"scope":{}},original,tier,original_style)[:2]==(revised,style)
    monkeypatch.setenv("PURFFLE_WHOLE_REVISION_BASE_SHA",signature(revised))
    assert recover_latest_revision(whole,{"scope":{}},original,tier,original_style)[:2]==(revised,style)
    monkeypatch.setenv("PURFFLE_WHOLE_REVISION_BASE_SHA","wrong")
    with pytest.raises(ValueError,match="pinned revision base hash mismatch"):
        recover_latest_revision(whole,{"scope":{}},original,tier,original_style)
    monkeypatch.setenv("PURFFLE_WHOLE_REVISION_BASE_SHA",signature(revised))
    row["revised_story_sha256"]="wrong"
    write(directory/f"whole-polish-{tier}.json",[row])
    with pytest.raises(ValueError,match="identity mismatch"):
        recover_latest_revision(whole,{"scope":{}},original,tier,original_style)

def test_focused_editor_preserves_historical_ranking_and_selects_only_target():
    ranked=["gemma412b","qwen35_35b","qwen38_27b"]
    saved={t:{} for t in ranked}
    assert whole.editorial_attempt_order(ranked,saved,target="qwen38_27b")==["qwen38_27b"]
    assert ranked==["gemma412b","qwen35_35b","qwen38_27b"]
    assert whole.editorial_attempt_order(ranked,saved)==ranked
    with pytest.raises(ValueError,match="restored ranked candidate"):
        whole.editorial_attempt_order(ranked,{},target="qwen38_27b")


def test_pinned_revision_rejects_missing_recovery(monkeypatch):
    from long_whole_polish import recover_latest_revision
    monkeypatch.delenv("PURFFLE_WHOLE_LATEST_RECOVERY",raising=False)
    monkeypatch.setenv("PURFFLE_WHOLE_REVISION_BASE_SHA","a"*64)
    with pytest.raises(ValueError,match="requires recovery artifact"):
        recover_latest_revision(whole,{},sample_story(),"qwen38_27b",{})


def test_long_extended_writer_budget_removes_short_silence_veto(monkeypatch):
    monkeypatch.setenv("PURFFLE_WHOLE_WRITER_BUDGET_SECONDS","19800")
    limits=whole.whole_writer_time_limits("qwen38_27b")
    assert limits=={"total":19800,"first_token":19800,"progress_idle":19800,"socket_read":19800}
    events=[_event('{"story":"A lion hunts."}'),_event(finish="stop"),"data: [DONE]"]
    ticks=iter([0,1800,2700,2701,2702])
    result=whole.collect_whole_stream(events,19800,clock=lambda:next(ticks),
        first_token_seconds=limits["first_token"],idle_seconds=limits["progress_idle"])
    assert result["finish_reason"]=="stop"
    ticks=iter([0,19801,19802])
    with pytest.raises(TimeoutError):
        whole.collect_whole_stream(events,19800,clock=lambda:next(ticks),
            first_token_seconds=limits["first_token"],idle_seconds=limits["progress_idle"])


def test_default_long_writer_budget_remains_compatible(monkeypatch):
    monkeypatch.delenv("PURFFLE_WHOLE_WRITER_BUDGET_SECONDS",raising=False)
    assert whole.whole_writer_time_limits("qwen38_27b")=={
        "total":4500,"first_token":720,"progress_idle":300,"socket_read":720}
    assert whole.whole_writer_time_limits("gemma412b")["total"]==2100
    monkeypatch.setenv("PURFFLE_WHOLE_WRITER_BUDGET_SECONDS","21600")
    with pytest.raises(ValueError,match="hosted job allowance"):
        whole.whole_writer_time_limits("qwen38_27b")

def test_focused_passage_author_returns_only_replacements_and_assembler_keeps_other_words(monkeypatch,tmp_path):
    import json
    import long_whole_polish as polish
    from production_checkpoint import signature
    story=sample_story()
    original=story.replace("spoken","original")
    units=whole.sentences(story)
    plan=[{"id":"transition","first":3,"last":5,"goal":"Replace filler."},
          {"id":"ending","first":69,"last":70,"goal":"Earn the payoff."}]
    monkeypatch.setattr(whole,"OUT",tmp_path)
    monkeypatch.setattr(whole,"validate_story",lambda text,identity:text)
    monkeypatch.setattr(polish,"recover_latest_revision",lambda *a:(story,{"revision":"Improve flow."},"raw-hash"))
    monkeypatch.setenv("PURFFLE_WHOLE_REVISION_BASE_SHA",signature(story))
    monkeypatch.setenv("PURFFLE_WHOLE_PASSAGE_PLAN",json.dumps(plan))
    def complete(tier,system,payload,schema,**kwargs):
        assert "original_story" not in payload
        assert payload["story_sentences"]["1"]==units[0]
        assert set(schema["required"])=={"transition","ending"}
        assert "not text to copy" in system
        return {"transition":"A vivid new transition.","ending":"A memorable new ending."}
    monkeypatch.setattr(whole,"exact_whole_completion",complete)
    result=polish.polish_story(whole,{"scope":{"topic":"How do lions hunt?","language":"en"}},
                              original,"qwen38_27b",{})
    assert result==" ".join(units[:2]+["A vivid new transition."]+units[5:68]+["A memorable new ending."])
    row=polish.read(tmp_path/"whole-polish-qwen38_27b.json")[0]
    assert row["raw"]["story"]==result
    assert row["raw_passage_replacements"]["ending"]=="A memorable new ending."


def test_focused_passage_plan_rejects_overlap_and_unchanged_output(monkeypatch):
    from long_whole_polish import focused_passage_payload,focused_passage_result
    story=sample_story()
    monkeypatch.setattr(whole,"validate_story",lambda text,identity:text)
    plan=[{"id":"a","first":1,"last":2,"goal":"Improve."},
          {"id":"b","first":2,"last":3,"goal":"Improve."}]
    with pytest.raises(ValueError,match="overlaps"):
        focused_passage_payload(whole,story,{},plan)
    plan=plan[:1]
    with pytest.raises(ValueError,match="did not change"):
        focused_passage_result(whole,story,{},plan,{"a":" ".join(whole.sentences(story)[:2])})

def test_cross_author_revision_uses_pinned_gemma_and_preserves_base(monkeypatch,tmp_path):
    import json
    from local_llm import MODELS,local_model_id
    from production_checkpoint import signature
    import long_whole_polish as polish
    story=sample_story()
    original=story.replace("spoken","original")
    units=whole.sentences(story)
    plan=[{"id":"transition","first":3,"last":5,"goal":"Improve curiosity."}]
    monkeypatch.setattr(whole,"OUT",tmp_path)
    monkeypatch.setattr(whole,"validate_story",lambda text,identity:text)
    monkeypatch.setattr(polish,"recover_latest_revision",lambda *a:(story,{"revision":"Improve flow."},"raw-hash"))
    monkeypatch.setenv("PURFFLE_WHOLE_REVISION_BASE_SHA",signature(story))
    monkeypatch.setenv("PURFFLE_WHOLE_PASSAGE_PLAN",json.dumps(plan))
    monkeypatch.setenv("PURFFLE_WHOLE_CREATIVE_EDITOR_TIER","gemma412b")
    def complete(tier,system,payload,schema,**kwargs):
        assert tier=="gemma412b"
        assert set(schema["required"])=={"transition"}
        return {"transition":"A surprising and vivid new transition."}
    monkeypatch.setattr(whole,"exact_whole_completion",complete)
    result=polish.polish_story(whole,{"scope":{"topic":"How do lions hunt?","language":"en"}},
                              original,"qwen38_27b",{})
    assert result==" ".join(units[:2]+["A surprising and vivid new transition."]+units[5:])
    row=polish.read(tmp_path/"whole-polish-qwen38_27b.json")[0]
    assert row["revision_author"]=={
        "base_writer":local_model_id("qwen38_27b"),"creative_editor":local_model_id("gemma412b"),
        "creative_editor_tier":"gemma412b","creative_editor_model_sha256":MODELS["gemma412b"][2],
        "base_story_sha256":signature(story)}
    with pytest.raises(ValueError,match="verified passage continuation"):
        polish.revision_author_tier("qwen38_27b",verified_base=False,passage_plan=True)
    monkeypatch.setenv("PURFFLE_WHOLE_CREATIVE_EDITOR_TIER","gptoss20b")
    with pytest.raises(ValueError,match="pinned writer"):
        polish.revision_author_tier("qwen38_27b",verified_base=True,passage_plan=True)

def test_recovers_completed_short_generation_without_approving_it(monkeypatch,tmp_path):
    import json
    from production_checkpoint import signature,write
    import long_whole_polish as polish
    story=sample_story()
    original=story.replace("spoken","original")
    tier="qwen38_27b"
    plan=[{"id":"a","first":1,"last":50,"goal":"Replace weak passages."}]
    raw={"a":"A much shorter new passage."}
    draft=" ".join([raw["a"]]+whole.sentences(story)[50:])
    provenance={"creative_editor_tier":"gemma412b","base_story_sha256":signature(story)}
    root=tmp_path/"prior"
    out=tmp_path/"out"
    monkeypatch.setattr(whole,"OUT",out)
    monkeypatch.setenv("PURFFLE_WHOLE_SHORT_RECOVERY",str(root))
    monkeypatch.setenv("PURFFLE_WHOLE_SHORT_RAW_SHA",signature(raw))
    checkpoint={"state":"test"}
    base={"story":story,"story_sha256":signature(story)}
    for directory in (root,out):
        write(directory/"reused-editor-checkpoint.json",checkpoint)
        write(directory/f"reused-latest-{tier}.json",base)
    row={"state":"rejected","reason":f"whole story structural capacity 1250-1890 words; actual={whole.count_words(draft)}",
         "original_story_sha256":signature(original),"latest_author_raw_sha256":"latest",
         "revision_base_sha256":signature(story),"revision_author":provenance,
         "passage_plan":plan,"raw_passage_replacements":raw}
    write(root/f"whole-polish-{tier}.json",[row])
    write(root/f"whole-passage-output-{tier}.json",{
        "base_sha256":signature(story),"revision_author":provenance,"plan":plan,"raw":raw})
    (root/"model-attempts.jsonl").write_text(json.dumps({"model":"gemma412b","role":"whole_documentary_writer",
        "status":"accepted_json","category":"none","wall_seconds":10})+"\n")
    data={"scope":{"language":"en","topic":"How do lions hunt?"}}
    recovered=polish.recover_short_passage_draft(whole,data,story,tier,plan,provenance,original,"latest")
    assert recovered["state"]=="recovered_unapproved_short_draft"
    assert recovered["story"]==draft
    assert recovered["words"]<1250
    monkeypatch.setenv("PURFFLE_WHOLE_SHORT_RAW_SHA","wrong")
    with pytest.raises(ValueError,match="provenance mismatch"):
        polish.recover_short_passage_draft(whole,data,story,tier,plan,provenance,original,"latest")

def test_preview_narration_length_is_relaxed_but_normal_gate_remains():
    from long_quality_gate import verify_narration,DocumentaryQualityError
    chapters=[{"title":f"Part {i}","narration":" ".join(f"w{i}token{j}" for j in range(110))} for i in range(10)]
    assert verify_narration(chapters,variable=True,preview=True)["spoken_words"]==1100
    with pytest.raises(DocumentaryQualityError,match="need_at_least_1200"):
        verify_narration(chapters,variable=True)
    chapters[1]["narration"]=chapters[0]["narration"]
    with pytest.raises(DocumentaryQualityError,match="repeated_narration"):
        verify_narration(chapters,variable=True,preview=True)


def test_preview_coverage_reuses_only_verified_subject_intervals(tmp_path):
    from long_theme import preview_coverage
    p=tmp_path/"real.mp4"
    p.write_bytes(b"fixture")
    credit={"source":"test","id":"one","subject":"lion","visual_check":"local_clip_screening"}
    rows=[(p,6.,credit)]
    clips=preview_coverage(rows,rows,15.,1,"lion")
    assert sum(c[2]["shot_seconds"] for c in clips)==pytest.approx(15.)
    assert all(c[2]["shot_seconds"]<=c[1] for c in clips)
    assert any(c[2]["reused"] for c in clips)
    with pytest.raises(RuntimeError,match="no licensed verified"):
        preview_coverage([],rows,15.,1,"zebra")
