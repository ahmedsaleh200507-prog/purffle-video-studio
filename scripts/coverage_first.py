"""Bounded real-picture + answer evidence preflight, then measured narration."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
import math
import re
import shutil
import tempfile
import threading
import time
from batch import write_json

MIN_COVERAGE=12.0
VISUAL_BUDGET=420

class CoverageInputError(RuntimeError):
    pass

def initial_word_budget(seconds,language):
    if not math.isfinite(seconds) or seconds<MIN_COVERAGE:
        raise RuntimeError("coverage_insufficient: less than 12 verified picture seconds")
    return min(85,math.floor((seconds-1.6)*(2.15 if str(language).startswith("de") else 2.35)))

def prepare_inputs(studio,settings,topic,*,story_callback=None):
    from science_sources import plan_research_search,discover_answer_evidence
    from theme_story import use_theme
    from hybrid_visual import use_hybrid
    from theme_montage import prepare_theme_pool, usable_picture_pool
    from media_first import _grounded_candidates
    from question_grounding import animal_subjects,research_family
    from topic_footage import related_to_topic
    plan=plan_research_search(studio.llm,topic,settings.language)
    visual_topic=plan[0] if str(settings.language).startswith("de") else topic
    # A translated search plan cannot replace an explicitly named species.
    original_animals=animal_subjects(topic)
    if original_animals and animal_subjects(visual_topic)!=original_animals:
        visual_topic=topic
    # Finish any visual vocabulary LLM call before parallel research. The
    # visual verifier only uses local vision models, not the shared router.
    with use_theme(),use_hybrid():
        plans=[p for p in _grounded_candidates(visual_topic) if related_to_topic(visual_topic,p['object'],p['visual_search_query'])]
        if not plans and not animal_subjects(visual_topic) and not research_family(visual_topic):
            plans=_grounded_candidates(visual_topic,studio.llm)
    start=time.monotonic()
    stop=threading.Event()
    def collect_picture():
        with use_theme(),use_hybrid():
            return prepare_theme_pool(visual_topic,settings,None,None,
                coverage_first=True,budget_seconds=VISUAL_BUDGET,candidate_plans=plans,
                stop=stop.is_set)
    # Research and narration use the text router on the calling thread.
    # Footage has its own visual context and never calls that shared router.
    # A failed picture search cannot erase the independently reviewed story.
    with ThreadPoolExecutor(max_workers=1,thread_name_prefix="theme-picture") as executor:
        future=executor.submit(collect_picture)
        def get_palette():
            try:
                palette=future.result()
            except Exception as exc:
                raise CoverageInputError(str(exc)) from exc
            if not usable_picture_pool(palette.capacities):
                raise CoverageInputError("coverage_insufficient: need 12 verified seconds across clips, or one continuous verified 20-second clip")
            print("[COVERAGE FIRST] Real clips:",len(palette.items),"available seconds:",round(sum(palette.capacities),3),
                  "parallel preflight seconds:",round(time.monotonic()-start,2),flush=True)
            return palette
        try:
            evidence,actual_plan=discover_answer_evidence(topic,settings.language,studio.llm,search_plan=plan)
            if story_callback is not None:
                return story_callback(evidence,actual_plan,get_palette)
            return evidence,actual_plan,get_palette()
        finally:
            stop.set()

@dataclass
class PreparedVoice:
    speech: object
    narration: str
    language: str
    total: float
    directory: Path

def measure_candidate(studio,settings,screenplay,directory,coverage,*,extend=None):
    from purffle_shorts.pipeline import END_PAD
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    speech=studio._speak(screenplay,directory,settings)
    total=round(float(speech.duration)+END_PAD,3)
    if not math.isfinite(total) or total<=0:
        raise RuntimeError("coverage_story_unfit: invalid measured narration")
    count=len(re.findall(r"\b[\w'-]+\b",str(screenplay.narration)))
    if total>coverage and total<60 and extend is not None:
        coverage=max(coverage, float(extend(total)))
    if total<=coverage and total<60:
        return {"state":"fits","duration":total},PreparedVoice(speech,str(screenplay.narration),settings.language,total,directory)
    budget=max(0,math.floor(count*max(0.,coverage-END_PAD-.65)/max(.1,total-END_PAD)))
    return {"state":"too_long","duration":total,"next_word_budget":budget},None

def draft_for_coverage(studio,settings,topic,evidence,search_plan,palette,report_dir):
    from theme_story import draft_theme_story
    from simple_story import draft_story
    from visual_language_review import release_engines
    # Initial draft is independent of the picture budget. Only the actual
    # approved Piper audio may trigger extension and then a targeted edit.
    resolve_palette=palette if callable(palette) else lambda palette=palette:palette
    palette=None
    coverage=0.
    budget=65
    directory=Path(tempfile.mkdtemp(prefix="coverage-voice-",dir=str(Path(report_dir).resolve())))
    prepared=None
    measured=[]
    extension_attempted=False
    def try_extend(total):
        nonlocal coverage, extension_attempted
        if not extension_attempted and palette.extend is not None:
            extension_attempted=True
            palette.extend(total)
            coverage=sum(palette.capacities)
            release_engines()
        return coverage
    def check(screenplay):
        nonlocal prepared,palette,coverage
        if palette is None:
            palette=resolve_palette()
            coverage=sum(palette.capacities)
            # Never release engines while the picture worker is using them.
            release_engines()
        trial=directory/str(len(measured)+1)
        result,prepared=measure_candidate(studio,settings,screenplay,trial,coverage,extend=try_extend)
        measured.append(result)
        print("[COVERAGE FIRST] Actual voice",result,"coverage",round(coverage,3),flush=True)
        return result
    try:
        _,screenplay,pick,writer,evidence=draft_theme_story(
            studio,settings,topic,evidence,script_only=True,draft_writer=draft_story,
            audience_first=True,search_plan=search_plan,word_budget=budget,duration_check=check)
        if prepared is None or prepared.narration!=str(screenplay.narration):
            raise RuntimeError("coverage_story_unfit: no measured accepted narration")
        palette.extend=None
        prepared.directory=directory
        write_json(Path(report_dir)/"coverage-first-report.json",{
            "state":"ready","verified_picture_seconds":round(coverage,3),
            "initial_word_budget":budget,"measured_voice_with_pad_seconds":prepared.total,
            "unique_clips":len(palette.items),"extension_attempted":extension_attempted,"measurements":measured})
        return palette,screenplay,pick,writer,evidence,prepared
    except Exception:
        shutil.rmtree(directory,ignore_errors=True)
        raise

@contextmanager
def use_prepared_voice(studio,prepared):
    if prepared is None:
        yield
        return
    original=studio._speak
    consumed=False
    def speak(screenplay,work,settings):
        nonlocal consumed
        if consumed or str(screenplay.narration)!=prepared.narration or settings.language!=prepared.language or settings.tts_engine!="piper":
            raise RuntimeError("coverage_voice_mismatch: refusing to render a different narration or voice")
        consumed=True
        audio=Path(prepared.speech.audio)
        target=Path(work)/("prepared-voice"+audio.suffix)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(audio,target)
        return replace(prepared.speech,audio=target)
    studio._speak=speak
    try:
        yield
    finally:
        studio._speak=original
        shutil.rmtree(prepared.directory,ignore_errors=True)
