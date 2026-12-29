"""Synthetic checks for pass 79, not native upstream qualification."""
import sqlite3
import unittest
from types import SimpleNamespace as N

from rpg_world import economy,information,supply,story
from rpg_world.characters import expedition_action_values, apply_native_decision, resolved_social_outcomes
from rpg_world.environment import validate_navigation_path
from rpg_world.runtime import selected_plan_step
from rpg_world.world import transfer_population, register_instability_pressure, import_external_buildings


class CandidateExtraction(unittest.TestCase):
    def test_supply_layer_compatibility(self):
        self.assertIs(information.SupplyScheduler,supply.SupplyScheduler)
        self.assertIs(economy.RegionalSupplyOperations,supply.RegionalSupplyOperations)
        self.assertIs(economy.reconcile_supply_shipments,supply.reconcile_supply_shipments)
        self.assertEqual(supply.SupplyScheduler.__bases__,(supply.RegionalSupplyOperations,story.StoryScheduler))
        self.assertEqual(supply.bounded_demand_offset(10,7),5)
        with self.assertRaises(ValueError):supply.bounded_demand_offset(10,-1)

    def test_population_allocation_and_rollback(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table background_population_sources(id,population_estimate);'
                            'insert into background_population_sources values(1,100),(2,50);')
            c.execute('begin')
            def move(c,a,b,n,**kw):
                self.assertEqual(kw,dict(reason='test',metadata={'external_id':'M'}))
                c.execute('update background_population_sources set population_estimate=population_estimate-? where id=?',(n,a))
                c.execute('update background_population_sources set population_estimate=population_estimate+? where id=?',(n,b))
                return 42
            with self.assertRaises(ValueError):
                transfer_population(c,N(transfer_population=move),1,2,101,reason='test',external_id='M')
            r=transfer_population(c,N(transfer_population=move),1,2,10,reason='test',external_id='M')
            self.assertEqual((r['before'],r['after'],r['movement']),([100,50],[90,60],42))
            c.rollback()
            with self.assertRaises(AssertionError),c:
                c.execute('begin')
                transfer_population(c,N(transfer_population=lambda *a,**k:0),1,2,10,reason='test',external_id='M')
            self.assertEqual(c.execute('select population_estimate from background_population_sources order by id').fetchall(),[(100,),(50,)])

    def test_native_world_imports_no_independent_calendar(self):
        with sqlite3.connect(':memory:') as c:
            c.execute('create table calls(kind)')
            def process(c,polity,kind,**kw):
                self.assertEqual((polity,kind,kw['rate_per_30_days']),(8,'stability',-5))
                c.execute("insert into calls values('politics')")
            def building(c,name,kind,**kw):
                self.assertEqual((name,kind,kw['location_id'],kw['metadata']['external_world_seed']),
                                 ('house','other',7,42))
                return c.execute("insert into calls values('building')").lastrowid
            c.execute('begin')
            self.assertEqual(register_instability_pressure(c,N(add_political_process=process),8,.25),-5)
            self.assertEqual(import_external_buildings(c,N(create_building=building),7,42,[{'name':'house'}]),[2])
            c.rollback()
            self.assertEqual(c.execute('select count(*) from calls').fetchone()[0],0)

    def test_historical_and_corrected_party_values(self):
        for reliability in (0,.5,1):
            old=expedition_action_values(.4,.8,reliability,100,10,model='historical')
            new=expedition_action_values(.4,.8,reliability,100,10,model='corrected')
            self.assertAlmostEqual(old['team_ev'],(.4+.4*reliability)*50-10)
            self.assertAlmostEqual(new['team_ev'],reliability*30+(1-reliability)*40)
            self.assertEqual([a['name'] for a in new['actions']],['solo','team','family'])

    def test_native_decisions_and_outcome_filter(self):
        import json
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript("create table interactions(id,status,recipient_actor_id,proposer_actor_id);"
                            "insert into interactions values(1,'accepted',5,9),(2,'rejected',6,9),(3,'pending',7,9),(4,'accepted',3,2);")
            self.assertEqual(resolved_social_outcomes(c,9,{1}),[{'id':2,'status':'rejected','recipient_actor_id':6}])
            def submit(c,rid,payload):
                self.assertEqual(json.loads(payload)['proposal'],dict(candidate_key='native',rationale='observed'))
            gateway=N(import_response=submit,apply_model_request=lambda c,rid:rid)
            self.assertEqual(apply_native_decision(c,gateway,8,'native','observed'),8)

    def test_projection_and_path_reject_invalid_steps(self):
        import numpy as np
        mask=np.ones((3,3));mask[1,1]=0
        self.assertEqual(validate_navigation_path(mask,(0,0),[(0,1),(0,2)],destination=(0,2)),(0,2))
        for path in [[(1,1)], [(-1,0)], [(0,2)]]:
            with self.subTest(path=path),self.assertRaises(AssertionError):
                validate_navigation_path(mask,(0,0),path)
        planner=N(choose=lambda view:{'selected':{'steps':[{'recipe':'prepare'}]}})
        self.assertEqual(selected_plan_step(planner,{},lambda v:0,lambda v,s,a,b:({'food':2},None),
                                           expected_recipe='prepare',budget=3),{'food':2})
        with self.assertRaises(AssertionError):
            selected_plan_step(planner,{},lambda v:0,lambda *a:({},None),expected_recipe='trade',budget=3)
