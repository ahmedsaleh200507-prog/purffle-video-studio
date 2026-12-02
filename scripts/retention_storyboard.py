"""Purffle's topic-adaptive four-phase storytelling standard.

The structure is based on the *story*, not four artificially equal video clips.
For 3-4 verified camera shots, the first clip contains hook + curiosity;
later clips supply real facts and a payoff. It never weakens science, source,
license, voice, motion, speaker or caption checks.

YouTube audience retention and monetization can only be judged by actual
channel metrics and platform review; this report does NOT certify either.
"""
from __future__ import annotations

from difflib import SequenceMatcher
import json
import math
from pathlib import Path
import re


STANDARD_SECONDS = 30  # reporting reference only
MAX_SHORT_SECONDS = 60.0


def validate_short_duration(seconds):
    """Enforce the user's strict sub-minute policy on the measured MP4."""
    seconds = float(seconds)
    if not math.isfinite(seconds) or not 0 < seconds < MAX_SHORT_SECONDS:
        raise RuntimeError(f"short_duration_invalid: {seconds}s; expected 0 < duration < 60s")
    return seconds


def flexible_duration_prompt(prompt):
    """Replace the pinned upstream's approximate fixed word/scene target."""
    return re.sub(
        r"(?m)^- Total narration about .*? words \(~.*? seconds spoken\), split into about .*? scenes\.$",
        "- No fixed runtime, word count or scene count. Give the complete, satisfying source-supported answer in natural speech; use only the time genuinely needed. Final video including end padding MUST be under 60 seconds. Fit the available verified shots, without filler, rushed speech or omitting the essential explanation.",
        prompt, count=1)

PHASES = (
    ("hook", 0, 2, "Striking verified footage + an immediate concrete opening"),
    ("curiosity", 2, 8, "First useful fact and natural unanswered question"),
    ("development", 8, 22, "Fresh facts, relevant shots, no repetition or filler"),
    ("payoff", 22, 30, "Complete factual answer with satisfying visual ending"),
)

_EN_INTROS = (
    "welcome", "hello everyone", "hey guys", "hi everyone",
    "in this video", "today we will", "today we're", "did you know",
    "let me tell you", "have you ever wondered", "before we begin",
)
_DE_INTROS = (
    "willkommen", "hallo zusammen", "in diesem video", "heute zeigen wir",
    "heute werden wir", "wusstest du", "bevor wir anfangen",
)
_BAD_ENDINGS = (
    "like and subscribe", "subscribe to", "hit the bell",
    "follow for more", "comment below", "share this video", "share with", "send this to", "tell your friends",
    "stay tuned", "watch part two", "don't forget to like",
    "like das video", "abonniere", "kommentiere unten",
    "folgt mir", "vergesst nicht zu abonnieren",
)


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:['’][^\W_]+)?", str(text).casefold(), flags=re.UNICODE)


def choose_duration_seconds(topic: str, scene_count: int, *, fact_count: int = 0) -> int:
    """Choose an editorial LENGTH TARGET from topic and grounded material.

    It is not a speech hard-stop. Actual duration is determined by real
    narration, and no filler or looping is ever permitted to meet the target.
    """
    if not 2 <= scene_count <= 6:
        raise ValueError("Full Shorts duration needs 2–6 verified real scenes")
    terms = _words(topic)
    complexity = min(6, len(terms) // 3)
    evidence_depth = min(8, max(0, fact_count - 2) * 2)
    # More available verified scenes and more evidence permit a longer story.
    # Short single-mechanism topics should naturally get a shorter plan.
    return min(55, max(16, round(scene_count * 6.25 + complexity + evidence_depth)))


def editorial_phase_windows(seconds: float = STANDARD_SECONDS) -> list[dict]:
    """Scale storytelling BEATS, keeping the crucial first-second hook short.

    There are no fixed cuts: the MP4 may last 18, 25, 38, 45 seconds, etc.
    A viewer's behavior is measured only in YouTube Studio, not by this plan.
    """
    seconds = float(seconds)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Video duration must be positive and finite")
    hook_end = min(2.0, seconds * .2)
    curiosity_end = max(hook_end, seconds * 8 / 30)
    development_end = max(curiosity_end, seconds * 22 / 30)
    edges = (0, hook_end, curiosity_end, development_end, seconds)
    return [
        {"name": name, "start_seconds": round(edges[i], 2),
         "end_seconds": round(edges[i+1], 2), "goal": purpose}
        for i, (name, _begin, _end, purpose) in enumerate(PHASES)
    ]


EDITORIAL_PRIORITIES = {
    "curiosity": 40, "engaging_delivery": 30,
    "surprising_supported_fact": 20, "necessary_explanatory_detail": 10,
}


def curiosity_writer_brief() -> str:
    return (
        "CURIOSITY-FIRST ENTERTAINMENT SHORT, NOT A LECTURE. Write for a "
        "casual viewer scrolling on a phone, not a science classroom. "
        "The priorities are surprise and curiosity, enjoyable storytelling, "
        "then just enough information to satisfy the question. This style "
        "applies to nature, strange true events, history, technology, space, "
        "everyday life and human biology, not just scientific mechanisms. "
        "Editorial priorities: curiosity 40%, engaging delivery 30%, surprising "
        "supported fact 20%, necessary explanatory detail 10%. These are writing "
        "preferences, not measured probabilities or eligibility scores. Accuracy "
        "and answering the question are non-negotiable, not weighted trade-offs. "
        "Pick ONE compelling source-supported detail or contrast as the story's "
        "center. Within this SAME response, consider three openings: a surprising "
        "true statement, a concrete everyday question, and a personal implication "
        "or unexpected contrast. Choose the one with the strongest specific "
        "curiosity gap that the available facts can honestly resolve. Return "
        "ONLY the final script in the requested JSON schema, not your alternatives. "
        "Do not spend extra model calls on them. "
        "Start with a concrete surprise, paradox, relatable comparison or "
        "short question that creates genuine curiosity, ideally in five to "
        "eight spoken words. A vivid spoken hypothetical is fine if clearly "
        "hypothetical and not presented as real footage or a real event. "
        "Do not recycle 'imagine', 'there is a catch', or any one hook formula "
        "for every topic. Speak like an engaging friend: use everyday words, "
        "active verbs, varied sentence rhythm, short sentences, and natural "
        "English or German. Skip Latin species names, definitions, terminology, "
        "technical details and academic explanations unless essential to the "
        "answer; when necessary, explain a term in ordinary words. "
        "Do not list a sequence of textbook facts. Turn the strongest fact "
        "into a miniature story: surprise, useful clue, reveal, memorable "
        "payoff. Deliver useful information early, not empty suspense. "
        "Write one connected thought, not isolated sentences for individual "
        "clips. The next sentence should make the previous one more interesting. "
        "Use a natural turn such as a contrast, a reason, or a consequence, "
        "where supported. A two-shot story can carry all the beats: opening "
        "and clue in the first shot, answer and memorable implication in the second. "
        "Prefer a concrete everyday image in the viewer's mind to abstract definitions. "
        "Address the viewer directly when natural, not as a mandatory formula. "
        "Read the draft as if speaking to a friend; replace stiff, formal or "
        "translated-sounding phrasing with native everyday speech. "
        "A short relatable question must introduce or accompany a supported fact, "
        "not occupy an entire scene without substance. "
        "A clearly signaled analogy can help; never turn it into a false "
        "literal claim. For mysteries distinguish established facts from "
        "theories and unknowns. Never invent an event or present a rumor "
        "as fact. Keep the exact question and all factual claims source-supported. "
        "If a surprising claim is not supported, choose a smaller true one. "
        "Avoid sensational exaggeration, generic shock-bait and fake cliffhangers. "
        "Prefer distinct 3–5 second shots where real footage is abundant. "
        "Do not require extra shots when suitable real footage is scarce. "
        "End on the reveal, consequence, twist or memorable limitation; "
        "no textbook recap, moral lesson, or generic CTA. "
        "The closing line should leave the viewer with a clear answer and a "
        "detail worth telling someone else. Aim for the authentic viewer reaction "
        "'Wow, I didn\u0027t know that!' (German: 'Das wusste ich gar nicht!'), never speak "
        "these catchphrases in the narration. For a why/how question explain the actual "
        "mechanism with a useful concrete consequence; do not merely name the subject "
        "or repeat the same fact in different words. A complete answer takes precedence "
        "over brevity, within the strict sub-minute limit. Do not invent a twist just to "
        "make an ordinary fact sound extraordinary. "
        "Before returning JSON, silently ask: Would I want to hear the next "
        "sentence? Does the ending answer the opening? Can any word be removed "
        "without losing the meaning or enjoyment? Keep the best compact version. "
        "The sources are for the research team, not for an academic voiceover."
    )


def storyboard_writer_brief(scene_count: int, planned_seconds: int | None = None) -> str:
    if not 1 <= scene_count <= 6:
        raise ValueError("Retentive Shorts require 1 to 6 real scenes")
    proposed = planned_seconds if planned_seconds is not None else (
        choose_duration_seconds("educational documentary", scene_count)
        if scene_count >= 2 else 12)
    beats = editorial_phase_windows(proposed)
    return (
        "MANDATORY FLEXIBLE FOUR-PHASE SHORTS STORY STRUCTURE. "
        "The topic and validated facts determine the length: NO mandatory "
        "30-second runtime, and no filler to match a target. "
        f"Planned narrative length approx {proposed} seconds, adjustable "
        "in either direction to fully answer the question, always under 60 seconds including end padding. Never cut essential facts to hit an estimate. "
        "0–2s HOOK — FIRST 1–2 SECONDS ARE MOST IMPORTANT: Start with the "
        "strongest ACTUALLY VERIFIED real moving footage and a SHORT, vivid, "
        "specific true spoken opening. No title card, no silence, no greeting, "
        "no repeated full video title, no unrelated shot. "
        f"CURIOSITY — by around {beats[1]['end_seconds']}s give the "
        "first meaningful fact without delaying the answer. "
        f"DEVELOPMENT — until around {beats[2]['end_seconds']}s, "
        "advance with fresh science and genuinely relevant shots. "
        "PAYOFF — in the remaining final segment, answer clearly and "
        "finish on a meaningful image, with no CTA or fake cliffhanger. "
        f"You have {scene_count} verified shots, not necessarily four beats "
        "mapped one-to-one onto four shots. "
        "A 1-shot preview has all four beats in one shot. "
        "With three shots, hook and curiosity share the first shot; "
        "later shots advance and resolve the question. "
        "Do not loop footage or stretch narration to a specified length. "
        "Write a UNIQUE source-grounded explanation for THIS topic, "
        "avoid interchangeable or repetitive mass-produced shock-bait, "
        "and retain the independent facts and footage review. "
        + curiosity_writer_brief()
    )


def audit_storyboard(topic: str, screenplay, language="en", *, scenes=None, planned_seconds=None, editorial_reviewed_path=False) -> dict:
    """Reject obviously weak templated intros and spam *before* narrator TTS.

    This simple deterministic editorial check complements, but never replaces,
    the independent factual and visual model checks. It is NOT a prediction
    of audience retention or YouTube monetization eligibility.
    """
    source = scenes if scenes is not None else getattr(screenplay, "scenes", ())
    texts = [
        str(scene["narration"] if isinstance(scene, dict) else getattr(scene, "narration", "")).strip()
        for scene in source
    ]
    if not 2 <= len(texts) <= 6 or any(not _words(t) for t in texts) or (
            not editorial_reviewed_path and any(len(_words(t)) < 5 for t in texts)):
        raise RuntimeError("retention_storyboard_invalid: scenes missing or too short")
    opening = texts[0].casefold()
    first_phrase = " ".join(_words(opening)[:8])
    intros = _DE_INTROS if str(language).startswith("de") else _EN_INTROS
    if not editorial_reviewed_path and any(opening.startswith(intro) for intro in intros):
        raise RuntimeError("retention_storyboard_invalid: generic intro before useful hook")
    if any(term in " ".join(texts).casefold() for term in _BAD_ENDINGS):
        raise RuntimeError("retention_storyboard_invalid: generic engagement CTA")
    # The opening must not simply read the video's existing question aloud.
    topic_tokens, hook_tokens = _words(topic), _words(texts[0])
    if (not editorial_reviewed_path and topic_tokens and len(hook_tokens) > 5
            and topic_tokens == hook_tokens[:len(topic_tokens)]):
        raise RuntimeError("retention_storyboard_invalid: full title repeated as intro")
    for one, two in zip(texts, texts[1:]):
        if SequenceMatcher(None, _words(one), _words(two)).ratio() >= .88:
            raise RuntimeError("retention_storyboard_invalid: repeated scene narration")
    if not editorial_reviewed_path and len(_words(texts[-1])) < 7:
        raise RuntimeError("retention_storyboard_invalid: no substantive final answer")
    return {
        "state": "editorial_screen_passed",
        "version": "shorts_four_phase_adaptive_v2",
        "duration_policy": "topic_and_verified_footage_adaptive_not_fixed",
        "planned_duration_seconds": planned_seconds,
        "example_reference_seconds": STANDARD_SECONDS,
        "phases": editorial_phase_windows(planned_seconds or STANDARD_SECONDS),
        "scene_count": len(texts),
        "language": str(language)[:2],
        "first_spoken_words": " ".join(_words(texts[0])[:7]),
        "last_scene_word_count": len(_words(texts[-1])),
        "narration_word_count": sum(map(lambda x: len(_words(x)), texts)),
        "creative_style": "curiosity_first_social_short",
        "editorial_priorities": EDITORIAL_PRIORITIES.copy(),
        "editorial_pacing": {"scene_word_counts": [len(_words(t)) for t in texts],
                            "language_goal": "everyday_conversation_not_academic",
                            "story_goal": "one_true_surprise_and_memorable_payoff",
                            "hook_strategy": "three_internal_alternatives_choose_one",
                            "narrative_flow": "connected_thoughts_not_fact_list",
                            "payoff_goal": "clear_answer_worth_retelling",
                            "opening_sentence_words": len(_words(re.split(r"[.!?]", texts[0], maxsplit=1)[0])),
                            "preferred_shot_seconds": [3, 5],
                            "enforcement": "advisory_not_a_new_failure_gate"},
        "originality_notes": [
            "Unique question-specific educational narration required",
            "Source licensing and truthful interpretation required",
            "Mass-produced video templates are not monetization-certified",
            "No fake views or misleading retention statistics",
        ],
        "scope": "Script structure checked, not an audience-retention guarantee",
    }


def save_storyboard_report(filename, audit: dict, *, duration_seconds=None):
    result = dict(audit)
    if duration_seconds is not None:
        seconds = float(duration_seconds)
        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("Invalid real MP4 duration")
        result["actual_video_duration_seconds"] = round(seconds, 2)
        result["editorial_phase_targets_scaled_to_video"] = editorial_phase_windows(seconds)
        result["warning"] = (
            "Time ranges are target editorial windows; only YouTube Studio "
            "can measure actual viewer retention and monetization."
        )
    p = Path(filename)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return p
