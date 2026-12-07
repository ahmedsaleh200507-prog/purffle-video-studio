"""Run 1–10 independent jobs; preserve diagnostics and fail on any failed video."""
from __future__ import annotations

import json
import os
import signal
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    content = json.dumps(value, ensure_ascii=False, indent=2)
    for name in ('GROQ_API_KEY', 'GEMINI_API_KEY', 'NVIDIA_API_KEY', 'PIXABAY_API_KEY', 'PEXELS_API_KEY', 'COVERR_API_KEY', 'COVER2', 'NPS_API_KEY', 'VECTEEZY_API_KEY', 'EUROPEANA_API_KEY', 'GITHUB_TOKEN', 'GH_TOKEN', 'HF_TOKEN'):
        secret = os.environ.get(name, '')
        if secret:
            content = content.replace(secret, '[REDACTED]')
    tmp.write_text(content, encoding='utf-8')
    tmp.replace(path)


def publish_progress(stage,phase=None):
    """Report the live worker boundary, even if a timeout kills the process.
    A progress record is never an approved result or an output package.
    """
    target=os.getenv("JOB_RESULT")
    if target:
        try:
            write_json(Path(target),{"status":"running","mp4":None,"stage":stage,
                                     "phase":phase or stage})
        except OSError:
            pass


def parse_topic(raw: str):
    raw = raw.strip()
    if raw.lower().startswith(('de|', 'en|')):
        lang, topic = raw.split('|', 1)
        lang, topic = lang.strip().lower(), topic.strip()
    elif '|' in raw and raw.split('|', 1)[0].strip().lower() in ('fr', 'es', 'it'):
        raise ValueError('Language prefix must be en| or de|')
    elif raw[:3].lower() in ('de ', 'en '):
        lang, topic = raw[:2].lower(), raw[3:].strip()
    else:
        # Infer German for unprefixed German prose instead of silently
        # synthesizing an English voice. Explicit de| / en| always wins.
        import re
        german_markers = re.findall(
            r"\b(?:die|der|das|und|eine|einer|wurden|welcher|diese|doch|vor|jahrhunderten|geheimnisse|menschen|orte|ich|du|wir|nicht|mehr|warum|beim|zwischen|wieder|plötzlich|gehst|weißt|vergessen|küche|gehirn)\b",
            raw.lower(),
        )
        lang, topic = ('de' if len(german_markers) >= 3 or
                       any(ch in raw for ch in 'äöüßÄÖÜ') else 'en'), raw
    # Production #85: all ten ideas were accidentally pasted into video_1,
    # so the renderer searched for a nonsensical combined topic. Fail early
    # instead of wasting providers, model downloads and voice setup.
    import re
    if (re.search(r'(?i)(?:^|\s)(?:en|de)\s*\|', topic)
            or len([line for line in topic.splitlines() if line.strip()]) > 1):
        raise ValueError('Each video_N field must contain EXACTLY ONE topic; '
                         'put the next en| or de| topic in the next video field')
    if not topic or len(topic) > 2000:
        raise ValueError('Topic must contain 1–2000 characters')
    return lang, topic


def _rejection_category(reason: str) -> str:
    """Classify one actual candidate rejection rather than unrelated API logs."""
    reason = str(reason).lower()
    categories = (
        ("metadata_rejected", ("scene metadata lacks", "metadata does not describe")),
        ("semantic_mismatch", ("visual scene mismatch", "visual mismatch", "hybrid_subject_contradiction")),
        ("insufficient_native_resolution", ("insufficient_native_resolution", "below 720 short side", "requires short side")),
        ("insufficient_duration", ("without looping", "source too short")),
        ("license_rejected", ("incompatible candidate license", "license provenance")),
        ("no_motion", ("insufficiently moving", "static or", "no moving video stream")),
        ("download_invalid", ("invalid video", "download failed", "corrupt")),
    )
    return next((label for label, parts in categories
                 if any(part in reason for part in parts)), "other")


def classify_failure(message: str, log_text: str = "", details=None) -> str:
    """Use root worker error and actual scene rejections before incidental logs."""
    direct = str(message).lower()
    # Prefer exact V3 preflight errors over unrelated 'rate limit' text in
    # provider-health summaries; #71 had ZERO provider search attempts.
    for prefix, category in (
        ("theme_montage_no_grounded_queries", "topic_palette_empty"),
        ("theme_montage_insufficient_verified_seconds", "insufficient_verified_clips"),
        ("coverage_insufficient", "insufficient_verified_clips"),
        ("coverage_word_limit", "narration_duration_mismatch"),
        ("coverage_actual_voice_too_long", "narration_duration_mismatch"),
        ("coverage_story_unfit", "narration_duration_mismatch"),
        ("coverage_voice_mismatch", "voice_invalid"),
        ("media_preflight_no_topic_palette", "topic_palette_empty"),
        ("media_preflight_insufficient_footage", "insufficient_verified_clips"),
        ("unverified_quantitative_claim", "unverified_factual_claim"),
        ("retention_storyboard_invalid", "storyboard_quality_rejected"),
        ("editorial_quality_rejected", "storyboard_quality_rejected"),
        ("editorial_quality_unavailable", "editorial_reviewer_unavailable"),
        ("local_context_overflow", "local_context_overflow"),
        ("local_ranked_no_eligible_model", "local_model_selection_unavailable"),
        ("local_ranked_models_unavailable", "local_model_runtime_unavailable"),
        ("all permitted local models unavailable", "local_model_runtime_unavailable"),
        ("missing structured scene fields", "script_visual_schema_invalid"),
        ("science_sources_unavailable", "science_reference_unavailable"),
        ("science_review_unavailable", "science_reviewer_unavailable"),
        ("science_claim_unverified", "science_claim_unsupported"),
        ("reference_voice_not_ready", "approved_english_voice_unavailable"),
        ("reference_voice_failed", "approved_english_voice_validation"),
        ("offtopic_lava_ocean", "offtopic_footage"),
    ):
        if prefix in direct:
            return category
    full_log = str(log_text)[-24000:].lower()
    if "no suitable verified real video" in direct or "no verified real video" in direct:
        category_counts = (details or {}).get("rejection_categories") or {}
        relevant = {k: v for k, v in category_counts.items()
                    if k not in ("other", "non_video_or_duplicate") and v > 0}
        if relevant:
            return max(relevant, key=lambda key: relevant[key])
        if "scene metadata" in full_log:
            return "metadata_rejected"
        return "no_candidates"
    combined = direct + chr(10) + full_log
    checks = (
        # Legacy static smoke tests rely on these precise generic labels.
        # Specific footage/voice failures below use the richer categories.
        ("timeout", ("video timed out after",)),
        ("source_not_found", ("no suitable footage found",)),
        ("provider_auth", ("http_401", "http_403", "http 401", "http 403", "unauthorized", "forbidden")),
        ("provider_rate_limit", ("http_429", "http 429", "rate limit", "quota exceeded", "circuit_open")),
        ("provider_timeout", ("provider timeout", "network_or_json_error", "api request or json parsing failed")),
        ("missing_api_key", ("api_key missing", "api key missing", "groq_api_key missing", "missing pexels_api_key")),
        ("insufficient_native_resolution", ("insufficient_native_resolution", "portrait crop would upscale")),
        ("metadata_rejected", ("scene metadata lacks", "scene metadata does not describe")),
        ("semantic_mismatch", ("visual scene mismatch", "unrelated metadata")),
        ("license_rejected", ("unverified or incompatible candidate license", "missing license provenance")),
        ("insufficient_duration", ("without looping", "source too short")),
        ("no_motion", ("insufficiently moving", "static or", "no moving video stream")),
        ("download_invalid", ("invalid video", "download failed", "corrupt", "invalid media")),
        ("voice_timeout", ("tts deadline exceeded", "voice deadline exceeded", "edge tts deadline")),
        ("voice_invalid", ("free narration failed", "voice alignment", "narration audio is missing")),
        ("render_failure", ("ffmpeg", "ffprobe", "render refused", "output resolution mismatch")),
        ("no_candidates", ("no suitable verified real video", "no candidates", "no verified real video")),
        ("provider_access", ("provider disabled", "unsupported provider")),
        ("unexpected", ("traceback", "worker exited with status", "exception")),
    )
    return next((category for category, patterns in checks
                 if any(pattern in combined for pattern in patterns)), "unknown")


def failure_details(target: Path):
    """Retain the failing scene and provider evidence without hiding the worker error."""
    details = {}
    job_file = target / 'job-result.json'
    if job_file.is_file():
        try:
            worker = json.loads(job_file.read_text(encoding='utf-8'))
            for field in ('stage', 'phase', 'exception_type', 'error'):
                if worker.get(field):
                    details[field] = worker[field]
        except (ValueError, OSError):
            pass
    footage_file = target / 'footage-report.json'
    if footage_file.is_file():
        try:
            report = json.loads(footage_file.read_text(encoding='utf-8'))
            scenes = report.get('scenes') or []
            failed = [s for s in scenes if s.get('status') == 'failed']
            # An earlier query may have failed before a later alias succeeded.
            # Diagnose the genuinely unavailable storyboard slot, not merely
            # the last incidental rejected search from another scene.
            missing = {i for i in report.get('unavailable_scenes', [])
                       if isinstance(i, int) and 1 <= i <= 6}
            if missing:
                failed = [s for s in failed if s.get('index') in missing]
            if failed:
                scene = failed[-1]
                details['scene'] = scene.get('index')
                details['query'] = scene.get('plan', {}).get('visual_search_query', '')
                rejections = scene.get('rejections') or []
                # Retries of one logical scene are separate report entries.
                # Count reasons from all attempts of the actual failed scene.
                attempted = [s for s in scenes if s.get('index') == scene.get('index')
                             and s.get('status') == 'failed']
                all_rejections = [rej for attempt in attempted
                                  for rej in attempt.get('rejections', [])]
                categories = {}
                for rej in all_rejections:
                    reason = str(rej.get('reason', ''))
                    group = (_rejection_category(reason) if "non_video_or_duplicate" not in reason
                             else "non_video_or_duplicate")
                    categories[group] = categories.get(group, 0) + 1
                details['rejection_categories'] = categories
                details['rejection_count'] = len(all_rejections)
                details['latest_rejections'] = all_rejections[-8:]
                providers = [r.get('source') for r in rejections if r.get('source')]
                details['provider'] = providers[-1] if providers else None
            details['provider_events'] = (report.get('provider_events') or [])[-12:]
            details['footage_state'] = report.get('state', 'unknown')
        except (ValueError, OSError):
            pass
    voice_file = target / 'voice-report.json'
    if voice_file.is_file():
        try:
            voice = json.loads(voice_file.read_text(encoding='utf-8'))
            if voice.get('state') == 'failed':
                details['voice_attempts'] = voice.get('attempts', [])
        except (ValueError, OSError):
            pass
    return details


def _producer_revision():
    """A result is reusable only under the exact code revision that made it."""
    revision = (os.environ.get('GITHUB_SHA')
                or os.environ.get('PURFFLE_BUILD_SHA'))
    if revision:
        return revision.strip()
    try:
        result = subprocess.run(
            ['git', 'rev-parse', 'HEAD'], capture_output=True,
            text=True, check=True, timeout=3, cwd=ROOT)
        return result.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def resume_completed_job(index: int, raw: str, out: Path):
    """Reuse only a matching, previously validated video that still probes correctly."""
    if os.environ.get('PURFFLE_RESUME', '1') != '1':
        return None
    target = out / f'video_{index:02d}'
    report = target / 'report.json'
    if not report.is_file():
        return None
    try:
        prior = json.loads(report.read_text(encoding='utf-8'))
        if (prior.get('status') != 'ok' or prior.get('original_input') != raw
                or not prior.get('mp4')):
            return None
        revision = _producer_revision()
        # An old MP4 may have passed a now-fixed visual gate. Even if FFprobe
        # can decode it, don't silently publish it under newer quality rules.
        if not revision or prior.get('producer_commit') != revision:
            return None
        video = Path(prior['mp4'])
        if not video.is_file() or video.stat().st_size < 1024:
            return None
        if os.environ.get('PURFFLE_REQUIRE_COMPLETE_PACKAGE')=='1':
            required=(video.parent/'narration.txt',video.parent/'script.json',
                      video.parent/'captions.srt',target/'science-report.json',target/'footage-report.json',
                      target/'voice-report.json',target/'output-qa.json')
            if any(not p.is_file() or p.stat().st_size==0 for p in required):
                return None
        probe = subprocess.run(['ffprobe', '-v', 'error', '-show_streams',
                                '-show_format', '-of', 'json', str(video)],
                               capture_output=True, text=True, check=True, timeout=30)
        data = json.loads(probe.stdout)
        streams = data.get('streams', [])
        vid = next((s for s in streams if s.get('codec_type') == 'video'), None)
        audio = any(s.get('codec_type') == 'audio' for s in streams)
        w, h = (int(v) for v in os.environ.get('RESOLUTION', '720x1280').split('x'))
        if (not vid or not audio or (int(vid.get('width', 0)), int(vid.get('height', 0))) != (w, h)
                or float(data.get('format', {}).get('duration') or 0) <= 0):
            return None
        print(f'[VIDEO RESUMED] index={index} validated existing output={video}', flush=True)
        return prior
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return None


def _footage_ledger_path():
    path = Path(os.environ.get('FOOTAGE_USED_PATH', 'media_cache/used-media.json'))
    return path if path.is_absolute() else ROOT / path


def _restore_footage_ledger(path: Path, previous: bytes | None):
    """Undo partial scene reservations when a complete video fails QA."""
    if previous is None:
        path.unlink(missing_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + '.rollback')
        temp.write_bytes(previous)
        temp.replace(path)


def run_job(index: int, raw: str, out: Path, timeout: int = 9000 if os.getenv('PURFFLE_WRITER_TEAM')=='1' else 1500):
    target = out / f'video_{index:02d}'
    target.mkdir(parents=True, exist_ok=True)
    result = {'index': index, 'topic': raw, 'original_input': raw, 'status': 'failed',
              'mp4': None, 'producer_commit': _producer_revision()}
    started = time.monotonic()
    try:
        import resource
        child_before=resource.getrusage(resource.RUSAGE_CHILDREN)
    except ImportError:
        resource=None
        child_before=None
    log_path = target / 'purffle.log'
    ledger_path = _footage_ledger_path()
    ledger_before = ledger_path.read_bytes() if ledger_path.is_file() else None
    try:
        lang, topic = parse_topic(raw)
        result.update(language=lang, topic=topic)
        env = os.environ.copy()
        # A single production contract irrespective of obsolete flags.
        env.update(RESOLUTION='1080x1920',FPS='30',TTS_ENGINE='piper',
                   PURFFLE_SINGLE_SHORTS_PIPELINE='1',PURFFLE_MEDIA_FIRST='1',
                   PURFFLE_THEME_SCRIPT_FIRST='1',PURFFLE_COVERAGE_FIRST='1',
                   PURFFLE_STAGED_VISUAL_REVIEW='1',PURFFLE_STABLE_QUALITY='1',
                   PURFFLE_ANSWER_FIRST_RESEARCH='1',PURFFLE_EVIDENCE_ANCHORS='1',
                   PURFFLE_NO_ATTRIBUTION='1')
        result['resolution'] = env['RESOLUTION']
        reviewed_script=target/'reviewed-script.json'
        reviewed_script.unlink(missing_ok=True)
        env.update(PURFFLE_STRICT='1', LANGUAGE=lang, VIDEO_TOPIC=topic,
                   PURFFLE_REVIEWED_SCRIPT=str(reviewed_script.resolve()),
                   FOOTAGE_REPORT=str((target / 'footage-report.json').resolve()),
                   MEDIA_FIRST_REPORT=str((target / 'media-first-plan.json').resolve()),
                   MEDIA_FIRST_WORK_DIR=str((target / 'media-first-work').resolve()),
                   VOICE_REPORT=str((target / 'voice-report.json').resolve()),
                   SCIENCE_REPORT=str((target / 'science-report.json').resolve()),
                   RETENTION_REPORT=str((target / 'retention-report.json').resolve()),
                   JOB_RESULT=str((target / 'job-result.json').resolve()),
                   OUTPUT_DIR=str((target / 'render').resolve()),
                   PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT / 'scripts')]),
                   OMP_NUM_THREADS='2', MKL_NUM_THREADS='2', TOKENIZERS_PARALLELISM='false')
        # No stale result can turn an unsuccessful retry into success.
        Path(env['JOB_RESULT']).unlink(missing_ok=True)
        print(f'[VIDEO START] index={index} language={lang} topic={topic!r}', flush=True)
        with log_path.open('w', encoding='utf-8') as log:
            proc = subprocess.Popen([sys.executable, str(ROOT / 'scripts/render_job.py')],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
                                    cwd=ROOT, start_new_session=True)
            def relay():
                for line in proc.stdout:
                    for name in ('GROQ_API_KEY', 'GEMINI_API_KEY', 'NVIDIA_API_KEY', 'PIXABAY_API_KEY', 'PEXELS_API_KEY', 'COVERR_API_KEY', 'COVER2', 'NPS_API_KEY', 'VECTEEZY_API_KEY', 'EUROPEANA_API_KEY', 'GITHUB_TOKEN', 'GH_TOKEN', 'HF_TOKEN'):
                        secret = env.get(name, '')
                        if secret:
                            line = line.replace(secret, '[REDACTED]')
                    log.write(line)
                    log.flush()
                    print(line, end='', flush=True)
            reader = threading.Thread(target=relay, daemon=True)
            reader.start()
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                raise RuntimeError(f'Video timed out after {timeout}s; entire process group stopped')
            finally:
                reader.join(timeout=5)
        if proc.returncode:
            worker = failure_details(target)
            raise RuntimeError(worker.get('error') or f'Worker exited with status {proc.returncode}')
        job = json.loads(Path(env['JOB_RESULT']).read_text(encoding='utf-8'))
        if job.get('status') != 'ok' or not job.get('mp4') or not Path(job['mp4']).is_file():
            raise RuntimeError('Worker did not provide a validated successful MP4')
        result.update(job)
        result["editorial_review"]="pending_human_review"
        result["publication_ready"]=False
        # A missing Shorts title must never undo a successfully validated MP4.
        try:
            from youtube_metadata import attach_title_to_video
            attach_title_to_video(result)
        except (OSError, ValueError, TypeError) as title_exc:
            result["youtube_title_error"] = type(title_exc).__name__
    except Exception as exc:
        # Untrusted upstream provider exceptions can contain account org IDs,
        # full API error payloads and promotional billing links. Preserve
        # the decisive 429/TPD/TPM code while hiding account identifiers.
        import re
        safe_error = re.sub(r'org_[a-z0-9]+', '[ORG_REDACTED]',
                            str(exc), flags=re.I)
        safe_error = re.sub(
            r'https://console\.groq\.com/[^\s\\\'\"]+',
            '[BILLING_URL_REDACTED]', safe_error)
        result.update(status='failed', error=safe_error[:1400],
                      exception_type=type(exc).__name__, mp4=None)
        # Real footage only: never substitute an offline slideshow or second renderer.
        result.update(recovery_skipped="single_pipeline_quality_policy",
                      editorial_review="not_available",publication_ready=False)
    finally:
        if result['status'] != 'ok':
            # Do not replace a real film with a diagnostic PREVIEW clip.
            # The full-video emergency CI step retries if this renderer failed.
            # A preflight may have reserved real clips before scene 3 failed.
            # Never poison subsequent video attempts with failed-job reservations.
            _restore_footage_ledger(ledger_path, ledger_before)
            # Partial render work is not a publishable completed video.
            for partial in (target / 'render').rglob('*.mp4'):
                partial.unlink(missing_ok=True)
            for stale_title in (target / 'render').rglob('YouTube_Title.txt'):
                stale_title.unlink(missing_ok=True)
        # Accepted bytes are retained by the existing checkpoint. Delete
        # transient downloads only after the worker/process group has stopped.
        shutil.rmtree(ROOT / 'media_cache' / 'downloads', ignore_errors=True)
        if result['status'] != 'ok':
            checkpoint=target/'approved-narration'
            if all((checkpoint/name).is_file() and (checkpoint/name).stat().st_size>0
                   for name in ('narration.wav','narration.txt','report.json')):
                result['partial_narration']={
                    'state':'approved_narration_only','publication_ready':False,
                    'wav':'approved-narration/narration.wav',
                    'transcript':'approved-narration/narration.txt',
                    'report':'approved-narration/report.json'}
        result['seconds'] = round(time.monotonic() - started, 1)
        if child_before is not None:
            usage=resource.getrusage(resource.RUSAGE_CHILDREN)
            result["resources"]={"child_cpu_seconds":round(
                usage.ru_utime+usage.ru_stime-child_before.ru_utime-child_before.ru_stime,2),
                "largest_child_peak_rss_mib":round(usage.ru_maxrss/(1024 if sys.platform=="linux" else 1024**2),2),
                "scope":"waited children CPU; maximum single-child RSS, not concurrent process-tree memory"}
        result['log'] = str(log_path)
        write_json(target / 'report.json', result)
        if log_path.exists():
            lines = log_path.read_text(errors='replace').splitlines()
            if result['status'] != 'ok':
                details = failure_details(target)
                result['failure_details'] = details
                result['stage'] = details.get('stage', 'unknown')
                if details.get('phase'):
                    result['phase']=details['phase']
                result['failure_category'] = classify_failure(
                    result.get('error', ''),
                    chr(10).join(lines) + chr(10) +
                    chr(10).join(str(x.get('reason', '')) for x in details.get('latest_rejections', [])) +
                    chr(10).join(str(x.get('error', '')) for x in details.get('voice_attempts', [])),
                    details)
                write_json(target / 'report.json', result)
            # Every worker line was already relayed and persisted. Do not
            # print source/rejection logs and the final traceback twice.
        print(f"[VIDEO END] index={index} status={result['status']}", flush=True)
    return result



def write_consolidated_diagnostics(out: Path, results: list):
    """One shareable, redacted report for the entire batch, including failures."""
    lines = [
        "PURFFLE VIDEO STUDIO - CONSOLIDATED DIAGNOSTICS",
        "Generated by scripts/batch.py; no API keys or tokens included.",
        "Videos requested: " + str(len(results)),
        "Succeeded: " + str(sum(r.get('status') == 'ok' for r in results)),
        "Failed: " + str(sum(r.get('status') != 'ok' for r in results)),
        "",
    ]
    for result in results:
        index = result['index']
        target = out / f'video_{index:02d}'
        lines.extend([
            "=" * 68,
            f"VIDEO {index}: {result.get('status', 'unknown').upper()}",
            "Topic: " + str(result.get('topic', '')),
            "Language: " + str(result.get('language', 'unknown')),
            "Failure category: " + str(result.get('failure_category', 'none')),
            "Error: " + str(result.get('error', 'none')),
            "Output: " + str(result.get('mp4', 'none')),
            "Incomplete preview: " + str(result.get('preview_mp4', 'none')),
            "Preview type: " + str(result.get('preview_kind', 'none')),
        ])
        for name in ('footage-report.json', 'voice-report.json', 'job-result.json'):
            path = target / name
            if path.is_file():
                try:
                    report = json.loads(path.read_text(encoding='utf-8'))
                    lines.append(f"--- {name} ---")
                    lines.append(json.dumps(report, ensure_ascii=False, indent=2, default=str)[:60000])
                except (OSError, ValueError) as exc:
                    lines.append(f"{name}: unreadable ({type(exc).__name__})")
        log = target / 'purffle.log'
        if log.is_file():
            text = log.read_text(encoding='utf-8', errors='replace')
            interesting = ('error', 'failed', 'reject', 'timeout', 'deadline',
                           'source check', 'selected', 'b-roll', 'traceback',
                           'exception', 'video end', 'voice', 'footage')
            selected = [line for line in text.splitlines()
                        if any(term in line.lower() for term in interesting)]
            lines.append("--- Relevant production log (last 160 matching lines) ---")
            lines.extend(selected[-160:])
        lines.append("")
    # Reuse the existing atomic writer's secret-redaction policy.
    destination = ROOT / 'PURFFLE_DIAGNOSTICS.txt'
    content = "\n".join(lines) + "\n"
    for key in ('GROQ_API_KEY', 'GEMINI_API_KEY', 'NVIDIA_API_KEY', 'PIXABAY_API_KEY', 'PEXELS_API_KEY',
                'COVERR_API_KEY', 'COVER2', 'NPS_API_KEY', 'VECTEEZY_API_KEY', 'EUROPEANA_API_KEY', 'GITHUB_TOKEN',
                'GH_TOKEN', 'HF_TOKEN'):
        secret = os.environ.get(key, '')
        if secret:
            content = content.replace(secret, '[REDACTED]')
    tmp = destination.with_suffix('.tmp')
    tmp.write_text(content, encoding='utf-8')
    tmp.replace(destination)
    details = []
    for result in results:
        target = out / f"video_{result['index']:02d}"
        summary = {'result': result}
        for name, field in (('footage-report.json', 'footage'),
                            ('voice-report.json', 'voice'),
                            ('job-result.json', 'worker')):
            path = target / name
            if path.is_file():
                try:
                    summary[field] = json.loads(path.read_text(encoding='utf-8'))
                except (OSError, ValueError):
                    summary[field] = {'error': 'unreadable'}
        details.append(summary)
    write_json(ROOT / 'PURFFLE_DIAGNOSTICS.json', {
        'schema_version': 1,
        'summary': {'requested': len(results),
                    'succeeded': sum(r.get('status') == 'ok' for r in results),
                    'failed': sum(r.get('status') != 'ok' for r in results)},
        'videos': details,
    })
    print(f'[DIAGNOSTICS] {destination} ({destination.stat().st_size} bytes)', flush=True)


# One controller owns inter-attempt recovery. The worker continues to own
# source, editorial, voice, footage and final-media acceptance decisions.
# The writer competition has a larger bounded budget; keep the original
# budget for all other profiles and never repeat an exhausted mode.
MAX_WORKER_SECONDS=9600 if os.getenv('PURFFLE_WRITER_TEAM')=='1' else 2700
RECOVERY_BUDGETS={"text_stage":900,"approved_stages":600}

def _recoverable_job(result):
    return (bool(os.getenv("PURFFLE_STAGE_CHECKPOINT_DIR")) and
            result.get("status")!="ok" and
            result.get("producer_commit")==_producer_revision())

def _has_reviewed_story(result,target):
    from production_checkpoint import read
    approved=read(target/"reviewed-script.json") or {}
    return (approved.get("reviewed") is True and approved.get("topic")==result.get("topic")
            and approved.get("language")==result.get("language"))

def _approved_failure(result):
    error=str(result.get("error","")).lower()
    stage=result.get("stage")
    # Explicit content/rights rejection is not a request for a lower gate.
    if "checkpoint_recovery_unavailable" in error:
        return False
    return (any(marker in error for marker in (
        "coverage_insufficient","theme_montage_insufficient_verified_seconds",
        "final_visual_subject_conflict","opening_quality_unverified",
        "locked male narrator unavailable","video timed out after",
        "output_package_missing_required_file","coverage_actual_voice_too_long",
        "coverage_story_unfit","coverage_voice_mismatch"))
        or stage in {"verified_picture_preflight","final_opening_qa","final_visual_qa",
                      "production","output_validation","output_package","full_timeline_qa"})

def _text_failure(result):
    if result.get("stage") not in {"coverage_first_story","science_sources"}:
        return False
    error=str(result.get("error","")).lower()
    if os.getenv("PURFFLE_ONE_PASS_SHORTS")=="1" and "science_sources_unavailable:" in error:
        return True
    if any(x in error for x in ("science_review_unavailable","editorial_quality_unavailable",
                                "all configured text models unavailable","all llm providers failed")):
        return True
    # A timeout killed the worker before its normal exception report.
    # Only the recorded text/research boundary justifies a text rescue.
    return ("video timed out after" in error and
            result.get("phase") in {"research","story","editorial_review"})

def should_retry_approved_stages(result,target):
    """Compatibility entry point; a matching reviewed story is mandatory."""
    return (_recoverable_job(result) and float(result.get("seconds") or 0)<(MAX_WORKER_SECONDS-300 if os.getenv("PURFFLE_ONE_PASS_SHORTS")=="1" else 1800)
            and _has_reviewed_story(result,target) and _approved_failure(result))

def should_retry_text_stage(result):
    return (_recoverable_job(result) and float(result.get("seconds") or 0)<(MAX_WORKER_SECONDS-300 if os.getenv("PURFFLE_ONE_PASS_SHORTS")=="1" else 1500)
            and _text_failure(result))

def recovery_decision(result,target,used=(),elapsed=None):
    """Select the missing stage from measured results, not incidental logs.
    A later *different* failure may be recovered once. No model vote shopping,
    second renderer, reduced requirements or unlimited retry loop.
    """
    if result.get("status")=="ok":
        return {"action":"complete","reason":"validated_worker_output"}
    if not _recoverable_job(result):
        return {"action":"stop","reason":"checkpoint_or_revision_unavailable"}
    spent=float(result.get("seconds") or 0) if elapsed is None else float(elapsed)
    remaining=MAX_WORKER_SECONDS-spent
    if remaining<300:
        return {"action":"stop","reason":"worker_budget_exhausted"}
    # If the script was approved, a visual/voice/render failure must not
    # trigger another writer. A genuine text outage is a different case.
    modes=[]
    if _has_reviewed_story(result,target) and _approved_failure(result):
        modes.append("approved_stages")
    if _text_failure(result):
        modes.append("text_stage")
    for mode in modes:
        if mode in used:
            continue
        if not used and not (should_retry_approved_stages(result,target) if mode=="approved_stages"
                            else should_retry_text_stage(result)):
            continue
        budget=({"text_stage":1800,"approved_stages":1200}[mode] if os.getenv("PURFFLE_ONE_PASS_SHORTS")=="1" else RECOVERY_BUDGETS[mode])
        return {"action":"retry","mode":mode,"timeout":int(min(budget,remaining)),
                "reason":str(result.get("stage","unknown")),
                "preserve":"approved_story_voice_clips" if mode=="approved_stages"
                else "retrieved_sources_pending_story_verified_clips"}
    return {"action":"stop","reason":"recovery_mode_exhausted" if modes else "no_safe_recovery"}

def retry_approved_stages(index,raw,out,result):
    target=out/f"video_{index:02d}"
    used=[]
    history=[]
    elapsed=float(result.get("seconds") or 0)
    first=result
    decision=recovery_decision(result,target)
    while decision["action"]=="retry":
        mode=decision["mode"]
        attempt=len(used)+1
        used.append(mode)
        # Preserve evidence from every failure, not just the first one.
        prefix="first-attempt" if attempt==1 else f"recovery-attempt-{attempt-1}"
        write_json(target/(prefix+"-report.json"),result)
        log=target/"purffle.log"
        if log.is_file():
            shutil.copy2(log,target/(prefix+".log"))
        prior=target/"reviewed-script.json"
        backup=prior.read_bytes() if prior.is_file() else None
        flag="PURFFLE_TEXT_RECOVERY" if mode=="text_stage" else "PURFFLE_CHECKPOINT_ONLY_RETRY"
        old=os.environ.get(flag)
        os.environ[flag]="1"
        print(f"[PRODUCTION MANAGER] video={index} mode={mode} seconds={decision['timeout']} preserve={decision['preserve']}",flush=True)
        try:
            retry=run_job(index,raw,out,timeout=decision["timeout"])
        finally:
            if old is None:
                os.environ.pop(flag,None)
            else:
                os.environ[flag]=old
            if backup is not None and not prior.is_file():
                prior.write_bytes(backup)
        seconds=float(retry.get("seconds") or 0)
        history.append({**decision,"outcome":retry.get("status"),"seconds":seconds,
                        "next_stage":retry.get("stage"),"next_error":retry.get("error")})
        elapsed+=seconds
        if result.get("resources") and retry.get("resources"):
            before,after=result["resources"],retry["resources"]
            after["child_cpu_seconds"]=round(before["child_cpu_seconds"]+after["child_cpu_seconds"],2)
            after["largest_child_peak_rss_mib"]=max(before["largest_child_peak_rss_mib"],after["largest_child_peak_rss_mib"])
        retry["seconds"]=round(elapsed,1)
        result=retry
        decision=recovery_decision(result,target,used,elapsed)
    if history:
        result["stage_recovery"]={"attempted":True,"mode":used[0],"first_error":first.get("error"),
            "first_seconds":first.get("seconds"),"retry_seconds":round(sum(x["seconds"] for x in history),1)}
    result["production_manager"]={"decisions":history,"final_decision":decision,
                                  "worker_seconds":round(elapsed,1),"max_worker_seconds":MAX_WORKER_SECONDS}
    write_json(target/"report.json",result)
    return result

def main():
    out = ROOT / 'finished'
    out.mkdir(exist_ok=True)
    results = []
    for index in range(1, 11):
        raw = os.environ.get(f'INPUT_{index}', '').strip()
        if not raw:
            continue
        result = resume_completed_job(index, raw, out) or run_job(index, raw, out)
        result = retry_approved_stages(index,raw,out,result)
        # Existing successfully rendered MP4s may predate this new upload file.
        if result.get('status') == 'ok' and not result.get('youtube_title'):
            try:
                from youtube_metadata import attach_title_to_video
                attach_title_to_video(result)
                write_json(out / f"video_{index:02d}" / 'report.json', result)
            except (OSError, ValueError, TypeError) as title_exc:
                result["youtube_title_error"] = type(title_exc).__name__
        results.append(result)
        write_json(ROOT / 'batch-results.json', results)
        write_consolidated_diagnostics(out, results)
        from youtube_metadata import write_batch_titles
        write_batch_titles(ROOT, results)
    if not results:
        write_json(ROOT / 'batch-results.json', [])
        print('No video topics supplied', flush=True)
    ok = sum(r['status'] == 'ok' for r in results)
    print(f'[BATCH RESULT] succeeded={ok} failed={len(results)-ok}', flush=True)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as f:
            f.write(f'## Purffle V2\n\n{ok}/{len(results)} videos succeeded.\n\n')
            for r in results:
                f.write(f"- Video {r['index']}: **{r['status']}** — {r.get('error', r.get('mp4', ''))}\n")
                if r.get('preview_mp4'):
                    f.write("  - PLAYABLE INCOMPLETE PREVIEW: "
                            "`PREVIEW_INCOMPLETE.mp4` in the downloadable artifact ZIP. "
                            "Not a verified completed video.\n")
    return 0 if results and ok == len(results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
