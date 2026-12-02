import json
from pathlib import Path
from unittest.mock import patch

import pytest
import batch


def test_language_and_raw_topic():
    assert batch.parse_topic('de|Warum ist der Himmel blau?') == ('de', 'Warum ist der Himmel blau?')
    assert batch.parse_topic('en|A | B') == ('en', 'A | B')
    assert batch.parse_topic('de Thema') == ('de', 'Thema')
    assert batch.parse_topic('hello') == ('en', 'hello')
    assert batch.parse_topic('Kennst du das? Du gehst in die Küche und plötzlich weißt du nicht mehr, warum du dort bist.') [0] == 'de'
    assert batch.parse_topic('The answer is A | B') == ('en', 'The answer is A | B')
    assert batch.parse_topic('de|Warum? | Wieso?') == ('de', 'Warum? | Wieso?')
    with pytest.raises(ValueError):
        batch.parse_topic('fr|bonjour')
    with pytest.raises(ValueError):
        batch.parse_topic('en| ')


def test_nonzero_worker_never_success_even_when_partial_mp4_exists(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, 'ROOT', tmp_path)
    target = tmp_path / 'video_01'
    target.mkdir()
    (target / 'partial.mp4').write_bytes(b'partial output')
    (target / 'job-result.json').write_text(json.dumps({'status': 'ok', 'mp4': str(target / 'partial.mp4')}))
    with patch('batch.subprocess.Popen') as popen:
        popen.return_value.returncode = 1
        result = batch.run_job(1, 'en|test', tmp_path)
    assert result['status'] == 'failed'
    assert result['mp4'] is None
    assert not (target / 'job-result.json').exists()
    assert (target / 'report.json').exists()


def test_batch_continues_but_partial_failure_nonzero(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, 'ROOT', tmp_path)
    for index in range(1, 11):
        monkeypatch.delenv(f'INPUT_{index}', raising=False)
    monkeypatch.setenv('INPUT_1', 'en|first')
    monkeypatch.setenv('INPUT_2', 'de|zweite')
    calls = []
    def job(index, *args):
        calls.append(index)
        return {'index': index, 'status': 'failed' if index == 1 else 'ok'}
    monkeypatch.setattr(batch, 'run_job', job)
    assert batch.main() == 1
    assert calls == [1, 2]
    assert len(json.loads((tmp_path / 'batch-results.json').read_text())) == 2


def test_workflow_contract():
    import yaml
    root = Path(__file__).resolve().parents[1]
    workflow = yaml.safe_load((root / '.github/workflows/videos.yml').read_text())
    # YAML1.1 treats 'on' as true; GitHub uses YAML1.2.
    inputs = workflow.get('on', workflow.get(True))['workflow_dispatch']['inputs']
    assert len(inputs) == 10
    # A constant workflow-wide queue cancels older queued manual runs when a
    # user taps Run workflow more than once. Do not reintroduce it.
    assert 'concurrency' not in workflow
    assert workflow['run-name'].startswith('Purffle Shorts')
    triggers = workflow.get('on', workflow.get(True))
    assert set(triggers) == {'workflow_dispatch', 'workflow_call'}
    # The real-production validation workflow calls this same renderer rather
    # than maintaining a second implementation. Both input contracts must match.
    reusable = triggers['workflow_call']['inputs']
    assert set(reusable) == set(inputs) | {'artifact_group'}
    assert reusable['artifact_group']['default'] == '' and reusable['artifact_group']['required'] is False
    assert all(reusable[k]['type'] == inputs[k]['type'] and
               reusable[k]['required'] == inputs[k]['required'] for k in inputs)
    # Keep the familiar create-videos label in the Actions UI even though
    # only requested video jobs render behind the scenes.
    assert workflow['jobs']['create-videos']['name'].startswith('create-videos | Video')
    assert workflow['jobs']['collect-results']['name'] == 'create-videos'
    job = workflow['jobs']['create-videos']
    assert job['env']['RESOLUTION'] == '1080x1920'
    assert job['permissions'] if 'permissions' in job else workflow['permissions'] == {'contents': 'read'}
    # Only requested slots are queued; shared Groq quota requires one at a time.
    strategy = job['strategy']
    assert strategy['fail-fast'] is False
    assert strategy['max-parallel'] == 1
    slots = strategy['matrix']['slot']
    assert slots.startswith("${{ fromJSON(format('[1")
    assert all(f"inputs.video_{i} && ',{i}' || ''" in slots for i in range(2, 11))
    assert "inputs[format('video_{0}', matrix.slot)]" in str(job['steps'])
    assert all(f'INPUT_{i}' in job['env'] for i in range(1, 11))
    production = next(x for x in job['steps'] if x.get('name') == 'Produce selected video')
    assert production['env']['PURFFLE_STRICT'] == '1'
    assert production['if'] == "steps.selected.outputs.render == 'true'"
    artifact = next(x for x in job['steps'] if x.get('uses', '').startswith('actions/upload-artifact'))
    assert artifact['if'].startswith('always()')
    assert 'finished/' in artifact['with']['path']
    collector = workflow['jobs']['collect-results']
    assert collector['needs'] == 'create-videos'
    assert collector['if'] == 'always()'
    merged = next(x for x in collector['steps'] if x.get('uses', '').startswith('actions/download-artifact'))
    assert merged['with']['merge-multiple'] is True
    assert merged['with']['path'] == 'finished'
    combined = next(x for x in collector['steps'] if x.get('uses', '').startswith('actions/upload-artifact'))
    assert 'YOUTUBE_SHORTS_TITLES.txt' in combined['with']['path']
    assert '${{ inputs.' not in str([x.get('run', '') for x in job['steps']])


def test_production_85_rejects_ten_topics_in_one_slot_before_media():
    from batch import parse_topic
    combined = ("Why Can Giant Waves Overwhelm Ships? "
                "en|Why Do We See Lightning Before Hearing Thunder? "
                "en|What Makes a Volcano Suddenly Erupt?")
    with pytest.raises(ValueError, match="EXACTLY ONE topic"):
        parse_topic(combined)
    with pytest.raises(ValueError, match="EXACTLY ONE topic"):
        parse_topic("en|Why Do Icebergs Break Apart?" + chr(10)
                    + "en|Why Does the Ocean Glow?")
    assert parse_topic("en|Why Do Icebergs Break Apart?") == (
        "en", "Why Do Icebergs Break Apart?")


def test_production_85_matrix_respects_shared_free_groq_rate_limit():
    from pathlib import Path
    workflow = (Path(__file__).resolve().parents[1] /
                ".github" / "workflows" / "videos.yml").read_text()
    assert "max-parallel: 1" in workflow
    assert "Validate topic and identify checkpoint before costly setup" in workflow


def test_previous_commit_mp4_cannot_be_resumed_even_when_decodable(tmp_path, monkeypatch):
    import json
    import batch
    monkeypatch.setenv("GITHUB_SHA", "new-commit-sha")
    out = tmp_path / "finished"
    target = out / "video_01"
    target.mkdir(parents=True)
    video = target / "old.mp4"
    video.write_bytes(b"x" * 4096)
    (target / "report.json").write_text(json.dumps({
        "status": "ok", "original_input": "en|Why is the sky blue?",
        "producer_commit": "old-commit-sha", "mp4": str(video)}))
    assert batch.resume_completed_job(1, "en|Why is the sky blue?", out) is None


def test_failed_video_releases_incomplete_footage_reservations(tmp_path, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(batch, "ROOT", tmp_path)
    ledger = tmp_path / "used-media.json"
    monkeypatch.setenv("FOOTAGE_USED_PATH", str(ledger))
    original = b'{"keys": ["previous-success"], "hashes": ["good"]}'
    ledger.write_bytes(original)

    def failed_worker(*args, **kwargs):
        ledger.write_text('{"keys": ["previous-success", "unfinished-shot"]}')
        return SimpleNamespace(returncode=1, stdout=[], wait=lambda timeout=None: 1)

    monkeypatch.setattr(batch.subprocess, "Popen", failed_worker)
    result = batch.run_job(1, "en|Why is the sky blue?", tmp_path / "finished")
    assert result["status"] == "failed"
    assert ledger.read_bytes() == original


def test_failed_job_cannot_switch_to_720p_or_offline_renderer(tmp_path,monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(batch,"ROOT",tmp_path)
    monkeypatch.setenv("RESOLUTION","720x1280")
    monkeypatch.setenv("PURFFLE_SINGLE_SHORTS_PIPELINE","0")
    monkeypatch.setenv("PURFFLE_MEDIA_FIRST","0")
    def worker(*args,**kwargs):
        env=kwargs["env"]
        assert env["RESOLUTION"]=="1080x1920"
        assert env["PURFFLE_SINGLE_SHORTS_PIPELINE"]=="1"
        assert env["PURFFLE_MEDIA_FIRST"]=="1"
        assert env["TTS_ENGINE"]=="piper"
        return SimpleNamespace(returncode=1,stdout=[],wait=lambda timeout=None:1)
    monkeypatch.setattr(batch.subprocess,"Popen",worker)
    result=batch.run_job(1,"en|Why is ice slippery?",tmp_path)
    assert result["status"]=="failed" and result["mp4"] is None
    assert result["recovery_skipped"]=="single_pipeline_quality_policy"
