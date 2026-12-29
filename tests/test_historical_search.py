import unittest
from unittest.mock import Mock
from rpg_world.characters import observe_historical_search

class HistoricalSearchTests(unittest.TestCase):
    def test_source_and_outcome(self):
        v=Mock()
        for source,found in [(99,True),(198,False)]:
            m=Mock()
            m.observe.return_value.predicted_value=.73
            self.assertEqual(observe_historical_search(m,source,found,v),.73)
            m.observe.assert_called_once_with(event_type='social',event_signature=f'lead:{source}',outcome_type='result',outcome_signature='search_found',outcome_valence=v.POSITIVE if found else v.NEGATIVE,delta_seconds=1.)

    def test_failure_propagates(self):
        m=Mock()
        m.observe.side_effect=RuntimeError('failed')
        with self.assertRaisesRegex(RuntimeError,'failed'):
            observe_historical_search(m,99,True,Mock())
