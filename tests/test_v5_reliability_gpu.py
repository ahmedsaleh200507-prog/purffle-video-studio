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
