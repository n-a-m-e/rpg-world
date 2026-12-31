import unittest
from rpg_world.runtime import choose_frontier_activity, frontier_activity, frontier_completion_status, Scheduler


class FrontierSelectionTests(unittest.TestCase):
    def test_urgent_food_overrides_instruction_for_any_representation(self):
        decision=dict(needs={'hunger':100},scores={'idle':-100,'sleep':10,'eat:1':0},selected='sleep')
        self.assertEqual(choose_frontier_activity(decision,{'idle','sleep','eat:1'},('request','sleep','once')),('eat:1',None,True))

    def test_instruction_and_avoid_share_policy(self):
        decision=dict(needs={'hunger':20},scores={'idle':-100,'sleep':10},selected='sleep')
        request=('request','idle','once')
        self.assertEqual(choose_frontier_activity(decision,{'idle','sleep'},request),('idle',request,False))
        self.assertEqual(choose_frontier_activity(decision,{'idle'},None),('idle',None,False))


    def test_activity_interval_survives_representation_handoff(self):
        original=frontier_activity('sleep',10,16,'request','once')
        restored=frontier_activity(original['kind'],original['started_tick'],
            original['due_tick']-original['started_tick'],original['instruction'],
            original['instruction_kind'])
        self.assertEqual(original,restored)
        self.assertEqual(frontier_completion_status('sleep',10,26,18),'running')
        self.assertEqual(frontier_completion_status('sleep',10,26,26),'completed')

    def test_basic_dispatch_uses_same_item_for_any_count(self):
        for count in (1,7):
            seen=[]
            def consume(item):
                seen.append(item)
                return {'status':'completed','food_consumed':count}
            self.assertEqual(Scheduler.settle_activity_effect(None,'eat:42',consume),
                {'status':'completed','food_consumed':count})
            self.assertEqual(seen,[42])
            self.assertEqual(Scheduler.settle_activity_effect(None,'sleep',consume),
                {'status':'completed'})
            self.assertEqual(seen,[42])

    def test_specialist_effect_requires_explicit_executor(self):
        with self.assertRaises(ValueError):
            Scheduler.settle_activity_effect(None,'work:1',None)
        self.assertEqual(Scheduler.settle_activity_effect(None,'work:1',None,
            lambda: {'status':'completed'}), {'status':'completed'})

    def test_activity_duration_must_be_positive_integer(self):
        for duration in (0,-1,1.5,True):
            with self.assertRaises(ValueError):
                frontier_activity('idle',10,duration)
