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


def test_species_and_habitat_observed_false_positives():
    from autonomous_visual_focus import wrong_subject
    cat="Why do cats purr?"
    bee="Why do bees dance?"
    penguin="Why do penguins huddle together?"
    assert wrong_subject(cat,"lion and leopard")
    assert not wrong_subject(cat,"domestic cat sleeping")
    assert wrong_subject(bee,"bumblebee on flower")
    assert not wrong_subject(bee,"honey bee on honeycomb")
    assert wrong_subject(penguin,"penguin swimming pool sandy beach")
    assert not wrong_subject(penguin,"emperor penguins on ice")
    for topic in (cat,bee,penguin,"Why do peacocks spread their tails?"):
        assert profile(topic)
        assert all(allowed_plan(topic,r["object"],r["visual_search_query"]) for r in plans(topic))

def test_behavior_rank_requires_observed_frame_description():
    from autonomous_visual_focus import behavior_bonus
    topic="Why do peacocks spread their tails?"
    assert behavior_bonus(topic,{})==0
    assert behavior_bonus(topic,{"visual_language_review":{"models":{"qwen":{"state":"observed","caption":"A peacock spreads its tail feathers."}}}})>0
    assert behavior_bonus(topic,{"visual_language_review":{"models":{"qwen":{"state":"observed","caption":"A peacock is not spreading its tail."}}}})==0
