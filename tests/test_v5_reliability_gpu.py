"""V5 experimental reliability: no network or GPU needed for these regressions."""
import pytest
from research_fallback import mechanism_queries
from local_llm import local_device, cuda_binary

@pytest.mark.parametrize("topic,anchor", [
    ("Why can't penguins fly?", "penguin"),
    ("Why does Saturn have rings?", "Saturn"),
    ("Why do phone batteries drain faster in the cold?", "battery"),
    ("How waterfalls carve the landscape", "waterfall"),
])
def test_failed_topic_has_bounded_search_vocabulary(topic,anchor):
    queries=mechanism_queries(topic)
    assert 1 <= len(queries) <= 3
    assert all(anchor.casefold() in q.casefold() for q in queries)

def test_cpu_is_default(monkeypatch):
    monkeypatch.delenv("PURFFLE_LOCAL_DEVICE",raising=False)
    assert local_device()=="cpu"

def test_cuda_requires_explicit_local_binary(monkeypatch):
    monkeypatch.setenv("PURFFLE_LOCAL_DEVICE","cuda")
    monkeypatch.delenv("PURFFLE_CUDA_LLAMA_SERVER",raising=False)
    assert local_device()=="cuda"
    with pytest.raises(RuntimeError,match="locally built"):
        cuda_binary()

def test_unknown_device_fails(monkeypatch):
    monkeypatch.setenv("PURFFLE_LOCAL_DEVICE","auto")
    with pytest.raises(ValueError):
        local_device()


def test_long_repetition_is_rejected_before_render():
    from long_generic import validate_chapter_progress
    first={"narration":" ".join("word"+str(i) for i in range(110))}
    duplicate={"narration":first["narration"]+" new ending"}
    with pytest.raises(ValueError,match="chapter_2_repeats_chapter_1"):
        validate_chapter_progress([first],[duplicate])
    unique={"narration":" ".join("different"+str(i) for i in range(110))}
    assert validate_chapter_progress([first],[unique])==[unique]

def test_repair_includes_validator_feedback():
    from long_generic import _retried_json
    from unittest.mock import patch
    with patch("long_generic._completion",side_effect=[{"value":0},{"value":1}]) as call:
        def validator(data):
            if data["value"]==0:
                raise ValueError("wrong chapter length")
            return data
        assert _retried_json(None,"draft",{},"test",validator,sleep=lambda _:None)=={"value":1}
        assert "wrong chapter length" in call.call_args.args[1]

@pytest.mark.parametrize("topic", [
    "Why can't penguins fly?", "Why does Saturn have rings?",
    "Why do phone batteries drain faster in the cold?",
    "How waterfalls carve the landscape",
])
def test_reviewed_reference_routes_are_topic_scoped(topic):
    from research_fallback import reviewed_reference_urls
    from urllib.parse import urlsplit
    urls=reviewed_reference_urls(topic)
    assert 2<=len(urls)<=3
    assert len({urlsplit(url).netloc for url in urls})>=2
    assert not reviewed_reference_urls("Why do penguins never freeze?")
    assert not reviewed_reference_urls("How do volcanoes erupt?")
