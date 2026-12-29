import unittest
from types import SimpleNamespace
from rpg_world.characters import historical_social_scores

class SocialScores(unittest.TestCase):
    def run_scores(self, recipient=True, learned=True, include=True, utilities=(1,1,2)):
        keys=[]; calls=[]
        def links(key):
            keys.append(key)
            return [SimpleNamespace(predicted_value=.8)] if key.endswith(':2') else []
        def score(ch,world,action):
            calls.append((dict(ch['activity_preferences']),world,action))
            return {'score':1}
        opts=[dict(candidate_key=k,action_kind=kind,target_actor_id=t,utility_hint=u) for k,kind,t,u in zip('zab',('hold_position','social_request','socialize'),(None,2,3),utilities)]
        result=historical_social_scores(score,lambda:{'day':3,'hour':10},opts,dict(stamina_capacity=80,functional_capacity=90),SimpleNamespace(get_links_for_event=links),recipient=recipient,learned=learned,include_expectation=include)
        return result,keys,calls
    def test_recipient(self):
        (rows,choice),keys,calls=self.run_scores()
        self.assertEqual(keys,['socialize:None','socialize:2','socialize:3'])
        self.assertEqual(choice['key'],'b')
        self.assertEqual(rows[1]['recipient_expectation'],.8)
        self.assertEqual(calls[1][0],{'socialize':80})
        self.assertEqual(calls[1][2]['satisfies'],{'safety':40,'connection':20})
        self.assertIsNot(calls[0][1],calls[1][1])
    def test_neutral_and_ties(self):
        (rows,choice),keys,calls=self.run_scores(False,False,False,(1,1,1))
        self.assertEqual(choice['key'],'z')
        self.assertEqual(keys,['socialize']*3)
        self.assertTrue(all('recipient_expectation' not in r for r in rows))
        self.assertTrue(all(c[0]=={'socialize':50} for c in calls))
