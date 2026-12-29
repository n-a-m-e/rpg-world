import unittest
from rpg_world.characters import historical_procurement_scores

class ProcurementScores(unittest.TestCase):
    def test_exact_inputs_and_order(self):
        calls=[]
        def score(character, world, action):
            calls.append((character,world,action))
            return {'score': 7 if action['name']=='contract' else 3}
        self.assertEqual(historical_procurement_scores(score,42),{'contract':7,'family':3})
        self.assertEqual([x[2] for x in calls],[{'name':'contract','action_type':'train','satisfies':{'hunger':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}])
        for character,world,_ in calls:
            self.assertEqual(world,{'day':42,'hour':10})
            self.assertEqual(character,{'needs':{'hunger':80,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':57,'family_duty':50},'recent_actions':[]})
    def test_family_wins_rejected(self):
        with self.assertRaises(AssertionError):
            historical_procurement_scores(lambda c,w,a:{'score':int(a['name']=='family')},1)
    def test_tie_preserves_order(self):
        self.assertEqual(historical_procurement_scores(lambda c,w,a:{'score':0},1),{'contract':0,'family':0})
