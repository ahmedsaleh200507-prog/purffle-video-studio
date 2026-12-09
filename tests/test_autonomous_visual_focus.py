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


def test_gecko_identity_and_action_searches():
    from autonomous_visual_focus import wrong_subject
    t="How do geckos climb walls?"
    assert family(t)=="gecko"
    assert wrong_subject(t,"chameleon walking on branch")
    assert wrong_subject(t,"green iguana")
    assert not wrong_subject(t,"gecko climbing a wall")
    assert not allowed_plan(t,"lizard","lizard on rock")
    assert all(allowed_plan(t,p["object"],p["visual_search_query"]) for p in plans(t))
    assert explicit_conflict(t,["a chameleon","an iguana"])

def test_specific_action_bonus_and_bright_opening():
    from autonomous_visual_focus import behavior_bonus
    from opening_impact import daylight_opening_bonus
    def observed(caption):
        return {"visual_language_review":{"models":{"qwen":{"state":"observed","caption":caption}}}}
    assert behavior_bonus("Why do flamingos stand on one leg?",observed("A flamingo on one leg."))>0
    assert behavior_bonus("Why do dolphins jump out of water?",observed("A dolphin swimming underwater."))==0
    assert behavior_bonus("Why do dolphins jump out of water?",observed("A dolphin leaping above water."))>0
    bright={"brightness":110,"second_frame_brightness":105,"color_spread":30}
    dark={"brightness":18,"second_frame_brightness":20,"color_spread":10}
    assert daylight_opening_bonus("Why do hot air balloons rise?",bright)>daylight_opening_bonus("Why do hot air balloons rise?",dark)
    assert daylight_opening_bonus("Why do owls fly at night?",bright)==0

def test_balanced_pacing_target_preserves_fallback():
    from theme_montage import balanced_picture_pool, usable_picture_pool
    assert usable_picture_pool([20],20)
    assert not balanced_picture_pool([20],20)
    assert balanced_picture_pool([5,5,5,5,5],20)
