import unittest
import tempfile
from pathlib import Path
from production_checkpoint import Checkpoint

class CheckpointTests(unittest.TestCase):
    def test_resume_exact_identity(self):
        with tempfile.TemporaryDirectory() as d:
            c=Checkpoint(d,"Amazon","en","rev1")
            c.put("script",["Amazon","en"],[{"narration":"approved"}])
            self.assertEqual(Checkpoint(d,"Amazon","en","rev1").get("script",["Amazon","en"]),[{"narration":"approved"}])
            self.assertIsNone(Checkpoint(d,"Amazon","de","rev1").get("script",["Amazon","en"]))
            self.assertIsNone(Checkpoint(d,"Amazon","en","rev2").get("script",["Amazon","en"]))
    def test_corruption_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.wav";p.write_bytes(b"test audio")
            c=Checkpoint(d,"topic","en","rev")
            saved=c.store_file("voice-01",["sentence"],p,{"duration":30})
            self.assertIsNotNone(c.get_file("voice-01",["sentence"],".wav"))
            self.assertIsNone(c.get_file("voice-01",["different sentence"],".wav"))
            saved.write_bytes(b"bad")
            self.assertIsNone(c.get_file("voice-01",["sentence"],".wav"))
if __name__=="__main__": unittest.main()


def test_changed_json_and_expired_stage_are_not_reused(tmp_path):
    import json,time
    c=Checkpoint(tmp_path,"question","en","revision")
    c.put("research","question",{"source":"actual excerpt"})
    path=c.root/"research.json"
    payload=json.loads(path.read_text())
    payload["value"]["source"]="modified excerpt"
    path.write_text(json.dumps(payload))
    assert c.get("research","question") is None
    c.put("research","question",{"source":"actual excerpt"})
    payload=json.loads(path.read_text())
    payload["saved_at"]=time.time()-8*86400
    path.write_text(json.dumps(payload))
    assert c.get("research","question") is None


def test_source_and_voice_files_survive_different_working_directory(tmp_path):
    import shutil
    c=Checkpoint(tmp_path/"first-run","same question","de","commit")
    c.put("research","same question",{"sources":[{"id":"s","excerpt":"Verified passage"}]})
    wav=tmp_path/"voice.wav"
    wav.write_bytes(b"original Piper bytes fixture")
    c.store_file("voice",["exact narration","thorsten"],wav,{"duration":4.})
    shutil.copytree(tmp_path/"first-run",tmp_path/"second-run")
    wav.unlink()
    resumed=Checkpoint(tmp_path/"second-run","same question","de","commit")
    assert resumed.get("research","same question")["sources"][0]["id"]=="s"
    assert resumed.get_file("voice",["exact narration","thorsten"],".wav")[0].read_bytes()==b"original Piper bytes fixture"
    assert resumed.get_file("voice",["different narration","thorsten"],".wav") is None
    assert Checkpoint(tmp_path/"second-run","other question","de","commit").get("research","same question") is None
    assert Checkpoint(tmp_path/"second-run","same question","en","commit").get("research","same question") is None
    assert Checkpoint(tmp_path/"second-run","same question","de","different commit").get("research","same question") is None
