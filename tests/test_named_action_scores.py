import unittest
from rpg_world.characters import score_named_actions

class NamedActionScores(unittest.TestCase):
    def test_order_ties_and_fresh_context(self):
        actions=[{'name':'first'},{'name':'second'}]
        character={}; calls=[]
        def score(c,w,a):
            self.assertIs(c,character)
            self.assertEqual(w,{'day':4})
            w['day']=5
            calls.append(a)
            return {'score':2}
        result=score_named_actions(score,character,lambda:{'day':4},actions)
        self.assertEqual(calls,actions)
        self.assertEqual(max(result,key=result.get),'first')
    def test_empty_and_duplicate_names(self):
        self.assertEqual(score_named_actions(None,None,None,[]),{})
        self.assertEqual(score_named_actions(lambda c,w,a:{'score':a['v']},None,dict,[{'name':'x','v':1},{'name':'x','v':2}]),{'x':2})
    def test_failure_propagates(self):
        with self.assertRaises(KeyError):
            score_named_actions(lambda c,w,a:{},None,dict,[{'name':'x'}])
