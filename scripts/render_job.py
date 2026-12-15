"""One isolated, free-provider-only upstream production job with exact output validation."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import replace
from pathlib import Path

from batch import write_json,publish_progress


def validate_result(video: Path, metadata: dict, captions: Path, footage_report: Path, voice_report: Path | None = None):
    from media_validation import QualityValidator
    info = QualityValidator().validate(video)
    from retention_storyboard import validate_short_duration
    validate_short_duration(info['duration'])
    expected = tuple(int(v) for v in os.environ.get('RESOLUTION', '720x1280').lower().split('x'))
    if len(expected) != 2 or min(expected) < 720:
        raise RuntimeError('RESOLUTION must specify width x height, minimum dimension 720')
    if (info['width'], info['height']) != expected:
        raise RuntimeError(f'Output resolution mismatch: expected {expected}, got {(info["width"], info["height"])}')
    if info.get('has_audio') is False:
        raise RuntimeError('MP4 has no narration audio stream')
    if 'has_audio' not in info:
        # Compatibility with older probe callers; production already knows.
        import subprocess
        data = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(video)],
                                        capture_output=True, text=True, check=True, timeout=30).stdout)
        if not any(x.get('codec_type') == 'audio' for x in data.get('streams', [])):
            raise RuntimeError('MP4 has no narration audio stream')
    voice = str(metadata.get('voice', ''))
    language = str(metadata.get('language') or os.environ.get('LANGUAGE', 'en'))
    expected_voice = {'en': 'en_US-joe-medium', 'de': 'de_DE-thorsten-medium'}.get(language)
    if expected_voice is None or voice != 'piper:' + expected_voice:
        raise RuntimeError('Narrator identity mismatch: fixed Piper Joe/Thorsten required')
    if metadata.get('timing') != 'aligned':
        raise RuntimeError('Narration lacks native sample alignment')
    if voice.startswith('piper:'):
        if voice_report is None or not voice_report.is_file():
            raise RuntimeError('Local voice alignment/license report missing')
        proof = json.loads(voice_report.read_text(encoding='utf-8'))
        provenance = proof.get('provenance', {})
        approved = {'en_US-joe-medium': 'CC0', 'de_DE-thorsten-medium': 'CC0-1.0'}
        model = voice.partition(':')[2]
        from local_voice import provenance as expected_provenance
        lang = language
        expected = expected_provenance(lang)
        if (model not in approved or proof.get('state') != 'ready' or proof.get('engine') != 'piper'
                or proof.get('voice') != model or proof.get('timing') != 'aligned'
                or provenance.get('alignment') != 'native_phoneme_samples'
                or provenance.get('model') != model
                or provenance.get('license', {}).get('id') != approved[model]
                or any(provenance.get(k) != expected[k] for k in ('model_sha256', 'model_revision', 'model_url'))
                or provenance.get('license', {}).get('url') != expected['license']['url']):
            raise RuntimeError('Local voice alignment/license provenance invalid')
    if not captions.is_file() or '-->' not in captions.read_text(encoding='utf-8'):
        raise RuntimeError('Synchronized captions missing')
    report = json.loads(footage_report.read_text(encoding='utf-8'))
    scenes = report.get('scenes') or []
    if (not scenes or any(scene.get('status') != 'selected' for scene in scenes)
            or [scene.get('index') for scene in scenes] != list(range(1, len(scenes) + 1))):
        raise RuntimeError('Not every scene has verified moving footage: final scene reports are missing or inconsistent')
    if any(not scene.get('source') or not scene.get('sha256')
           or not scene.get('match') or not scene.get('license') for scene in scenes):
        raise RuntimeError('Footage provenance or frame verification missing in scene report')
    # The proof must survive beyond candidate selection: for v4, every MP4
    # scene must retain a reviewed spoken-scene contract AND a passed actual
    # portrait multi-timestamp CLIP event check. Never mark a playable MP4
    # "successful" merely because generic topic stock was downloaded.
    if report.get('strategy') == 'v4_evidence_first_director_verified_before_voice':
        if any(
            not scene.get('director_contract')
            or scene.get('match', {}).get('director_check', {}).get('verified') is not True
            for scene in scenes
        ):
            raise RuntimeError(
                'visual_director_unverified: at least one narrated scene '
                'lacks an independently checked real-video action match')
        if [scene.get('director_contract', {}).get('index') for scene in scenes] != list(
                range(1, len(scenes) + 1)):
            raise RuntimeError(
                'visual_director_sequence_mismatch: spoken scene and verified clip order differ')
    if report.get('strategy') in ('hybrid_visual_first', 'theme_script_first', 'theme_montage'):
        if any(not row.get('match', {}).get('crop_subject_proof', {}).get('verified')
               or not row.get('match', {}).get('editorial_rank') for row in scenes):
            raise RuntimeError('hybrid_visual_first_missing_actual_crop_proof')
    if report.get("strategy") == "theme_montage":
        track = report.get("visual_timeline") or []
        if len(track) != len(scenes) or any(
                row.get("index") != i+1 or float(row.get("duration",0)) <= 0
                or float(row.get("duration",0)) > float(scenes[i].get("verified_seconds",0)) + .002
                or abs(float(row.get("start",-1)) - (float(track[i-1]["end"]) if i else 0)) > .003
                for i,row in enumerate(track)):
            raise RuntimeError("theme_montage_unverified_timeline")
        if abs(float(track[-1]["end"]) - float(info["duration"])) > .5:
            raise RuntimeError("theme_montage_duration_mismatch")
    if report.get("format")=="wildlife_countdown":
        from countdown import validate_final_timeline
        validate_final_timeline(report)
    # Exactly the same bound is checked during candidate selection and
    # FFmpeg segment preparation. Scene reports retain the measured resize.
    from media_validation import portrait_crop_allowed
    if any(not portrait_crop_allowed(
            scene.get('quality', {}).get('portrait_crop_scale', float('inf')))
            for scene in scenes):
        raise RuntimeError('insufficient_native_resolution: portrait crop upscale exceeds quality limit')
    if len({scene['sha256'] for scene in scenes}) != len(scenes):
        raise RuntimeError('Duplicate footage repeated across scenes')
    return info, report


def black_interval_clip_hashes(report,error):
    import ast
    if not error.startswith("output_qa_black_or_empty_scene:"):
        return set()
    try:
        intervals=ast.literal_eval(error.split(":",1)[1].strip())
        indices={row["index"] for row in report.get("visual_timeline",[])
                 if any(float(row["start"])<float(end) and float(row["end"])>float(start)
                        for start,end in intervals if float(end)>float(start))}
        return {row["sha256"] for row in report.get("scenes",[]) if row.get("index") in indices}
    except (ValueError,TypeError,KeyError,SyntaxError):
        return set()


def main(*, script_only=False):
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    target = Path(os.environ['JOB_RESULT'])
    result = {'status': 'failed', 'mp4': None}
    stage = 'setup'
    recovery_context={}
    def enter(next_stage):
        nonlocal stage
        stage=next_stage
        publish_progress(stage)
    enter(stage)
    try:
        # The real Piper model, license and word alignment are validated
        # at synthesis and final acceptance, not by the retired voice stub.
        if os.environ.get('LANGUAGE') not in ('en','de'):
            raise RuntimeError('Only EN/DE production is supported')
        enter('setup')
        from studio_runtime import install
        install()
        from purffle_shorts.config import Settings
        from purffle_shorts.pipeline import Studio
        groq_ready = bool(os.environ.get('GROQ_API_KEY'))
        gemini_ready = bool(os.environ.get('GEMINI_API_KEY'))
        from local_llm import enabled as local_enabled, MODEL as local_model
        local_ready=local_enabled()
        if not (groq_ready or gemini_ready or local_ready):
            raise RuntimeError('No configured text provider')
        # Existing approved narrator, scientific source screening and actual
        # video quality checks remain unchanged. This selects TEXT only.
        # Gemini 3.1 Flash-Lite has a higher request allowance on the
        # user's configured free project. Reserve Groq as a live secondary.
        # The pinned upstream retries the same JSON schema with the fallback.
        main_llm = 'gemini' if gemini_ready else ('groq' if groq_ready else 'purffle-local')
        selected_model = ('gemini-3.1-flash-lite' if gemini_ready
                          else 'openai/gpt-oss-20b' if groq_ready else local_model)
        fallbacks = ['groq'] if gemini_ready and groq_ready else []
        if local_ready and main_llm!='purffle-local':
            fallbacks.append('purffle-local')
        from cloud_model_router import enabled as router_enabled, model_order
        if router_enabled():
            main_llm='purffle-router'
            selected_model=model_order(os.environ)[0][1]
            fallbacks=[]
            print("[SHORTS LLM] Shared ordered cloud/local model router",flush=True)
        else:
            print(f"[SHORTS LLM] primary={main_llm} fallback={fallbacks}",flush=True)
        s = replace(Settings.from_env(), language=os.environ['LANGUAGE'],
                    llm_provider=main_llm, llm_model=selected_model,
                    llm_fallbacks=fallbacks,
                    openai_api_key='', llm_api_key='',
                    tts_engine='piper', offline=False, script_review='off', seo_keywords=False,
                    resolution=tuple(int(v) for v in os.environ.get('RESOLUTION', '720x1280').lower().split('x')), fps=30, max_shot_seconds=0, transition='none',
                    background_video='', music_volume=0, sound_effects=False,
                    caption_emoji=False, color_grade='none', ken_burns=False, progress_bar=False,
                    end_cta='', watermark='none', hook_overlay=False,  # Keep title area blank in every Short; preserve word captions.
                    upload=False, also_languages=[], localize_metadata=[], notify_webhook='',
                    workers=1, crf=18, preset='medium', target_seconds=24)  # Bootstrap only; topic-adaptive duration set after footage/evidence
        from short_caption_style import lock_settings
        s=lock_settings(s)
        enter('production')
        studio = Studio(s)
        topic=os.environ['VIDEO_TOPIC']
        if os.getenv("PURFFLE_PARALLEL_STAGE"):
            from parallel_stages import execute
            result.update(execute(studio,s,topic))
            return 0
        from coverage_first import prepare_inputs,draft_for_coverage,CoverageInputError,use_prepared_voice
        from theme_story import draft_theme_story
        from simple_story import draft_story
        from science_sources import discover_answer_evidence,write_source_failure
        enter('science_sources')
        try:
            if script_only:
                # The editorial audit uses the same source-to-story writer
                # and combined editor without any footage download.
                evidence,search_plan=discover_answer_evidence(topic,s.language,studio.llm,
                    search_plan=(topic,()) if s.language=="en" else None,screen=False)
                _,screenplay,_,_,_=draft_theme_story(studio,s,topic,evidence,
                    script_only=True,draft_writer=draft_story,audience_first=True,search_plan=search_plan)
                result.update(status='script_review_passed',mp4=None,publication_ready=False,
                              stage='editorial_preflight',narration=[str(x.narration) for x in screenplay.scenes])
                return 0
            enter('coverage_first_story')
            from countdown import is_countdown,prepare_countdown
            if is_countdown(topic):
                palette,screenplay,pick,writer,evidence,prepared_voice=prepare_countdown(studio,s,topic,target.parent)
            else:
                palette,screenplay,pick,writer,evidence,prepared_voice=prepare_inputs(
                    studio,s,topic,story_callback=lambda evidence,plan,get_palette,checkpoint_context:draft_for_coverage(
                        studio,s,topic,evidence,plan,get_palette,target.parent,checkpoint_context=checkpoint_context,recovery_context=recovery_context))
        except RuntimeError as source_error:
            if isinstance(source_error,CoverageInputError):
                stage='verified_picture_preflight'
                from delivery_recovery import enabled as recovery_enabled,render as recover_delivery
                from v9_quality import retention_enabled
                if recovery_enabled() and not retention_enabled() and recovery_context.get('speech') is not None and not script_only and not os.getenv('PURFFLE_PARALLEL_STAGE'):
                    enter('delivery_recovery')
                    result.update(recover_delivery(recovery_context,s,topic,target,str(source_error)))
                    return 0
            elif str(source_error).startswith('science_sources_unavailable:'):
                write_source_failure(str(source_error),os.environ.get('SCIENCE_REPORT','science-report.json'))
            raise
        if os.getenv('PURFFLE_WRITER_TEAM')=='1':
            from local_llm import release_instance
            release_instance()
        # Actual Piper timing and independently verified picture coverage
        # are authoritative. No alternate renderer or estimated voice fit.
        from media_first import validate_narration_timing
        validate_narration_timing(palette,screenplay,s.language)
        if prepared_voice is None:
            raise RuntimeError('coverage_voice_mismatch: missing measured Piper narration')
        planned_seconds=max(1,round(prepared_voice.total))
        palette.planned_seconds=planned_seconds
        s=replace(s,target_seconds=planned_seconds)
        studio.s = s
        studio.clock.scale=max(.25,planned_seconds/40)
        from retention_storyboard import audit_storyboard,save_storyboard_report
        storyboard_audit=audit_storyboard(topic,screenplay,s.language,
            planned_seconds=planned_seconds,editorial_reviewed_path=True)
        save_storyboard_report(os.environ.get('RETENTION_REPORT',
            str(target.with_name('retention-report.json'))),storyboard_audit)
        logging.info('Approved narration: %d speech blocks; %d verified clips, measured=%ds',
                     len(screenplay.scenes),len(palette.items),planned_seconds)
        v9_retry=os.getenv("PURFFLE_V9_PILOT")=="1" and not getattr(palette,"countdown_groups",None)
        try:
            max_render_attempts=3 if v9_retry else 1
            for attempt in range(max_render_attempts):
                enter('production')
                from theme_montage import use_independent_montage
                media_map=palette.media_map
                with use_independent_montage(palette,media_map),use_prepared_voice(studio,prepared_voice,keep=v9_retry):
                    made = studio.produce(screenplay,pick,writer,upload=False,
                                          media_map=media_map,credits=palette.credits)
                if not made.ok or not made.video:
                    raise RuntimeError(made.error or made.status or 'Upstream production failed')
                video = Path(made.video)
                folder = video.parent
                metadata = json.loads((folder / 'metadata.json').read_text(encoding='utf-8'))
                voice_report = Path(os.environ['VOICE_REPORT'])
                enter('output_validation')
                info, footage = validate_result(video, metadata, folder / 'captions.srt', Path(os.environ['FOOTAGE_REPORT']), voice_report)
                if footage.get("strategy")!="theme_montage":
                    raise RuntimeError("Unexpected non-production footage strategy")
                enter('final_opening_qa')
                if footage.get('opening_review',{}).get('state')!='selected':
                    raise RuntimeError('opening_quality_unverified: real opening selection proof missing')
                from shorts_final_qa import audit_rendered_opening
                final_opening=audit_rendered_opening(video)
                save_storyboard_report(os.environ.get('RETENTION_REPORT',
                    str(target.with_name('retention-report.json'))),
                    {**storyboard_audit,'final_opening_qa':final_opening,
                     'verified_source_opening':footage['opening_review']},
                    duration_seconds=info['duration'])
                enter("final_visual_qa")
                from staged_visual_review import audit_rendered
                final_visual=audit_rendered(video,footage.get("visual_topic",topic),footage)
                write_json(target.with_name("final-visual-review.json"),final_visual)
                if final_visual["state"]!="rejected":
                    break
                indices=[x.get("index") for x in final_visual.get("shots",[]) if x.get("state")=="rejected"]
                if (v9_retry and attempt+1<max_render_attempts and indices and callable(palette.replace_rejected)):
                    write_json(target.with_name(f"failed-final-visual-review-{attempt+1}.json"),final_visual)
                    print("[V98 VISUAL REPAIR]",attempt+1,"rejected",[(x.get("index"),x.get("reason"),(x.get("primary") or {}).get("state")) for x in final_visual.get("shots",[]) if x.get("state")=="rejected"],"; preserving narration",flush=True)
                    video.unlink(missing_ok=True)
                    if palette.replace_rejected(indices,prepared_voice.total):
                        continue
                raise RuntimeError("final_visual_subject_conflict: rendered clip failed independent visual review")
        finally:
            if v9_retry:
                import shutil
                shutil.rmtree(prepared_voice.directory,ignore_errors=True)
        enter('full_timeline_qa')
        from v9_quality import retention_enabled,validate_retention_output
        retention_proof=validate_retention_output(info['duration'],footage) if retention_enabled() else None
        from output_qa import validate_timeline
        from purffle_shorts.pipeline import END_PAD
        voice_data = json.loads(voice_report.read_text(encoding='utf8'))
        script_data = json.loads((folder / 'script.json').read_text(encoding='utf8'))
        expected_text = ' '.join(scene['narration'] for scene in script_data['scenes'])
        full_qa = validate_timeline(video, folder / 'captions.srt',
            expected_size=(s.width, s.height),
            expected_duration=prepared_voice.total,
            expected_text=expected_text,verified_probe=info,expected_codecs=('h264','aac'))
        # Narration-only Shorts policy: never mix background music, sound
        # effects or a procedural audio bed into the validated dry output.
        soundtrack = {"state": "disabled", "dry_voice_preserved": True,
                      "policy": "narration_only"}
        full_qa['soundtrack'] = soundtrack
        if retention_proof is not None:
            full_qa['retention_delivery_profile']=retention_proof
        full_qa['measured_narration_seconds']=float(voice_data['duration'])
        full_qa['end_pad_seconds']=prepared_voice.end_pad
        # Technical success is not a fabricated editorial success.
        try:
            editorial=json.loads(target.with_name("editorial-quality-report.json").read_text(encoding="utf-8"))
            chosen=next((x for x in reversed(editorial.get("attempts",[]))
                         if x.get("attempt")==editorial.get("selected_attempt")), {})
            if retention_enabled():
                style=editorial.get("style_advisory",{})
                chosen={**chosen,"scores":style.get("scores",{}),"weighted_score":style.get("weighted_score"),"editorial_target_met":__import__("autonomous_editorial").quality_target_met(style)}
        except (OSError,ValueError,TypeError):
            chosen={}
        if footage.get("format")=="wildlife_countdown":
            result["content_format"]="wildlife_countdown"
            result["countdown_entries"]=footage.get("countdown_entries",[])
        result["audience_quality"]={"scores":chosen.get("scores",{}),
            "target_met":chosen.get("editorial_target_met") is True,
            "weighted_score":chosen.get("weighted_score"),
            "priority_10_of_10_model_goal_met":all(chosen.get("scores",{}).get(k)==10 for k in
                ("hook","curiosity","natural_spoken_language","memorable_payoff")),
            "duration_revision_quality_regression":chosen.get("duration_revision_quality_regression") is True,
            "actual_output_quality_review":"pending_external_review",
            "priority_dimensions":{k:chosen.get("scores",{}).get(k) for k in
                ("hook","curiosity","natural_spoken_language","memorable_payoff")},
            "scope":"model assessment; not measured audience retention or human approval"}
        write_json(target.with_name('output-qa.json'), full_qa)
        enter('output_package')
        transcript=folder/'narration.txt'
        transcript.write_text(expected_text+'\n',encoding='utf-8')
        required_files=[video,transcript,folder/'script.json',folder/'captions.srt',
                        Path(os.environ['FOOTAGE_REPORT']),Path(os.environ['SCIENCE_REPORT']),
                        voice_report,target.with_name('output-qa.json')]
        if any(not p.is_file() or p.stat().st_size==0 for p in required_files):
            raise RuntimeError('output_package_missing_required_file')
        result.update(status='ok', stage='complete', mp4=str(video), output_probe=info,
                      transcript=str(transcript), script=str(folder/'script.json'),
                      footage_report=os.environ['FOOTAGE_REPORT'],
                      metadata=str(folder / 'metadata.json'), captions=str(folder / 'captions.srt'),
                      voice=metadata['voice'], caption_timing=metadata['timing'],
                      voice_report=str(voice_report),
                      retention_report=os.environ.get(
                          'RETENTION_REPORT', str(target.with_name('retention-report.json'))),
                      science_report=os.environ.get('SCIENCE_REPORT', 'science-report.json'),
                      science_screening=evidence.method,
                      soundtrack=soundtrack, test_result='validated_output', sources=sorted({x['source'] for x in footage['scenes']}))
        if evidence.method in ('source_linked_editor_preview','autonomous_source_preview'):
            result.update(publication_ready=False,editorial_review='not_completed',review_preview=True)
        import shutil
        shutil.rmtree(target.parent/'approved-narration',ignore_errors=True)
    except Exception as exc:
        # A failed final picture check must not be trusted on a later resume.
        # Keep the independent story/voice and all unaffected verified shots.
        if (stage in ("final_opening_qa","final_visual_qa") or
                (stage=="full_timeline_qa" and str(exc).startswith("output_qa_black_or_empty_scene:"))):
            try:
                from production_checkpoint import production_store,invalidate_clips
                store=production_store(os.environ["VIDEO_TOPIC"],s)
                report=json.loads(Path(os.environ["FOOTAGE_REPORT"]).read_text())
                rows=report.get("scenes",[])
                rejected=set()
                if stage=="final_opening_qa" and rows:
                    rejected={rows[0].get("sha256")}
                elif stage=="full_timeline_qa":
                    # Map the observed black output interval to only the
                    # overlapping source clips. Keep the rest of the pool.
                    rejected=black_interval_clip_hashes(report,str(exc))
                else:
                    audit=json.loads(target.with_name("final-visual-review.json").read_text())
                    indices={x.get("index") for x in audit.get("shots",[]) if x.get("state")=="rejected"}
                    rejected={x.get("sha256") for x in rows if x.get("index") in indices}
                    if not rejected:
                        rejected={x.get("sha256") for x in rows}
                if report.get("format")=="wildlife_countdown":
                    for question in {x.get("countdown_subject_topic") for x in rows if x.get("sha256") in rejected}:
                        if question:
                            entry_store=production_store(os.environ["VIDEO_TOPIC"]+" | "+question,s)
                            invalidate_clips(entry_store,question,rejected)
                else:
                    invalidate_clips(store,report.get("visual_topic",os.environ["VIDEO_TOPIC"]),rejected)
            except (OSError,ValueError,TypeError,KeyError,AttributeError,UnboundLocalError):
                pass
        logging.exception('Video production failed')
        result.update(error=str(exc), exception_type=type(exc).__name__, stage=stage)
    finally:
        write_json(target, result)
    return 0 if result['status'] == 'ok' else 1


if __name__ == '__main__':
    raise SystemExit(main())
