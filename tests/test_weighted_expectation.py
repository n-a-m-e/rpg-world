import unittest
from types import SimpleNamespace
from rpg_world.characters import weighted_expectation

class WeightedExpectationTests(unittest.TestCase):
    def test_direct_results_have_double_weight(self):
        links=[SimpleNamespace(observation_count=2,outcome_type='result',predicted_value=1),SimpleNamespace(observation_count=4,outcome_type='report',predicted_value=0)]
        def lookup(signature):
            self.assertEqual(signature,'mediator:99')
            return links
        self.assertEqual(weighted_expectation(SimpleNamespace(get_links_for_event=lookup),'mediator:99'),.5)

    def test_empty_and_zero_weight(self):
        for links in ([],[SimpleNamespace(observation_count=0,outcome_type='report',predicted_value=1)]):
            self.assertEqual(weighted_expectation(SimpleNamespace(get_links_for_event=lambda _:links),'partner:1'),.5)

    def test_unequal_counts(self):
        links=[SimpleNamespace(observation_count=3,outcome_type='result',predicted_value=.8),SimpleNamespace(observation_count=1,outcome_type='report',predicted_value=.1)]
        self.assertAlmostEqual(weighted_expectation(SimpleNamespace(get_links_for_event=lambda _:links),'partner:2'),4.9/7)
