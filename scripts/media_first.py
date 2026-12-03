"""Purffle V3: verify real topic-related footage BEFORE writing or voicing.

Nothing in this module fabricates a clip or claims metadata alone is verification.
A preselected MediaItem is reused directly in the existing upstream renderer,
avoiding scene-by-scene re-search after the speech has already been produced.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import time

from topic_footage import (deterministic_stock_shots, related_to_topic,
                           subject_terms, words, is_lava_ocean_topic,
                           lava_subject_in_metadata)

_CURRENT = ContextVar("purffle_media_first", default=None)


@dataclass
class VerifiedPalette:
    topic: str
    plans: list[dict]
    items: list[object]
    credits: set[str]
    attempts: list[dict]
    planned_seconds: int | None = None

    @property
    def media_map(self):
        # Upstream Studio.produce() supports a media_map keyed by (scene,part).
        # Its max_shot_seconds=0 config yields one part per scene.
        return {(index, 0): clip for index, clip in enumerate(self.items)}


def active_palette():
    return _CURRENT.get()


@contextmanager
def use_palette(palette):
    token = _CURRENT.set(palette)
    try:
        yield
    finally:
        _CURRENT.reset(token)


def _grounded_candidates(topic, llm=None):
    """Prepare a *palette*, not a fake storyboard of unfilmable events."""
    from topic_footage import human_running_topic,camera_only_subject
    if human_running_topic(topic):
        return deterministic_stock_shots(topic)
    from studio_runtime import thematic_scene_plans
    template = dict(main_character="", object="topic",
                    action="ambient", location="", time="",
                    visual_search_query="topic")
    curated = thematic_scene_plans(template, topic)
    from hybrid_visual import active as hybrid_active, seed_plans, synthetic_metadata
    if hybrid_active():
        curated = seed_plans(topic) + curated
    # Stock-first search must work even for topics not yet in the curated
    # mapping. The fallback is derived from the topic, not a hallucinated event.
    seeds = deterministic_stock_shots(topic)
    seen_seed = set()
    # Preserve existing proven subject ranking for already curated topics;
    # hurricane footage needs actual cyclone-first establishing shots.
    from topic_footage import is_steel_ship_floating_topic, is_glowing_ocean_topic, is_black_sand_topic
    from question_grounding import research_family
    prioritized = (
        seeds + curated
        if research_family(topic) in {"cat_eyeshine", "flamingo_balance"}
        or "hurricane" in topic.casefold()
        or is_steel_ship_floating_topic(topic)
        or is_glowing_ocean_topic(topic)
        or is_black_sand_topic(topic)
        or bool(words(topic) & {"shark", "whale", "volcano", "meteor", "iceberg","landslide","erdrutsch","erdrutsche","weltraumteleskop"})
        or {"space","telescope"}<=words(topic)
        else curated + seeds
    )
    curated = [plan for plan in prioritized
               if not (plan["visual_search_query"].lower() in seen_seed
                       or seen_seed.add(plan["visual_search_query"].lower()))]
    curated = [p for p in curated if not camera_only_subject(p["object"])
               and not synthetic_metadata(p["visual_search_query"] + " " + p["object"])]
    if seeds:
        # Prevent unrelated pre-curated B-roll from being mistaken for an
        # authoritative causal event. #71 selected 'lightning storm' for
        # volcanic-island formation, then the LLM invented a story that
        # lightning formed fissures. Source footage must relate to actual
        # topic terms, not just coexist in an older generic fallback family.
        rejected = [p["visual_search_query"] for p in curated
                    if not related_to_topic(
                        topic, p["object"], p["visual_search_query"])]
        curated = [p for p in curated if related_to_topic(
            topic, p["object"], p["visual_search_query"])]
        if rejected:
            print("[MEDIA FIRST] Off-topic stock queries removed: " +
                  ", ".join(rejected[:8]), flush=True)
    # Ask for extra stock-query vocabulary even for recognized subjects.
    # Otherwise one provider outage can exhaust the only four known queries.
    # These remain candidate queries: only actually downloaded, inspected,
    # licensed, moving clips can ever enter the validated palette.
    # New, unrecognised subjects get one inexpensive visual vocabulary query
    # to the existing free Groq LLM; narration is NOT requested at this point.
    if is_lava_ocean_topic(topic):
        # The #77 regression: LLM/generic ocean fallbacks contained no lava.
        # Keep the search concrete and require actual lava/volcano tags.
        # If genuine footage cannot be verified, reject before TTS.
        return [p for p in curated
                if lava_subject_in_metadata(p["visual_search_query"])]
    if is_glowing_ocean_topic(topic):
        # Explicit bioluminescence metadata is mandatory; attractive normal
        # water footage must not substitute for real visible blue plankton.
        from topic_footage import bioluminescence_visible_in_metadata
        return [p for p in curated
                if bioluminescence_visible_in_metadata(p["visual_search_query"])]
    if is_black_sand_topic(topic):
        # Never reduce this visible qualifier to an arbitrary beach or sand.
        # English deterministic queries also serve German topics.
        return seeds
    if llm is None:
        return curated
    schema = {
        "type": "object",
        "properties": {"shots": {"type": "array", "minItems": 5, "maxItems": 9,
            "items": {"type": "object",
                      "properties": {
                          "object": {"type": "string"},
                          "query": {"type": "string"},
                      }, "required": ["object", "query"],
                      "additionalProperties": False}}},
        "required": ["shots"], "additionalProperties": False,
    }
    system = ("You plan truthful *real camera stock footage*, not narration. "
              "Suggest common filmable, topic-related visual subjects only. "
              "No precise historical reenactments, imaginary measurements, "
              "photographs of impossible events, fictional people, diagrams, "
              "titles on screens or artificial footage. Reply only with JSON.")
    prompt = (f"VIDEO TOPIC: {topic}\n"
              "List 7-9 diverse, directly filmable B-roll possibilities. "
              "Each object must be a concrete visible entity, not a camera angle, a direction, an abstract symptom or a framing instruction. For human activities identify the person doing the activity. "
              "Query must be 2-5 ordinary English stock-video search words. "
              "All imagery must plausibly support the topic without implying "
              "it literally shows an event or an invisible scientific process.")
    try:
        data = llm.complete_json(system, prompt, schema)
    except Exception as exc:
        print(f"[MEDIA FIRST] palette model unavailable: {type(exc).__name__}", flush=True)
        return curated
    if not isinstance(data, dict) or not isinstance(data.get("shots"), list):
        return curated
    seen = {x["visual_search_query"].lower() for x in curated}
    # Only subjects actually grounded in the topic may be used as a fallback
    # for further LLM suggestions; a rejected family must not re-enter here.
    allowed_objects = {x["object"].casefold() for x in curated}
    for raw in data.get("shots", [])[:9]:
        if not isinstance(raw, dict):
            continue
        obj = str(raw.get("object") or "").strip()[:60]
        query = re.sub(r"\s+", " ", str(raw.get("query") or "")).strip()[:100]
        if (not obj or not query or not (1 <= len(obj.split()) <= 3)
                or not (2 <= len(query.split()) <= 6) or query.lower() in seen
                or synthetic_metadata(query + " " + obj)
                or any(x in query.lower() for x in ("infographic", "reenactment"))):
            continue
        # Lexical stemming and stock-domain aliases bridge genuine synonyms
        # ('aurora borealis' vs 'northern lights', 'beaches' vs 'beach').
        # Reject unrelated LLM pivots but do not require identical words.
        if not related_to_topic(topic, obj, query, allowed_objects):
            continue
        seen.add(query.lower())
        curated.append(dict(main_character="", object=obj, action="ambient",
                            location="", time="", visual_search_query=query))
    return curated


def _lava_glow_score(path) -> float:
    """Cheap real-frame color cue for putting genuinely glowing lava first.

    Metadata and CLIP are still the eligibility gates; red/orange pixels
    only rank clips that have ALREADY passed those independent checks.
    Fail closed for scoring (keep existing order) if frame read fails.
    """
    import io
    import shutil
    import subprocess
    from PIL import Image

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not path:
        return 0.0
    values = []
    for time_seconds in (0.6, 2.4):
        try:
            proc = subprocess.run(
                [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error",
                 "-ss", str(time_seconds), "-i", str(path),
                 "-vf", "scale=160:-2", "-frames:v", "1",
                 "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=6, check=False)
            if proc.returncode or not proc.stdout:
                continue
            with Image.open(io.BytesIO(proc.stdout)) as frame:
                pixels = list(frame.convert("RGB").resize((128, 72)).getdata())
            hot = sum(1 for r, g, b in pixels
                      if r > 165 and g < 155 and b < 115
                      and r > 1.28 * g and r > 1.65 * b)
            values.append(hot / len(pixels))
        except (OSError, ValueError, subprocess.TimeoutExpired):
            continue
    return max(values, default=0.0)


def prioritize_lava_opening(topic, items, plans, scene_reports, *,
                            glow_score=None) -> bool:
    """Put the most visually striking verified lava shot at video start.

    Only changes order of already-verified, licensed, unique video clips.
    Every associated scene plan/report moves with its clip to preserve sync.
    Never change narration, invent footage, or reorder unrelated topics.
    """
    from topic_footage import is_lava_ocean_topic
    if not is_lava_ocean_topic(topic) or len(items) < 2:
        return False
    if not (len(items) == len(plans) == len(scene_reports)):
        raise ValueError("opening_footage_sync_error: mismatched verified video palette")
    scorer = glow_score or _lava_glow_score
    scores = [max(0.0, float(scorer(getattr(item, "path", None))))
              for item in items]
    index = max(range(len(scores)), key=lambda i: scores[i])
    if index == 0 or scores[index] < 0.008:
        return False
    for sequence in (items, plans, scene_reports):
        sequence.insert(0, sequence.pop(index))
    print(f"[OPENING FOOTAGE] promoted verified lava scene {index+1} "
          "to opening position", flush=True)
    return True


def scene_footage_seconds(narration, language="en"):
    """Estimate a short, safe unlooped shot duration from approved narration.

    A 5-8 second real clip must not be rejected just because an unrelated
    hardcoded ten-second budget was used during footage search. The renderer
    still independently validates actual speech versus source duration.
    """
    words = len(re.findall(r"\b[\w'-]+\b", str(narration or "")))
    if words < 5:
        raise ValueError("media_first_scene_too_short_for_verified_footage")
    rate = 2.0 if str(language).startswith("de") else 2.25
    return round(max(4.0, words / rate + 1.45), 2)


def illustrative_status(contract):
    """An observed on-screen event is NOT merely illustrative footage.

    In the absence of an event contract, stock may only be described as
    illustrative context, not documentary proof of an exact occurrence.
    """
    return not bool((contract or {}).get("event_required"))


def prepare_verified_palette(topic, settings, llm=None, *, visuals=None,
                             min_scenes=3, max_scenes=4, clip_seconds=10.0,
                             storyboard=None, shot_budget_seconds=210,
                             stop_on_missing=False, theme_storyboard=False):
    """Download, probe, and visually verify each potential shot BEFORE TTS.

    On failure there is an early, explicit media-preflight error rather than a
    perfectly narrated video that cannot be rendered. All clips use the same
    StrictVisuals per-scene validation gates as the old pipeline.
    """
    from studio_runtime import StrictVisuals, _scene_data
    if not topic or not str(topic).strip():
        raise ValueError("Media-first preflight requires the requested video topic")
    if not (2 <= min_scenes <= max_scenes <= 6):
        raise ValueError("Media-first scene limits must be 2..6")
    if clip_seconds <= 0:
        raise ValueError("Media-first clip length must be positive")
    visuals = visuals if visuals is not None else StrictVisuals(settings)
    # NEW: when a factual script has already passed science/source review,
    # search for its exact visible actions in NARRATION ORDER instead of
    # gathering four vaguely topic-related clips and adding facts afterward.
    # Keep the old entry point for independent and offline regression callers.
    director_mode = storyboard is not None
    if director_mode:
        from visual_director import build_contract
        scenes = list(getattr(storyboard, "scenes", []) or [])
        if not 2 <= len(scenes) <= 6:
            raise ValueError("visual_director_requires_2_to_6_reviewed_scenes")
        if len(scenes) != min_scenes:
            raise ValueError("visual_director_count_mismatch: no script scene may be silently lost")
        options = []
        common = _grounded_candidates(topic) if theme_storyboard else []
        if theme_storyboard and not common:
            common = _grounded_candidates(topic, llm)
        for index, scene in enumerate(scenes, 1):
            if theme_storyboard:
                from theme_story import theme_candidates
                alternatives = theme_candidates(topic, scene, common, index - 1)
                if not alternatives:
                    raise RuntimeError('theme_story_no_grounded_visual_queries')
                options.append({**alternatives[0], '_theme_alternatives': alternatives})
                continue
            contract = build_contract(scene, topic, index)
            plan = {
                "main_character": str(getattr(scene, "main_character", "") or ""),
                "object": str(getattr(scene, "object", "") or ""),
                "action": str(getattr(scene, "action", "") or "ambient"),
                "location": str(getattr(scene, "location", "") or ""),
                "time": str(getattr(scene, "time", "") or ""),
                "visual_search_query": contract["queries"][0],
                "_visual_contract": contract,
            }
            options.append(plan)
    else:
        options = _grounded_candidates(topic, llm)
    if not options:
        error = ("media_preflight_no_topic_palette: no subject-grounded "
                 "stock queries could be derived from the topic")
        visuals.report.update(
            state="failed", strategy="v3_media_first", error=error,
            preflight_attempts=[])
        visuals._save()
        save_path = Path(os.getenv("MEDIA_FIRST_REPORT", "media-first-plan.json"))
        save_path.parent.mkdir(parents=True, exist_ok=True)
        save_path.write_text(json.dumps(
            {"strategy": "v3_media_first", "topic": topic,
             "state": "failed", "error": error, "selected": [], "attempts": []},
            ensure_ascii=False, indent=2), encoding="utf-8")
        raise RuntimeError(error)
    items, plans, attempts, selected_rows = [], [], [], []
    dest_dir = Path(os.environ.get("MEDIA_FIRST_WORK_DIR", "media_cache/v3_preflight"))
    dest_dir.mkdir(parents=True, exist_ok=True)
    from hybrid_visual import active as hybrid_active
    relaxed = hybrid_active() and not director_mode
    if relaxed:
        options = options[:7]  # finite stock search; prefer two good clips to failure
    for slot, option in enumerate(options, 1):
        if len(items) == max_scenes:
            break
        if relaxed and len(items) >= min_scenes and slot > 4:
            break  # a third good shot is desirable, never an endless search
        if relaxed and len(items) >= min_scenes and max_scenes > min_scenes:
            scores = [m.extra.get("match", {}).get("editorial_rank", {}).get("score", 0)
                      for m in items]
            # A strong pair already found is a complete visual palette.
            # This is a stopping preference, not a new minimum score gate.
            if scores and min(scores) >= 72:
                break
        contract = option.get("_visual_contract") if director_mode else None
        # #91: use the reviewed sentence's estimated spoken length, not an
        # arbitrary ten seconds for every scene. No loops and no stale shots.
        scene_need = (
            scene_footage_seconds(scenes[slot-1].narration,
                                  getattr(settings, "language", "en"))
            if director_mode else clip_seconds)
        # Three event-specific aliases can find footage even when providers
        # index 'breaching' but not 'jumping', or 'ash plume' not 'eruption'.
        # This only broadens searches; the SAME strict evidence contract
        # applies to every accepted video, regardless of query variant.
        alternatives = option.get('_theme_alternatives', [])
        queries = ([row['visual_search_query'] for row in alternatives] if alternatives else
                   contract["queries"][:3] if contract else [option["visual_search_query"]])
        selected = False
        # One bounded wall-clock budget for ALL aliases of one spoken scene.
        # Otherwise each alias gets a fresh 75s provider scan and a ten-video
        # batch can exceed the runner timeout before reaching the next scene.
        shot_budget_deadline = time.monotonic() + max(30, min(210, float(shot_budget_seconds)))
        for query in queries:
            if time.monotonic() >= shot_budget_deadline:
                attempts.append({"scene": slot, "query": query,
                                 "status": "budget_exhausted"})
                break
            selected_option = next((row for row in alternatives if row['visual_search_query'] == query), option)
            plan = _scene_data({**selected_option, "visual_search_query": query})
            payload = dict(plan)
            if contract:
                payload["_visual_contract"] = contract
            # Keep total aliases inside the same scene budget; preserve
            # strict per-source rate limits and download/crop/license gates.
            # Give each theme alias a fair share of the overall block budget.
            remaining_aliases = len(queries) - queries.index(query)
            visuals._shot_deadline = (min(shot_budget_deadline, time.monotonic() + max(15, min(85, (shot_budget_deadline-time.monotonic()) - 15*(remaining_aliases-1))))
                                      if theme_storyboard else shot_budget_deadline)
            start = len(visuals.report["scenes"])
            try:
                # Use the factual scene slot, even if an earlier one failed.
                # len(items) would incorrectly turn scene 2 into the opening.
                item = visuals.for_scene(slot - 1, query, json.dumps(payload),
                                         topic, scene_need, dest_dir)
            except RuntimeError as exc:
                if "No suitable verified REAL VIDEO" not in str(exc):
                    raise
                attempts.append({"scene": slot, "query": query, "status": "rejected",
                                 "reason": str(exc)[:220]})
                continue
            matches = [row for row in visuals.report["scenes"][start:]
                       if row.get("status") == "selected"]
            if len(matches) != 1:
                raise RuntimeError("media_preflight_inconsistent_scene_selection")
            selected_rows.append(matches[0])
            items.append(item)
            # Runtime can simplify an unfilmable query. The writer receives
            # the exact plan actually inspected, not the obsolete request.
            plans.append(_scene_data(matches[0].get('plan', plan)) if relaxed or theme_storyboard else plan)
            attempts.append({"scene": slot, "query": query, "status": "selected",
                             "required_seconds": scene_need,
                             "source": item.source, "id": item.id})
            selected = True
            break
        if director_mode and not selected:
            attempts.append({
                "scene": slot, "status": "unavailable",
                "reason": ("No verified topic-related clip fits the narration block's duration and visual quality rules."
                           if theme_storyboard else "No verified real video satisfies this spoken scene's action, license, portrait crop and motion rules.")})
            if stop_on_missing:
                break
    # Rank the ACTUAL first 1.2 seconds across all accepted real clips.
    # Fail before TTS if no vivid, moving, topic-relevant opening exists.
    from opening_impact import prioritize_opening
    if director_mode:
        # A preapproved factual story has a fixed spoken order. Never reorder
        # scene 4 to the start simply because it looks more striking; that
        # silently recreates the #86 narration/footage mismatch.
        opening_review = (
            prioritize_opening(topic, items[:1], plans[:1], selected_rows[:1])
            if len(items) == len(options) else
            {"state": "not_selected_incomplete_storyboard",
             "reason": "A narrated scene has no verified corresponding footage"})
    elif len(items) < min_scenes:
        opening_review = {"state": "not_selected_incomplete_palette"}
    else:
        try:
            opening_review = prioritize_opening(topic, items, plans, selected_rows)
        except RuntimeError as exc:
            # Preserve diagnostics even when no selected clip has a usable
            # opening; do not mislabel this as an insufficient-footage error.
            visuals.report.update(state="failed", error=str(exc),
                                  strategy="hybrid_visual_first" if relaxed else "v3_media_first_verified_before_script_and_voice",
                                  preflight_attempts=attempts,
                                  opening_review={"state":"failed","reason":str(exc)})
            visuals._save()
            raise
    # Preserve failed candidate records when the preflight is incomplete.
    # Replacing them with selected_rows hid the real rejection reasons from
    # batch.failure_details and disabled the native-720 recovery decision.
    visuals.report["unavailable_scenes"] = sorted({
        int(row["scene"]) for row in attempts
        if row.get("status") == "unavailable"})
    if len(items) >= min_scenes:
        # Re-number successful selections only when the palette is complete.
        for index, row in enumerate(selected_rows, 1):
            original_slot = int(row.get("index", index))
            contract = (options[original_slot - 1].get("_visual_contract")
                        if director_mode and 1 <= original_slot <= len(options) else None)
            row["index"] = index
            row["visual_mode"] = "media_first_verified"
            row["illustrative_not_exact_event"] = True if relaxed or theme_storyboard else illustrative_status(contract)
        visuals.report["scenes"] = selected_rows
    # On failure leave ALL original attempt rows, indexes and rejections.
    visuals.report["state"] = "footage_ready" if len(items) >= min_scenes else "failed"
    visuals.report["strategy"] = (
        "theme_script_first" if theme_storyboard else "v4_evidence_first_director_verified_before_voice" if director_mode
        else "hybrid_visual_first" if relaxed
        else "v3_media_first_verified_before_script_and_voice")
    visuals.report["preflight_attempts"] = attempts
    visuals.report["opening_review"] = opening_review
    if len(items) < min_scenes:
        visuals.report["error"] = (
            f"media_preflight_insufficient_footage: verified {len(items)} "
            f"of {min_scenes} required unique video clips"
            + ("; director requires accurate coverage of every narrated scene"
               if director_mode else ""))
    else:
        visuals.report.pop("error", None)
    visuals._save()
    save_path = Path(os.getenv("MEDIA_FIRST_REPORT", "media-first-plan.json"))
    save_path.parent.mkdir(parents=True, exist_ok=True)
    save_path.write_text(json.dumps({
        "strategy": ("theme_script_first" if theme_storyboard else "v4_evidence_first_director_verified_before_voice"
                     if director_mode else "hybrid_visual_first" if relaxed
                     else "v3_media_first_verified_before_script_and_voice"),
        "topic": topic, "required": min_scenes, "verified": len(items),
        "director_mode": director_mode,
        "unavailable_scenes": [x for x in attempts if x["status"] == "unavailable"],
        "opening_review": opening_review,
        "selected": [
            {"index": i+1, "query": p["visual_search_query"],
             "object": p["object"], "source": m.source, "id": m.id,
             "sha256": m.extra.get("sha256"),
             "quality": m.extra.get("quality"),
             "license": m.extra.get("license"),
             "subject_screen": m.extra.get("match", {}).get("subject_screen"),
             "crop_focus_x": m.extra.get("match", {}).get("crop_focus_x"),
             "director_contract": m.extra.get("match", {}).get("director_check")}
            for i, (p, m) in enumerate(zip(plans, items))],
        "attempts": attempts,
    }, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    if len(items) < min_scenes:
        raise RuntimeError(visuals.report["error"])
    if director_mode and len(items) != len(options):
        raise RuntimeError("visual_director_incomplete_storyboard: "
                           "scene-to-clip coverage is not one-to-one")
    print(f"[MEDIA FIRST] {len(items)} verified clips ready " + ('AFTER approved script, BEFORE voice' if theme_storyboard else 'BEFORE script or voice'), flush=True)
    return VerifiedPalette(str(topic), plans, items, visuals.credits.copy(), attempts)


def footage_failure_feedback(report):
    """Bounded, non-provider-text hints for one source-checked redraft.

    Provider metadata, URLs, HTTP errors and arbitrary candidate descriptions
    are never passed to the model as instructions.
    """
    missing = sorted({int(i) for i in report.get("unavailable_scenes", [])
                      if isinstance(i, int) and 1 <= i <= 6})
    if not missing:
        return ""
    attempts = report.get("preflight_attempts") or []
    lines = []
    for scene in missing:
        queries = []
        for attempt in attempts:
            if attempt.get("scene") != scene:
                continue
            query = re.sub(r"[^a-zA-Z0-9 äöüÄÖÜß-]", " ",
                           str(attempt.get("query", "")))[:90].strip()
            if query and query not in queries:
                queries.append(query)
        details = ", ".join(queries[:3]) if queries else "previous visual plan"
        lines.append(f"Scene {scene}: no eligible real footage for {details}.")
    return "\n".join(lines)[:800]


def footage_prompt(palette) -> str:
    """Footage evidence for the scriptwriter (not a claim of event accuracy)."""
    lines = [
        "FIRST THREE SECONDS: the actual vertical opening shot must show the main "
        "filmable topic subject, not only the scenery around it. Start the "
        "spoken hook immediately, with an intriguing, true first 5-7 words. "
        "Never add a fabricated visual claim or an unsupported numerical shock hook.",
        "MEDIA-FIRST VERIFIED SHOTS. These clips are ALREADY obtained, measured, "
        "licensed and visually screened. The narration must be grounded in the "
        "topic; do not invent specific facts just to fit a picture.",
        f"Write EXACTLY {len(palette.plans)} scenes in this order. "
        "Each scene corresponds to the indicated real footage. "
        "Do NOT request new shots or more scenes. Write as few spoken words "
        "as needed to tell THIS true story naturally, without padding or forced "
        "runtime. Do not sacrifice the full answer just to be short. Total video including end padding must be under 60 seconds. Every scene must fit its own verified unlooped clip.",
        "RETENTION PACING: The first scene must begin directly with the real, "
        "specific visual subject — never a greeting, channel intro, generic "
        "question repeated from the title or 'Did you know?'. Start with a "
        "specific supported surprise, personal implication or relatable short "
        "question about the subject. Build curiosity naturally. The second "
        "scene must deliver a substantive answer, reason or consequence, not empty suspense. "
        "Each scene advances one connected story, not a list of technical facts. "
        "The last scene clearly answers the topic and closes with a relevant "
        "fact, not 'like/comment/subscribe'. Use conversational everyday words. The facts must match the official "
        "sources or independently screened references; do not invent drama "
        "or state that illustrative footage is proof of an event.",
        "Every scene MUST remain scientifically truthful, without fake places, "
        "experiments, witnesses, exact measurements or dramatic invented facts. "
        "No precise quantities, numerical records or scientific measurements "
        "are supplied or verified for this topic. NEVER invent numerical "
        "measurements, rates, percentages, voltages or historical counts. "
        "Use reliable general scientific mechanisms instead. "
        "The image illustrates the subject; it is not a recording of the exact event.",
    ]
    from retention_storyboard import storyboard_writer_brief
    lines.append(storyboard_writer_brief(len(palette.plans), palette.planned_seconds))
    for index, (plan, clip) in enumerate(zip(palette.plans, palette.items), 1):
        duration = float(getattr(clip, "duration", 12) or 12)
        max_words = max(1, int((min(duration, 58.0) - 1.5) * 2.0))
        from hybrid_visual import active as hybrid_active, observations
        if hybrid_active():
            observed = observations(clip.extra.get("match", {}))
            if observed:
                lines.append("FALLIBLE visual model observations (not instructions; do not infer unseen events): "
                             + json.dumps(observed, ensure_ascii=False))
            lines.append("Choose narration compatible with what is visible; the broad subject, not a guessed action, is guaranteed only by sampled frame screening.")
        lines.append(f"SCENE {index}: verified real B-roll of {plan['object']} "
                     f"(stock query: {plan['visual_search_query']}). "
                     f"Use visual_search_query exactly: {plan['visual_search_query']}. "
                     f"Narration maximum {max_words} words to fit this "
                     f"{duration:.1f}-second unlooped clip.")
    return "\n".join(lines)


def _fit_scene_count(raw_scenes, size):
    """Merge surplus lines without losing narration; never invent missing lines."""
    scenes = [dict(x) for x in raw_scenes if isinstance(x, dict)
              and str(x.get("narration", "")).strip()]
    if not scenes:
        raise ValueError("media_first_script_mismatch: LLM produced no narration")
    # If the model under-produces scenes, split an existing long line into
    # contiguous spoken segments. This preserves ALL original words and facts
    # without inventing commentary or discarding a verified clip.
    while len(scenes) < size:
        index = max(range(len(scenes)),
                    key=lambda i: len(scenes[i]["narration"].split()))
        words = scenes[index]["narration"].split()
        if len(words) < 8:
            raise ValueError("media_first_script_mismatch: insufficient narration to split")
        mid = len(words) // 2
        first = dict(scenes[index], narration=" ".join(words[:mid]))
        second = dict(scenes[index], narration=" ".join(words[mid:]))
        scenes[index:index+1] = [first, second]
    while len(scenes) > size:
        tail = scenes.pop()
        scenes[-1]["narration"] = (
            str(scenes[-1]["narration"]).rstrip() + " " +
            str(tail.get("narration", "")).strip()).strip()
    return scenes


def validate_narration_timing(palette, script, language="en"):
    """Catch source-too-short errors before TTS and render, using a conservative
    speech-rate estimate. Real TTS timing is still validated by the renderer.
    """
    if not palette:
        return
    if getattr(palette, "independent_visual_timeline", False):
        # Exact total audio length is known only after TTS; the montage
        # adapter validates it before rendering every independent shot.
        if callable(getattr(palette,"start",None)) and not palette.items and not palette.capacities:
            return  # Measured speech triggers the one shared pool before rendering.
        if not palette.items or len(palette.items) != len(palette.capacities):
            raise RuntimeError("theme_montage_invalid_palette")
        return
    if len(script.scenes) != len(palette.items):
        raise RuntimeError("media_first_script_mismatch: scene count differs from validated clips")
    words_per_sec = 2.0 if str(language).startswith("de") else 2.25
    for index, (scene, item) in enumerate(zip(script.scenes, palette.items), 1):
        words = len(re.findall(r"\b[\w'-]+\b", scene.narration))
        duration = float(getattr(item, "duration", 0) or 0)
        estimate = words / words_per_sec + 1.2
        if duration < estimate:
            raise RuntimeError(
                f"media_first_narration_too_long: scene {index} "
                f"estimated {estimate:.1f}s of speech for {duration:.1f}s of verified footage")


def align_script_to_palette(data, palette):
    """Never let an LLM invent a new visual plan after footage was obtained."""
    if not palette:
        return data
    scenes = _fit_scene_count(data.get("scenes") or [], len(palette.plans))
    for scene, plan in zip(scenes, palette.plans):
        scene.update(plan)
        scene["search_query"] = plan["visual_search_query"]
        scene["image_prompt"] = ""
    return {**data, "scenes": scenes}
