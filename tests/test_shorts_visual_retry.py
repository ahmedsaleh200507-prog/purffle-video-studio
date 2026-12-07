from shorts_source_preview import visual_plans,visual_retry,related_preview
from topic_footage import deterministic_stock_shots,related_to_topic

def test_grounded_astronaut(monkeypatch):
    topic="Why can't you cry normally in space?"
    monkeypatch.setenv("PURFFLE_SHORTS_SOURCE_PREVIEW","1")
    monkeypatch.setenv("PURFFLE_SHORTS_VISUAL_RETRY","1")
    assert visual_retry(topic)
    plans=deterministic_stock_shots(topic)
    assert plans and all(p["object"]=="astronaut" for p in plans)
    assert all(related_to_topic(topic,p["object"],p["visual_search_query"]) for p in plans)
    assert not related_preview(topic,"waterfall","waterfall")
    assert not visual_plans("Why do lions roar?")
    monkeypatch.delenv("PURFFLE_SHORTS_VISUAL_RETRY")
    assert not visual_plans(topic)
