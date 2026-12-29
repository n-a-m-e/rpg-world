import unittest
from unittest.mock import Mock
from rpg_world.characters import observe_historical_social_response

class SocialResponseTests(unittest.TestCase):
    def test_recipient_and_status(self):
        v = Mock()
        for status in ('accepted', 'rejected', 'declined', 'refused'):
            with self.subTest(status=status):
                m = Mock()
                observe_historical_social_response(m,v,status,42)
                m.observe.assert_called_once_with('action','socialize:42','result','response',v.POSITIVE if status=='accepted' else v.NEGATIVE,1.)

    def test_global(self):
        m,v=Mock(),Mock()
        observe_historical_social_response(m,v,'accepted',42,recipient=False)
        m.observe.assert_called_once_with('action','socialize','result','response',v.POSITIVE,1.)

    def test_unresolved(self):
        m=Mock()
        with self.assertRaises(ValueError):
            observe_historical_social_response(m,Mock(),'pending',42)
        m.observe.assert_not_called()
