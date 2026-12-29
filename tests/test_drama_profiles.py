import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N

from migration.consolidated.drama_profiles import causal,character_plan,feedback,manor_projection,stack
from rpg_world.characters import historical_drama_recognition


class DramaProfilesTest(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.executescript("""
          create table actors(id,current_location_id);insert into actors values(99,10);
          create table locations(id);insert into locations values(10),(11),(12);
          create table travel_plans(id,status);
          create table calendar(day);insert into calendar values(100);
          create table events(id integer primary key,day,kind,data);
          create table relationships(actor_a_id,actor_b_id,stance);
          insert into relationships values(1,2,-11),(2,1,-20),(1,3,21),(2,3,20);
        """)
        self.claims=[];self.effects=[];self.calls=[];self.advances=[]
        self.arrival=False
        def advance(c,n):
            self.advances.append(n);c.execute('update calendar set day=day+?',(n,))
            if n==1 and self.arrival:
                c.execute("update travel_plans set status='arrived'")
                c.execute('update actors set current_location_id=12 where id=99')
        def log(c,event):
            (day,kind,_,data),kw=event
            self.assertEqual(kw,{'source_actor_id':99,'visibility':'private'})
            return c.execute('insert into events(day,kind,data) values(?,?,?)',(day,kind,data)).lastrowid
        self.sim=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],advance_connection=advance,SimEvent=lambda *a,**k:(a,k),log_event=log)
        self.belief=N(ensure_claim=lambda c,key,summary:self.claims.append((key,summary)) or 3,
                      add_claim_evidence=lambda c,cid,**kw:self.claims.append(kw) or 4,
                      observe_claim=lambda c,*a:self.claims.append(a))
        self.rel=N(record_relationship_effect=lambda c,*a,**kw:self.effects.append((a,kw)))
        def travel(c,actor_kind,actor,target):
            self.assertEqual((actor_kind,actor,target),('actor',99,12))
            return c.execute("insert into travel_plans values(5,'active')").rowcount+4
        self.eco=N(find_route_path=lambda c,a,b:b==12,start_travel=travel)
        self.keys=('_excavate_rivalries','_excavate_asymmetric_friendships')
        self.recognize=lambda c:{self.keys[0]:[[1,2]],self.keys[1]:[]}
        self.report='grumbling'
        def headless(seed,year,months,fixed_rent):
            self.assertEqual((seed,year,months),(7,1379,3))
            return N(w=N(active_households=lambda:[N(unrest=.2,hunger=.3),N(unrest=.4,hunger=.1)],manor=N(reeve_report={'lines':[self.report]}),events=[1]))
        self.headless=headless
        self.intel=True;self.correct=True;self.success=True
        def worker(mode,value):
            self.calls.append((mode,value))
            if mode=='spy':return {'rewards':{'intel_gathered':self.intel},'result':1 if self.intel else 0}
            if mode=='map':return {'correct':self.correct}
            return {'resolution':['full_success' if self.success else 'failure']}
        self.worker=worker
        self.plan=lambda m,available: ['travel'] if m['correct'] and available else []

    def test_historical_projection_keeps_order_and_thresholds(self):
        class Recognizer:
            def __init__(inner,w):
                inner.p={x.id:x for x in w.town.residents}
                self.assertEqual([x.id for x in inner.p[1].friends],[3])
                self.assertEqual(inner.p[2].friends,[])
                self.assertTrue(inner.p[1].dislikes(inner.p[2]))
                self.assertFalse(inner.p[3].dislikes(inner.p[1]))
            def _excavate_rivalries(inner):
                return [N(subjects=(inner.p[2],inner.p[1])),N(subjects=(inner.p[1],inner.p[2]))]
            def _excavate_asymmetric_friendships(inner):
                return [N(subjects=(inner.p[3],inner.p[1]))]
        self.assertEqual(historical_drama_recognition(self.c,Recognizer),
                         {self.keys[0]:[[1,2],[1,2]],self.keys[1]:[[1,3]]})

    def test_fixture_plan_and_route_gate(self):
        for available in (False,True):
            def view(*a):
                self.assertEqual(a[0:2],('99',0))
                self.assertEqual(a[2],{'nourishment':35,'rest':100})
                self.assertEqual(a[3]['route:shop']['value']['open'],available)
                return 'view'
            def choose(v):
                self.assertEqual(v,'view')
                return {'selected':{'steps':[{'recipe':'travel'}]}}
            person=lambda a:{'condition':{},'preferences':{},'competencies':{'recipes':[]},'routine':{}}
            self.assertEqual(character_plan({'correct':True},available,lambda:N(choose=choose),view,person,lambda *a:a),['travel'])

    def run_causal(self):
        return causal(self.c,'high',2,self.headless,self.sim,self.rel,self.belief,self.eco,self.recognize,self.worker,self.plan)

    def test_calm_report_no_investigation_even_with_unrest(self):
        self.report='calm'
        r=self.run_causal()
        self.assertEqual([x['kind'] for x in r['events']],['manor_report','no_investigation','drama_recognition'])
        self.assertEqual(self.calls,[])
        self.assertEqual(self.claims,[])
        self.assertEqual(self.advances,[67])
        self.assertEqual(r['events'][-1]['day'],167)

    def test_failed_intel_blocks_map_and_travel(self):
        self.intel=False
        r=self.run_causal()
        self.assertEqual(self.calls,[('spy',2.5)])
        self.assertEqual(self.advances,[7])
        self.assertEqual(self.claims,[])
        self.assertEqual(r['events'][-2]['kind'],'investigation_result')

    def test_failed_map_blocks_travel(self):
        self.correct=False
        r=self.run_causal()
        self.assertEqual(self.calls,[('spy',2.5),('map',100)])
        self.assertEqual(self.claims[0][0],'manor-investigation:high')
        self.assertEqual(r['events'][-2]['kind'],'character_plan')
        self.assertEqual(r['events'][-2]['data'],[])
        self.assertEqual(self.effects,[])

    def test_successful_arrival_and_event_lineage(self):
        self.arrival=True
        r=self.run_causal()
        self.assertEqual(self.calls,[('spy',2.5),('map',100),('social',4)])
        self.assertEqual(self.advances,[7,1])
        self.assertEqual(self.effects[0][0],(140,99,108))
        self.assertEqual(self.effects[0][1]['trust_delta'],5)
        ids=[x['id'] for x in r['events']]
        self.assertEqual([x['parent'] for x in r['events']],[None]+ids[:-1])
        self.assertEqual(self.c.execute('select current_location_id from actors where id=99').fetchone()[0],12)

    def test_travel_limit_and_no_mediation_without_arrival(self):
        r=self.run_causal()
        self.assertEqual(self.advances,[7]+[1]*60)
        self.assertEqual(r['events'][-2]['data'],{'status':'active','location':10})
        self.assertEqual(self.effects,[])
        self.assertNotIn(('social',4),self.calls)

    def test_stack_is_unconditional_and_preserves_negative_effect(self):
        self.report='calm';self.intel=False;self.success=False
        r=stack(self.c,'high',manor_projection(self.headless,2),1,self.sim,self.rel,self.belief,self.recognize,self.worker,self.plan)
        self.assertEqual(self.calls[1:],[('map',1),('social',1)])
        self.assertAlmostEqual(self.calls[0][1],4)
        self.assertEqual(self.effects[0][1]['stance_delta'],-4)
        self.assertEqual(self.effects[0][1]['trust_delta'],-2)
        self.assertEqual(r['drama_before'],{self.keys[0]:1,self.keys[1]:0})
        self.assertEqual(r['manor']['hungry'],1)
        self.assertEqual(self.advances,[])

    def test_feedback_policy_learning_and_month(self):
        for success,expected in ((True,'CONCEDE'),(False,'NO_ACTION')):
            with self.subTest(success=success), TemporaryDirectory() as d:
                self.success=success
                w=N(active_households=lambda:[N(unrest=.3)],manor=N(fixed_rent=2,rent_level=2),t=3,grievance_weight=lambda x:2)
                eng=N(w=w,month=lambda:setattr(w,'t',w.t+1))
                opts=[]
                def resolve(w,choices):
                    self.assertIsNone(w.manor.fixed_rent)
                    opts.extend(choices)
                observations=[]
                def observe(**kw):
                    observations.append(kw);return N(predicted_value=.7 if success else .3)
                def save(path,overwrite):Path(path).write_text('test memory')
                file=Path(d)/'memory.json'
                r=feedback(self.c,eng,N(observe=observe,save=save),file,4 if success else 1,self.sim,lambda w:[{'action':'CONCEDE'},{'action':'NO_ACTION'}],resolve,N(POSITIVE='pos',NEGATIVE='neg'),self.worker)
                self.assertEqual(opts,[{'action':expected}])
                self.assertEqual(observations[0]['outcome_valence'],'pos' if success else 'neg')
                self.assertEqual(observations[0]['event_signature'],'manor_mediation')
                self.assertEqual(r['after']['month'],4)
                self.assertEqual(r['events'][0]['parent'],195)
                self.assertEqual(r['events'][3]['parent'],r['events'][2]['id'])
                self.assertTrue(file.exists())
                self.assertEqual(self.advances[-1],30)
