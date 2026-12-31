import unittest
from rpg_world.runtime import choose_frontier_activity


class FrontierSelectionTests(unittest.TestCase):
    def test_urgent_food_overrides_instruction_for_any_representation(self):
        decision=dict(needs={'hunger':100},scores={'idle':-100,'sleep':10,'eat:1':0},selected='sleep')
        self.assertEqual(choose_frontier_activity(decision,{'idle','sleep','eat:1'},('request','sleep','once')),('eat:1',None,True))

    def test_instruction_and_avoid_share_policy(self):
        decision=dict(needs={'hunger':20},scores={'idle':-100,'sleep':10},selected='sleep')
        request=('request','idle','once')
        self.assertEqual(choose_frontier_activity(decision,{'idle','sleep'},request),('idle',request,False))
        self.assertEqual(choose_frontier_activity(decision,{'idle'},None),('idle',None,False))
