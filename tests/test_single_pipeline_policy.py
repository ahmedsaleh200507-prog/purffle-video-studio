"""Regression for the strict production policy and bounded source replay."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import pytest
import batch


def test_single_pipeline_failure_does_not_call_legacy_recovery(tmp_path,monkeypatch):
    monkeypatch.setenv("PURFFLE_SINGLE_SHORTS_PIPELINE","1")
    monkeypatch.setenv("FOOTAGE_USED_PATH",str(tmp_path/"used.json"))
    # Fail before provider calls or rendering.
    monkeypatch.setattr(batch,"parse_topic",lambda raw: (_ for _ in ()).throw(ValueError("test_failure")))
    result=batch.run_job(1,"en|test",tmp_path)
    assert result["status"]=="failed"
    assert result["mp4"] is None
    assert result["publication_ready"] is False
    assert result["recovery_skipped"]=="single_pipeline_quality_policy"


def test_production_default_disables_second_recovery():
    workflow=Path(".github/workflows/videos.yml").read_text()
    assert "PURFFLE_SINGLE_SHORTS_PIPELINE: '1'" in workflow
    assert "scripts/emergency_result.py" not in workflow
    assert "Restore larger Qwen model cache" not in workflow
    assert "Save larger Qwen files" not in workflow
    assert "PURFFLE_LOCAL_ONLY: '1'" in workflow
    assert "PURFFLE_LOCAL_QUALITY: '1'" in workflow
    assert "PURFFLE_LOCAL_PROFILE: 'ranked'" in workflow
    assert "GROQ_API_KEY: ''" in workflow
    assert "GEMINI_API_KEY: ''" in workflow
    assert "NVIDIA_API_KEY: ''" in workflow
    assert "scripts/provider_health.py" not in workflow
    assert "scripts/check_model.py" not in workflow
    assert "scripts/improve_upstream.py" not in workflow
    assert "human editorial approval not measured" in workflow


def test_subject_mismatch_has_correct_diagnostic_category():
    assert batch._rejection_category("hybrid_subject_contradiction: explicit alternative")=="semantic_mismatch"


def test_shorts_render_path_keeps_narration_only():
    source=Path("scripts/render_job.py").read_text()
    assert "mix_soundtrack(" not in source
    assert '"policy": "narration_only"' in source
    assert "music_volume=0, sound_effects=False" in source


def test_shorts_disable_yellow_progress_bar():
    import ast
    source=ast.parse(Path("scripts/render_job.py").read_text())
    settings_calls=[node for node in ast.walk(source) if isinstance(node,ast.Call)
                    and isinstance(node.func,ast.Name) and node.func.id=="replace"
                    and any(kw.arg=="tts_engine" for kw in node.keywords)]
    assert len(settings_calls)==1
    progress=[kw.value for kw in settings_calls[0].keywords if kw.arg=="progress_bar"]
    assert len(progress)==1 and isinstance(progress[0],ast.Constant) and progress[0].value is False
