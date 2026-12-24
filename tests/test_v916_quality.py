"""V9.16 regression cases reproduced from the real German batch reports."""
import os
import unittest
from unittest.mock import patch
from v916_quality import (clean_spoken_blocks, contains_source_marker, assert_clean_speech,
    animal_context_conflict, visibility_issue, prior_visual_issue, story_advisories,
    factual_regression_issue, enabled)
from audience_text import catalog_plan
from autonomous_editorial import quality_target, quality_target_met, needs_polish

class V916Regression(unittest.TestCase):
    def test_flag_and_honest_target(self):
        with patch.dict(os.environ,{"PURFFLE_V916_QUALITY":"0"}):
            self.assertFalse(enabled()); self.assertEqual(quality_target(),80)
        with patch.dict(os.environ,{"PURFFLE_V916_QUALITY":"1"}):
            self.assertTrue(enabled()); self.assertEqual(quality_target(),90)
            style={"state":"reviewed","weighted_score":85,"scores":dict.fromkeys(
                ("hook","curiosity","natural_spoken_language","surprising_true_fact",
                 "complete_exact_answer","coherent_story","memorable_payoff"),9)}
            self.assertFalse(quality_target_met(style)); self.assertTrue(needs_polish(style))

    def test_markers_are_not_part_of_speech_and_evidence_retained(self):
        rows=[{"narration":"Katzen jagen (p13, p16). Nachts sehen sie [p2] besser. 30 Sekunden.","passages":["p13","p16","p2"]}]
        result=clean_spoken_blocks(rows,{"p13","p16","p2"})
        self.assertEqual(result[0]["narration"],"Katzen jagen. Nachts sehen sie besser. 30 Sekunden.")
        self.assertEqual(result[0]["passages"],rows[0]["passages"])
        self.assertFalse(contains_source_marker(result[0]["narration"]))
        self.assertTrue(contains_source_marker("P13 P16"))
        with self.assertRaises(ValueError):
            clean_spoken_blocks([{"narration":"Ein Satz (p99).","passages":["p2"]}],{"p2"})
        with self.assertRaises(ValueError):
            assert_clean_speech("Sauber","P13 P16")

    def test_military_name_collision(self):
        title="U S Army Soldiers, Bangladesh Parachute Commandos Train on Tactical Movements"
        self.assertTrue(animal_context_conflict("Why do tigers have stripes?",title,"Tiger Lightning 26"))
        self.assertTrue(animal_context_conflict("Warum haben Tiger Streifen?","Tiger_Lightning_26.webm"))
        self.assertFalse(animal_context_conflict("Why do tigers have stripes?","Tiger walking through grass, striped coat"))
        self.assertFalse(animal_context_conflict("How did Tiger tanks work?","army soldiers"))

    def test_domestic_cat_not_leopard(self):
        q="Why do cat pupils become narrow slits?"
        self.assertTrue(animal_context_conflict(q,"leopard, big cat, feline, predator, spotted"))
        self.assertTrue(animal_context_conflict("Warum werden Katzenpupillen zu schmalen Schlitzen?","leopard, big cat"))
        self.assertFalse(animal_context_conflict(q,"domestic cat, kitten, cat eye close up"))

    def test_uncertain_cat_requires_specific_visual_confirmation(self):
        q="Why do cat pupils become narrow slits?"
        vis={"state":"uncertain","sampled_frames":3,"detected_frames":0}
        no_caption={"models":{"florence":{"state":"budget_exhausted"},"qwen":{"state":"budget_exhausted"}}}
        self.assertEqual(visibility_issue(q,vis,no_caption),"v916_no_visible_subject_confirmation")
        self.assertFalse(visibility_issue(q,{"state":"visible","detected_frames":3},no_caption))
        detected={"models":{"qwen":{"state":"observed","caption":"A white cat sits beside a window"}}}
        self.assertFalse(visibility_issue(q,vis,detected))
        bare={"models":{"qwen":{"state":"observed","caption":"Tiger Lightning 26"}}}
        self.assertTrue(visibility_issue("Why do tigers have stripes?",vis,bare))
        self.assertTrue(visibility_issue(q,{"state":"tiny"},detected))
        self.assertFalse(visibility_issue("Why are clouds white?",vis,no_caption))

    def test_final_and_cached_candidates_get_same_guard(self):
        scene={"source_title":"U S Army Soldiers; Tiger Lightning 26","match":{"stable_visual_evidence":{"state":"passed"}}}
        self.assertTrue(prior_visual_issue("Why do tigers have stripes?",scene))
        cat={"source_title":"Cat discovers it was being spied on",
             "match":{"shortlist_review":{"visibility":{"state":"uncertain","sampled_frames":3,"detected_frames":0}},
                      "visual_language_review":{"models":{"qwen":{"state":"budget_exhausted"}}}}}
        self.assertTrue(prior_visual_issue("Why do cat pupils become narrow slits?",cat))
        self.assertFalse(prior_visual_issue("Why do cats have whiskers?",{"source_title":"cat close-up","match":{}}))

    def test_specific_revision_not_generic_hook_or_final(self):
        issues=story_advisories(["Siehst du, wie die Pupille so schmal wird? Das ist kein Zufall.",
                                 "Ein perfektes Werkzeug für einen nächtlichen Jäger!"],"de")
        self.assertIn("hook",issues); self.assertIn("specificity",issues); self.assertIn("memorable_payoff",issues)
        self.assertFalse(story_advisories(["Katzen können ihre Pupillen stark verengen.","So lassen sie weniger Licht ins Auge."],"de"))

    def test_observed_false_certainty(self):
        self.assertTrue(factual_regression_issue("Warum strecken Hunde beim Hecheln die Zunge heraus?",["Das ist kein Zeichen von Stress."]))
        self.assertFalse(factual_regression_issue("Warum strecken Hunde beim Hecheln die Zunge heraus?",["Beim Hecheln kann Wasser verdunsten."]))
        self.assertTrue(factual_regression_issue("Warum folgen junge Sonnenblumen der Sonne?",["Tagsüber nach Osten, abends nach Westen."]))
        self.assertTrue(factual_regression_issue("Warum haben Ziegen rechteckige Pupillen?",["Ein Sensor, der die Richtung des Lichts misst."]))

    def test_bilingual_plan_does_not_turn_panting_into_barking(self):
        self.assertEqual(catalog_plan("Warum strecken Hunde beim Hecheln die Zunge heraus?")[0],
                         "Why do dogs stick out their tongues when panting?")
        self.assertIsNone(catalog_plan("Uncatalogued question"))

if __name__=="__main__":
    unittest.main()
