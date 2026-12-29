import unittest
from migration.consolidated.meal_execution import meal_scores

class MealScoresTest(unittest.TestCase):
    def test_historical_profiles(self):
        for profile in ('306','307','308','feedback','scarcity','purchase-close'):
            with self.subTest(profile=profile):
                calls=[]
                def score(character, clock, action):
                    calls.append((character,clock,action))
                    return {'score': 2 if action['name']=='prepare' else 1}
                result=meal_scores(score,{'actor':645},307,49,profile)
                self.assertEqual(result,{'prepare':2,'alternative':1} if profile=='feedback' else {'prepare':2})
                for character,clock,action in calls:
                    self.assertEqual(character,{'actor':645})
                    self.assertEqual(clock,{'day':307,'hour':0 if profile in ('306','feedback') else .5})
                    self.assertEqual(action['satisfies'],{'hunger':23})
                    self.assertEqual(action['name'],action['action_type'])
