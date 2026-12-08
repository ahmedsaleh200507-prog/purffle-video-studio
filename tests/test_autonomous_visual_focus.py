from autonomous_visual_focus import allowed_plan,explicit_conflict,family,plans,profile

def test_saturn_not_factory_or_generic_ring():
    topic="Why does Saturn have rings?"
    assert family(topic)=="saturn"
    assert not allowed_plan(topic,"ring","Saturn ring")
    assert not allowed_plan(topic,"factory","Saturn factory")
    assert all(allowed_plan(topic,r["object"],r["visual_search_query"]) for r in plans(topic))
    assert "telescope" in plans(topic)[0]["visual_search_query"]

def test_water_fingers_not_faces_or_forests():
    topic="Why do our fingers wrinkle in water?"
    assert not allowed_plan(topic,"face","wrinkled face")
    assert not allowed_plan(topic,"forest","forest water")
    assert allowed_plan(topic,"human fingers","hands washing close up")
    assert profile(topic)

def test_prefer_owl_flight_and_popcorn_motion():
    assert "flying" in plans("Why do owls fly so quietly?")[0]["visual_search_query"]
    assert allowed_plan("Why do owls fly so quietly?","owl","owl close up")
    assert "popping" in plans("Why does popcorn pop?")[0]["visual_search_query"]

def test_only_explicit_conflicting_observations_veto():
    topic="Why does Saturn have rings?"
    assert explicit_conflict(topic,["factory pipes","industrial facility"])
    assert not explicit_conflict(topic,["factory pipes"])
    assert not explicit_conflict(topic,["factory pipes","industrial facility","Saturn with rings"])
    assert not explicit_conflict(topic,["uncertain",""])
    assert explicit_conflict("Why do fingers wrinkle in water?",["elderly face","forest trees"])

def test_unrelated_topics_keep_existing_policy():
    assert not family("How does a solar eclipse happen?")
    assert allowed_plan("How does a solar eclipse happen?","sun","solar eclipse")
    assert not explicit_conflict("How does a solar eclipse happen?",["factory","factory"])

def test_real_autonomous_planning_integration(monkeypatch):
    import topic_footage as f
    from hybrid_subject_guard import profile_for
    monkeypatch.setenv("PURFFLE_AUTONOMOUS_SHORTS","1")
    topic="Why does Saturn have rings?"
    assert f.deterministic_stock_shots(topic)[0]["object"]=="Saturn rings"
    assert not f.related_to_topic(topic,"ring","Saturn ring")
    assert all("Saturn" in row["object"] for row in f.literal_topic_plans(topic))
    assert profile_for(topic,theme_only=True)==profile(topic)
