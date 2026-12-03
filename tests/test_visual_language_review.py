import unittest
from unittest.mock import patch
import visual_language_review as review

class VisualLanguageReviewTests(unittest.TestCase):
    def setUp(self):
        self.counts = patch.object(review, "_COUNTS", {"florence": 0, "qwen": 0})
        self.failed = patch.object(review, "_FAILED", set())
        self.counts.start()
        self.failed.start()
        self.addCleanup(self.counts.stop)
        self.addCleanup(self.failed.stop)

    def test_disabled_does_not_infer(self):
        with patch.dict("os.environ", {"PURFFLE_VLM_SHADOW":"0"}), patch.object(review, "_infer") as infer:
            self.assertEqual(review.observe([1], "cat", "sleeping cat")["state"], "disabled")
            infer.assert_not_called()

    def test_bounded_and_center_frame(self):
        with patch.dict("os.environ", {"PURFFLE_VLM_SHADOW":"1"}), patch.object(review, "_infer", return_value="cat") as infer:
            result = review.observe([1,2,3], "cat", "sleeping cat")
            self.assertEqual(result["models"]["qwen"]["state"], "observed")
            infer.assert_any_call("qwen", 2)
            second = review.observe([1], "cat", "cat")
            self.assertEqual(second["models"]["qwen"]["state"], "budget_exhausted")
            third = review.observe([1], "cat", "cat")
            self.assertEqual(third["models"]["florence"]["state"], "budget_exhausted")
            self.assertEqual(infer.call_count, 3)

    def test_failure_is_non_blocking_and_not_retried(self):
        with patch.dict("os.environ", {"PURFFLE_VLM_SHADOW":"1"}), patch.object(review, "_infer", side_effect=RuntimeError) as infer:
            result = review.observe([1], "cat", "cat")
            self.assertEqual(result["state"], "shadow_only")
            self.assertEqual(result["models"]["florence"]["state"], "unavailable")
            review.observe([1], "cat", "cat")
            self.assertEqual(infer.call_count, 2)

if __name__ == "__main__":
    unittest.main()


def test_identical_real_pixels_reuse_caption_even_after_budget(monkeypatch):
    from PIL import Image
    from unittest.mock import patch
    monkeypatch.setenv("PURFFLE_VLM_SHADOW","1")
    monkeypatch.setattr(review,"_CAPTION_CACHE",{})
    monkeypatch.setattr(review,"_COUNTS",{"florence":0,"qwen":0})
    monkeypatch.setattr(review,"_FAILED",set())
    frame=Image.new("RGB",(4,4),(1,2,3))
    with patch.object(review,"_infer",return_value="A real test subject.") as infer:
        first=review.observe([frame],"subject","subject")
        second=review.observe([frame.copy()],"subject","new query")
        assert infer.call_count==2
        assert second["models"]["qwen"]["cached"]
        assert second["models"]["florence"]["cached"]
        assert first["models"]["qwen"]["caption"]==second["models"]["qwen"]["caption"]


def test_incomplete_caption_is_not_observation_or_cached(monkeypatch):
    from PIL import Image
    monkeypatch.setenv("PURFFLE_VLM_SHADOW","1")
    monkeypatch.delenv("PURFFLE_QWEN_MULTI_FRAME",raising=False)
    monkeypatch.setattr(review,"_CAPTION_CACHE",{})
    monkeypatch.setattr(review,"_SHORTLIST_COUNTS",{"florence":0,"qwen":0})
    monkeypatch.setattr(review,"_FAILED",set())
    frames=[Image.new("RGB",(4,4),(n,0,0)) for n in (1,2,3)]
    def caption(key,frame):
        return "The" if key=="qwen" else "A real cat."
    with patch.object(review,"_infer",side_effect=caption) as infer,patch.object(review,"_infer_sequence") as multi:
        first=review.observe(frames,"cat","cat",shortlisted=True)
        assert first["models"]["qwen"]["state"]=="incomplete_caption"
        assert "caption" not in first["models"]["qwen"]
        second=review.observe(frames,"cat","cat",shortlisted=True)
        assert second["models"]["qwen"]["state"]=="unavailable"
        assert infer.call_count==2
        multi.assert_not_called()
    assert review.usable_caption("octopus") and not review.usable_caption("The")
