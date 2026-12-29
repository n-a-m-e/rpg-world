"""Synthetic checks of shared runtime operations extracted in pass 80."""
import json,random,sqlite3,uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
import unittest

from rpg_world.characters import native_decision_options,apply_tracked_decision,tracked_social_outcomes,apply_daily_need_cycle
from rpg_world.environment import actors_colocated,start_report_guided_travel
from rpg_world.information import objective_actions,publish_rumor_claim
from rpg_world.state import (sha,historical_popsim_snapshot,historical_aevum_snapshot,
    historical_aeon_snapshot,persist_historical_aeon,database_digest)
from rpg_world.story import apply_mediation_relationship_effects
from rpg_world.supply import historical_daily_need_projection
from rpg_world.upstream import seeded_cartography,historical_aeon_worker


class RuntimeExtraction80(unittest.TestCase):
    def test_snapshot_hash_calendar_and_rollback(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table integration_popsim(day,snapshot,sha256);'
                            'create table integration_aevum(actor,day,tick,snapshot,sha256);'
                            'create table integration_aeon(tick,snapshot,sha256);'
                            'create table integration_aeon_rng(state,sha256);')
            raw='{"x": 1}';h=sha(raw)
            c.execute('insert into integration_popsim values(2,?,?)',(raw,h))
            c.execute('insert into integration_aevum values(7,2,96,?,?)',(raw,h))
            c.execute('insert into integration_aeon values(96,?,?)',(raw,h))
            c.execute('insert into integration_aeon_rng values(?,?)',(raw,h));c.commit()
            self.assertEqual(historical_popsim_snapshot(c,2,N).x,1)
            self.assertEqual(historical_aevum_snapshot(c,2,expected_tick=96)[3],{'x':1})
            with self.assertRaises(AssertionError):historical_popsim_snapshot(c,3,N)
            with self.assertRaises(AssertionError):historical_aevum_snapshot(c,2,expected_tick=97)
            c.execute('begin')
            persist_historical_aeon(c,97,dict(snapshot={'x':2},rng={'x':3}))
            self.assertEqual(historical_aeon_snapshot(c,expected_tick=97),(97,{'x':2},{'x':3}))
            c.rollback()
            self.assertEqual(historical_aeon_snapshot(c),(96,{'x':1},{'x':1}))
            c.execute("update integration_aeon_rng set state='{}'")
            with self.assertRaises(AssertionError):historical_aeon_snapshot(c)

    def test_need_projection_and_cycle_are_explicit(self):
        n=N(id='a',history=[]);stats=[];observed=[]
        tracker=N(update=lambda w:observed.append(w.tick))
        board=N(generate=lambda w,r:observed.append(w.state_hash()))
        balances={'a':{'food':2,'coin':1}}
        report=historical_daily_need_projection(board,tracker,None,[n],stats,balances,4,N(FOOD='food'),
            N(MERCHANT='merchant'),lambda:N(result=[]),lambda w,b:observed.append(w.npcs_in_order()))
        self.assertEqual(n.history[0].unmet,{'food':4})
        self.assertEqual(n.history[0].unaffordable,{'food':4})
        self.assertEqual(stats[0].prices,{'food':2})
        self.assertEqual(observed[0],4)
        self.assertEqual(balances,{'a':{'food':2,'coin':1}})
        self.assertEqual(report.result,[])
        ch={'hours':[]}
        apply_daily_need_cycle(ch,lambda ch,h:ch['hours'].append(h),lambda ch,h:ch['hours'].append(h),
                              awake_hours=16,sleep_hours=8)
        self.assertEqual(ch['hours'],[16,8])

    def test_new_interactions_and_belief_gates(self):
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript("create table model_requests(id,input_json);create table interactions(id,proposer_actor_id,recipient_actor_id,status);"
                "insert into interactions values(1,2,3,'accepted');"
                "create table actors(id,current_location_id);insert into actors values(2,5),(3,5),(4,7),(5,null);"
                "create table actor_beliefs(actor_id,claim_id,stance);insert into actor_beliefs values(2,8,'accepts'),(2,9,'rejects');")
            def create(c,*args):
                c.execute('insert into model_requests values(1,?)',(json.dumps({'candidate_options':['A']}),));return {'request_id':1}
            def apply(c,rid):
                c.execute("insert into interactions values(2,2,4,'accepted'),(3,3,2,'accepted'),(4,2,3,'pending')")
                return 'ok'
            gateway=N(create_decision_request=create,import_response=lambda *a:None,apply_model_request=apply)
            rid,opts=native_decision_options(c,gateway,2);self.assertEqual(opts,['A'])
            tracked={};seen=set()
            self.assertEqual(apply_tracked_decision(c,gateway,2,rid,'A','test',tracked),'ok')
            self.assertEqual(tracked,{2:(2,4),4:(2,3)})
            self.assertEqual([(x['id'],a,b) for x,a,b in tracked_social_outcomes(c,seen,tracked)],[(2,2,4)])
            self.assertEqual(list(tracked_social_outcomes(c,seen,tracked)),[])
            self.assertTrue(actors_colocated(c,2,3));self.assertFalse(actors_colocated(c,2,4))
            self.assertFalse(actors_colocated(c,5,99))
            travel=[]
            ecology=N(start_travel=lambda *a,**kw:travel.append((a[2],a[3])))
            start_report_guided_travel(c,ecology,2,7,'rejects',metadata={})
            start_report_guided_travel(c,ecology,2,7,'accepts',metadata={})
            self.assertEqual(travel,[(2,7)])
            options=[dict(map=i,actor=2,status='pending',claim=i) for i in (8,9)]
            self.assertEqual([x['name'] for x in objective_actions(c,2,options,name=lambda o:str(o['map']))],['family','meal','rest','8'])

    def test_testimony_and_mediation_do_not_invent_observation(self):
        with sqlite3.connect(':memory:') as c:
            records=[]
            belief=N(ensure_claim=lambda c,k,s:10,add_claim_evidence=lambda c,i,**kw:records.append(kw) or 11,
                     observe_claim=lambda c,a,i,e:(a,i,e))
            rumor=N(content='unverified',confidence_level=.6)
            self.assertEqual(publish_rumor_claim(c,belief,rumor,'key',2,evidence_kind='testimony',source_actor=1),(10,11,(2,10,11)))
            self.assertEqual(records,[dict(evidence_kind='testimony',summary='unverified',reliability=.6,source_actor_id=1)])
            effects=[]
            rel=N(record_relationship_effect=lambda c,a,b,day,**kw:effects.append((a,b,kw['trust_delta'])))
            self.assertFalse(apply_mediation_relationship_effects(c,rel,(1,2),5,7,('failure','no')))
            self.assertEqual(effects,[])
            self.assertTrue(apply_mediation_relationship_effects(c,rel,(1,2),5,7,('full_success','yes')))
            self.assertEqual(effects,[(1,2,5),(2,1,5)])

    def test_seeded_map_and_worker(self):
        api={'get_map_value':lambda obj,skill:skill,'create_map':lambda obj,room,creator,cartography_lvl:
             N(id=uuid.uuid4().hex,gx=random.random(),gy=room.gy)}
        before=random.getstate()
        a=seeded_cartography(api,1,'room',3,4,100,'abcdef00')
        b=seeded_cartography(api,1,'room',3,4,100,'abcdef00')
        self.assertEqual(vars(a),vars(b));self.assertEqual(random.getstate(),before)
        with TemporaryDirectory() as d:
            p=Path(d)/'worker.py'
            p.write_text("import sys,json\nx=json.load(sys.stdin);print(json.dumps(x))")
            self.assertEqual(historical_aeon_worker(p,{'mission':1},{'rng':2},48),
                             dict(snapshot={'mission':1},rng={'rng':2},tick=48))
            db=Path(d)/'x.db'
            with sqlite3.connect(db) as c:c.execute('create table fixture(x)')
            self.assertNotEqual(database_digest(db),database_digest(db,trailing_newline=True))
