"""Observed V9.16 errors and the opt-in practical V9.17 profile."""
import os
import unittest
from unittest.mock import patch
from v916_quality import audience_first_enabled, animal_context_conflict, factual_regression_issue, prior_visual_issue
from autonomous_editorial import quality_target, needs_polish, quality_target_met
from question_grounding import animal_subjects
from editorial_quality import WEIGHTS

class V917AudienceTests(unittest.TestCase):
    def setUp(self):
        self.flags=patch.dict(os.environ,{"PURFFLE_V916_QUALITY":"1","PURFFLE_V917_AUDIENCE":"1"})
        self.flags.start()
        self.addCleanup(self.flags.stop)

    def test_advisory_goal_and_missing_style(self):
        self.assertTrue(audience_first_enabled())
        self.assertEqual(quality_target(),80)
        style={"state":"reviewed","weighted_score":80,"scores":dict.fromkeys(WEIGHTS,8)}
        self.assertTrue(quality_target_met(style))
        self.assertFalse(needs_polish(style))
        self.assertFalse(needs_polish({"state":"unavailable"}))
        self.assertTrue(needs_polish({"state":"unavailable","structure_advisories":{"hook":"revise"}}))
        with patch.dict(os.environ,{"PURFFLE_V917_AUDIENCE":"0"}):
            self.assertEqual(quality_target(),90)

    def test_tiger_is_not_thylacine_or_shark(self):
        q="Warum haben Tiger Streifen?"
        self.assertTrue(animal_context_conflict(q,"Last known footage of a Thylacine.webm"))
        self.assertTrue(prior_visual_issue(q,{"source_title":"Tasmanian tiger at zoo","match":{}}))
        self.assertTrue(animal_context_conflict(q,"Tiger shark underwater"))
        self.assertFalse(animal_context_conflict(q,"Bengal tiger walking through grass"))

    def test_goat_species_and_german_grounding(self):
        q="Warum haben Ziegen rechteckige Pupillen?"
        self.assertEqual(animal_subjects(q),{"goat"})
        self.assertTrue(animal_context_conflict(q,"deer, mammal, doe, close-up"))
        self.assertTrue(animal_context_conflict(q,"sheep, lamb, ram, goat"))
        self.assertFalse(animal_context_conflict(q,"Goat face, close-up, horizontal pupils"))
        self.assertTrue(factual_regression_issue(q,["Ein Auge, das die Richtung des Lichts berechnet."]))
        self.assertFalse(factual_regression_issue(q,["Die waagerechten Pupillen helfen Ziegen, ihre Umgebung zu sehen."]))

    def test_dog_off_topic(self):
        q="Warum strecken Hunde beim Hecheln die Zunge heraus?"
        self.assertTrue(animal_context_conflict(q,"Labrador peeing in a cup"))
        self.assertFalse(animal_context_conflict(q,"Dog panting, close view of mouth"))

if __name__=="__main__":
    unittest.main()
