"""Routine discovery verification."""
from rpg_world.characters import persist_memory
import contextlib
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from types import SimpleNamespace as N
from tests.scenarios.discovery_profiles import (charcoal, charcoal_trade, decision_sweep,
    health_chain, health_adaptation, religion_chain, smelting, experiment_outcome)
from rpg_world.state import digest
from tests.fixtures import Memory
import dataclasses
from tests.scenarios.discovery_profiles import (dream,experiment_scores,experiment_check,
    fire,checkpoint,reload_checkpoint,story)
from rpg_world.state import sha
import subprocess
import tempfile
from tests.scenarios.discovery_profiles import native_care,native_health_decision,health_replan
from rpg_world.characters import historical_health_scores
from tests.scenarios.discovery_profiles import provenance_case,aging_input,AGE_YEARS,YEAR_SECONDS
from rpg_world.economy import advance_material_aging,material_aging_checkpoint,persist_material_aging
from rpg_world.upstream import material_aging_worker

# Discovery consequences
class DiscoveryConsequencesTest(unittest.TestCase):
    def setUp(self):
        c=self.c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
        self.addCleanup(c.close)
        c.executescript("""
        create table calendar(day);insert into calendar values(301);
        create table civilian_enterprises(id integer primary key,name,location_id,cash);
        create table market_goods(id integer primary key,good_key,name,category,base_price,unit);
        insert into market_goods values(4,'wood','Wood','material',1,'unit');
        create table commercial_stock(id integer primary key,enterprise_id,good_id,location_id,quantity);
        create table craft_production_orders(id integer primary key,status,completed_day,next_review_day,blocked_reason);
        create table craft_input_reservations(order_id,quantity_consumed);
        create table craft_output_lots(order_id,quantity);
        create table merchant_trade_contracts(id integer primary key,status);
        create table health_conditions(id integer primary key,actor_id,label,severity,status);
        create table psychological_conditions(actor_id,condition_family,severity,status,source_ref_id);
        create table disabilities(actor_id,label,status);
        create table religious_obligations(id integer primary key,status,fulfilled_day,due);
        create table religious_observance_instances(observance_id,day);
        create table social_reputation(subject_kind,subject_id,domain,value);
        """)
        self.calls=[];self.dreams=[];self.rolls=[];self.health_calls=[];self.score_calls=[];self.behavior=[];self.observance_due=None
        self.target=3;self.input=[];self.out_good=None;self.available=True
        self.notice=True;self.roll_success=True
        def sim_day(c):return c.execute('select day from calendar').fetchone()[0]
        def advance(c,n):
            self.assertGreaterEqual(n,0);self.calls.append(('advance',n));c.execute('update calendar set day=day+?',(n,))
            day=sim_day(c)
            for oid,due in c.execute("select id,next_review_day from craft_production_orders where status='in_progress'").fetchall():
                if day>=due:
                    c.execute("update craft_production_orders set status='completed',completed_day=? where id=?",(day,oid))
                    c.execute('insert into craft_output_lots values(?,?)',(oid,self.target))
            if self.observance_due is not None:
                for when in range(self.observance_due,day+1,7):
                    if when>day-n:c.execute('insert into religious_observance_instances values(1,?)',(when,))
                c.execute("update religious_obligations set status='neglected' where status='pending' and due<?",(day,))
            c.execute("update health_conditions set severity=max(0,severity-?),status=case when severity-?<=0 then 'recovered' else status end",(n,n))
        simulation=N(current_day=sim_day,advance_connection=advance)
        def enterprise(c,name,kind,location_id,cash,owner_actor_id=None):
            self.calls.append(('enterprise',name,kind,location_id,cash,owner_actor_id))
            return c.execute('insert into civilian_enterprises(name,location_id,cash) values(?,?,?)',(name,location_id,cash)).lastrowid
        def recipe(c,key,name,good,**kw):
            self.input.clear();self.out_good=good;self.calls.append(('recipe',key,name,kw));return 11
        def ingredient(c,r,material,group_key,units_per_batch):
            self.input.append((material,group_key,units_per_batch));self.calls.append(('input',material,group_key,units_per_batch))
        def site(c,ent,good,**kwargs):
            self.ent=ent;self.calls.append(('site',kwargs));return 12
        def order(c,site,qty,recipe_id):
            self.target=qty;self.calls.append(('order',qty,recipe_id))
            return c.execute("insert into craft_production_orders(status,next_review_day) values('pending',?)",(sim_day(c)+3,)).lastrowid
        def process(c,oid,day):
            # Only the test double's material sufficiency, not a native-craft claim.
            have={row[0]:row[1] for row in c.execute('select good_id,quantity from commercial_stock where enterprise_id=?',(self.ent,))}
            if not all(have.get(g,0)>=units for g,_,units in self.input):
                c.execute("update craft_production_orders set status='blocked',blocked_reason='missing material' where id=?",(oid,));return
            c.execute("update craft_production_orders set status='in_progress' where id=?",(oid,))
            for g,_,units in self.input:c.execute('insert into craft_input_reservations values(?,?)',(oid,units))
        def stock(c,ent,loc,g,qty,day):
            self.calls.append(('stock',g,qty));return c.execute('insert into commercial_stock(enterprise_id,good_id,location_id,quantity) values(?,?,?,?)',(ent,g,loc,qty)).lastrowid
        civilian=N(create_enterprise=enterprise,add_production_site=site)
        craft=N(create_recipe=recipe,add_recipe_input=ingredient,bind_recipe_to_site=lambda c,s,r:self.calls.append(('bind',s,r)),create_production_order=order,process_order=process)
        agriculture=N(_stock_upsert=stock)
        def world(seed,population):
            w=N(day=0,agents=[N(id='fixture',traits={},stress=8)])
            def intervene(**kw):
                self.assertEqual((seed,population),(1947,2));self.assertEqual(w.agents[0].traits,{'discipline':1.,'risk_tolerance':1.})
                self.dreams.append(kw);w.strength=kw['strength']
            w.create_intervention=intervene;w.resolve_interventions=lambda:[N(noticed=self.notice and w.strength>=1,interpretation='test')]
            return w
        def score(ch,w,action):
            self.score_calls.append((ch,w,action))
            if 'train' in ch['activity_preferences']:
                v=ch['activity_preferences']['train']
                score=50 if action['name']=='family' else v-39+ch['needs']['hunger']
            else:
                score=ch['activity_preferences']['socialize'] if action['name']=='expedition' else 50
            return {'action':action['name'],'score':score}
        def check(state,action,ctx):
            self.rolls.append((state,action,ctx))
            return {'degree':'success' if self.roll_success else 'failure','roll':15 if self.roll_success else 3}
        def encounter(data):
            known={x['id'] for x in data['player']['knowledge']}
            return [e for e in data['encounters'] if e['conditions'][0]['fact_id'] in known]
        def injury(c,a,kind,label,**kw):
            self.health_calls.append((a,kind,label,kw))
            return c.execute("insert into health_conditions(actor_id,label,severity,status) values(?,?,?,'active')",(a,label,kw['severity'])).lastrowid
        def stress(c,a,family,**kw):
            return c.execute("insert into psychological_conditions values(?,?,?,'active',?)",(a,family,kw['burden'],kw['source_ref_id']))
        health=N(add_condition=injury,refresh_health_profile=lambda c,a:self.health_calls.append(('refresh',a)),build_health_packet=lambda c,a:{'functional_capacity':100-(c.execute('select max(severity) from health_conditions where actor_id=?',(a,)).fetchone()[0] or 0)})
        psych=N(record_psychological_stressor=stress)
        self.api=N(simulation=simulation,civilian=civilian,craft=craft,agriculture=agriculture,World=world,
                   score_self_directed_action=score,evaluate_action=check,make_context=lambda state,actor,seed:(actor,seed),
                   check_encounters=encounter,Valence=N(POSITIVE='pos',NEGATIVE='neg'),health=health,psych=psych)
        self.g=N(match=lambda materials,known:'charcoal' if materials==['wood'] and known==['fire'] else None)

    def memory(self,value=.8):
        n=Memory();n.value=value;return n

    def test_charcoal_production_gates(self):
        for name,wood,seed,roll,noticed,value,expect in (
            ('success',10,5,True,True,.8,True),('missing',0,5,True,True,.8,False),
            ('failed_roll',10,2,False,True,.8,False),('unnoticed',10,5,True,False,.8,False),
            ('declined',10,5,True,True,.2,False)):
            with self.subTest(name=name):
                self.c.execute('begin immediate');self.calls.clear();self.input.clear();self.rolls.clear()
                self.notice=noticed;self.roll_success=roll
                n=self.memory(value);r,ok=charcoal(self.c,name,wood,seed,self.g,self.api,n)
                self.assertEqual(ok,expect);self.assertEqual(len(self.rolls),1);self.assertEqual(self.rolls[0][2],('a',seed))
                self.assertEqual(r['encounters'],['charcoal_lesson'] if expect else [])
                self.assertEqual(self.c.execute('select count(*) from craft_production_orders').fetchone()[0],int(expect))
                self.assertEqual(r['day'],304 if expect else 301)
                self.assertEqual(experiment_outcome(n,self.api.Valence,ok),.8 if expect else .2)
                if expect:
                    self.assertEqual(self.input,[(4,'wood',2)]);self.assertEqual(r['produced'],3)
                    self.assertEqual(r['order'],{'status':'completed','completed_day':304})
                    self.assertIn(('advance',3),self.calls)
                    self.assertIn(('recipe','test-charcoal','Charcoal',{}),self.calls)
                self.c.rollback()

    def test_smelting_retains_missing_fuel_and_null_totals(self):
        for name,expected in [('bellows','completed'),('missing_fuel','blocked')]:
            with self.subTest(name=name):
                self.c.execute('begin immediate');self.input.clear();self.calls.clear()
                r=smelting(self.c,dict(name=name,iron=2,fuel=4,ore=5),self.api)
                self.assertEqual(r['order']['status'],expected)
                self.assertIn(('recipe','lab-smelt','Smelt hematite',{'output_quantity':2}),self.calls)
                self.assertEqual(r['produced'],2 if expected=='completed' else 0)
                self.assertEqual(r['consumed'],9 if expected=='completed' else 0)
                self.assertEqual(self.api.simulation.current_day(self.c),304)
                self.c.rollback()

    def test_charcoal_trade_and_followup_thresholds(self):
        for v in (.2,.5,.8):
            r=decision_sweep(self.memory(v),self.api.score_self_directed_action)
            self.assertEqual(len(r['scores']),41)
            self.assertEqual(r['first_accept'],next((h for h in range(20,61) if 100*v-39+h>50),None))
        c=self.c
        c.execute("insert into market_goods values(5,'test-charcoal','Charcoal','material',2,'unit')")
        c.execute("insert into civilian_enterprises values(1,'Test charcoal workshop',15,100)")
        c.execute("insert into commercial_stock values(1,1,5,15,3)")
        def offer(c,seller,stock,qty,price):
            self.assertEqual((seller,stock,qty,price),(1,1,2,4));return 1
        def contract(c,buyer,offer,qty):
            self.assertEqual((buyer,offer,qty),(2,1,2));return c.execute("insert into merchant_trade_contracts(status) values('pending')").lastrowid
        def dispatch(c,contract):
            c.execute("update merchant_trade_contracts set status='fulfilled' where id=?",(contract,))
            c.execute("update civilian_enterprises set cash=cash+8 where id=1")
            c.execute("update civilian_enterprises set cash=cash-8 where id=2")
            c.execute("update commercial_stock set quantity=quantity-2 where id=1")
            c.execute("insert into commercial_stock values(2,2,5,15,2)")
        self.api.merchant=N(create_trade_offer=offer,create_trade_contract=contract,dispatch_trade_contract=dispatch)
        r=charcoal_trade(c,self.api)
        self.assertEqual((r['initial_stock'],r['status'],r['cash_before'],r['cash_after']),(3,'fulfilled',200,200))
        self.assertEqual(r['stocks'],[[1,1],[2,2]])

    def test_expedition_health_and_learning(self):
        for name,seed,strength,roll,value,injured,attempted in (
            ('success',5,1.,True,.8,False,True),('injury',2,1.,False,.8,True,True),
            ('missed',5,.1,True,.8,False,False),('declined',5,1.,True,.2,False,False)):
            with self.subTest(name=name):
                self.calls.clear();self.rolls.clear();self.health_calls.clear()
                self.roll_success=roll;n=self.memory(value)
                before=digest(self.c);self.c.execute('begin immediate')
                r=health_chain(self.c,name,seed,strength,self.api,n)
                self.assertEqual('after' in r,attempted)
                self.assertEqual(len(n.history),int(attempted))
                self.assertEqual([x['day'] for x in r['timeline']],[301,315,331,361])
                self.assertEqual(bool(r['timeline'][0]['conditions']),injured)
                self.assertEqual(bool(r['timeline'][0]['psych']),injured)
                self.assertEqual(self.calls,[('advance',14),('advance',16),('advance',30)])
                if injured:
                    self.assertEqual(r['next_choice'],'family')
                    self.assertEqual(self.health_calls[0][3]['capacity_impact'],50)
                    self.assertEqual(r['timeline'][-1]['conditions'][0]['severity'],20)
                    self.assertEqual(self.c.execute('select source_ref_id from psychological_conditions').fetchone()[0],self.c.execute('select id from health_conditions').fetchone()[0])
                self.c.rollback();self.assertEqual(digest(self.c),before)

    def test_health_adaptation_seed_sweep_and_days(self):
        self.c.execute('update calendar set day=158');self.c.commit()
        for branch in ('control','injured'):
            with self.subTest(branch=branch):
                self.c.execute('begin immediate');self.rolls.clear();self.score_calls.clear()
                r=health_adaptation(self.c,branch,self.api)
                self.assertEqual([x['day'] for x in r['timeline']],[158,172,188,218])
                self.assertEqual(len(self.rolls),800)
                for i in range(4):
                    self.assertEqual([x[2] for x in self.rolls[i*200:(i+1)*200]],[('645',s) for s in range(200)])
                    self.assertTrue(all(x[1]['roll']['equation']==f"1d20+{r['timeline'][i]['bonus']}" for x in self.rolls[i*200:(i+1)*200]))
                self.assertEqual(r['timeline'][0]['choice'],'stay' if branch=='injured' else 'expedition')
                self.c.rollback()

    def test_religious_observed_neglected_missed(self):
        def obligation(c,label,**kw):
            self.assertEqual(kw['reputation_stakes'],20)
            return c.execute("insert into religious_obligations(status,due) values('pending',?)",(kw['due_day'],)).lastrowid
        def observance(c,tradition,label,**kw):
            self.assertEqual((kw['recurrence_days'],kw['location_id']),(7,15));self.observance_due=kw['due_day'];return 1
        def fulfill(c,oid):c.execute("update religious_obligations set status='fulfilled',fulfilled_day=? where id=?",(self.api.simulation.current_day(c),oid))
        self.api.religion=N(set_affiliation=lambda *a,**kw:self.behavior.append(kw),add_obligation=obligation,add_observance=observance,fulfill_obligation=fulfill)
        for branch,strength,do,status in [('observed',1.,True,'fulfilled'),('neglected',1.,False,'neglected'),('missed',.1,False,None)]:
            with self.subTest(branch=branch):
                self.observance_due=None;self.c.execute('begin immediate')
                r=religion_chain(self.c,branch,strength,do,self.api)
                self.assertEqual(r['obligation']['status'] if r['obligation'] else None,status)
                self.assertEqual(r['observance_days'],[306,313,320,327] if status else [])
                self.assertEqual(self.api.simulation.current_day(self.c),331)
                if do:self.assertEqual(r['obligation']['fulfilled_day'],306)
                self.c.rollback()


    def test_charcoal_cli_copies_sources_and_writes_branch_memory(self):
        from tests.scenarios import discovery_profiles as profile
        with TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'base.db';memory=root/'prior.json';output=root/'charcoal'
            with contextlib.closing(sqlite3.connect(source)) as c:self.c.backup(c)
            self.memory().save(memory,True)
            before=source.read_bytes();memory_before=memory.read_bytes()
            prior_env=os.environ.get('CAERNESS_DB_PATH')
            def connect():
                c=sqlite3.connect(os.environ['CAERNESS_DB_PATH']);c.row_factory=sqlite3.Row;return c
            self.api.db=N(connect=connect);self.api.NAc=Memory
            self.api.evaluate_action=lambda state,action,ctx:{'degree':'success' if ctx[1]==5 else 'failure','roll':15 if ctx[1]==5 else 3}
            argv=['discovery_profiles.py','--profile','charcoal','--source',tmp,'--database',str(source),
                  '--output',str(output),'--genesis-config',tmp,'--memory',str(memory)]
            with patch.object(profile,'load_api',return_value=self.api),patch.object(profile,'load_graph',return_value=self.g),patch.object(sys,'argv',argv),patch.object(sys,'path',sys.path.copy()),contextlib.redirect_stdout(io.StringIO()):
                profile.main()
            self.assertEqual(os.environ.get('CAERNESS_DB_PATH'),prior_env)
            self.assertEqual(source.read_bytes(),before);self.assertEqual(memory.read_bytes(),memory_before)
            results=json.loads((output/'results.json').read_text())
            self.assertEqual([r['memory_after'] for r in results],[.8,.2,.2])
            for result in results:
                name=result['name'];value=json.loads((output/f'{name}.memory.json').read_text())['value']
                self.assertEqual(value,result['memory_after'])
                with contextlib.closing(sqlite3.connect(output/f'{name}.db')) as c:
                    self.assertEqual(c.execute('select count(*) from craft_production_orders').fetchone()[0],int(name=='success'))
            with patch.object(sys,'argv',argv),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(FileExistsError):profile.main()

# Discovery profiles
@dataclasses.dataclass
class Belief:
    stance:str='accepts'
    def as_dict(self):return dataclasses.asdict(self)




class DiscoveryProfilesTest(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close)
        self.c.executescript('''
        create table calendar(day);insert into calendar values(301);
        create table events(id integer primary key,day,kind,data,actor);
        create table opportunity_proposals(id integer primary key,status);
        create table locations(id,notes);
        create table integration_checkpoint(payload text not null); create table explore_memory(actor integer primary key,memory blob not null,sha256 text not null);
        create table integration_receipts(event_key primary key,day,result);
        ''')
        self.claims=[];self.observed=[];self.dreams=[];self.rolls=[];self.scores=[];self.match=[];self.know=[];self.religion=[];self.health=[];self.trust=0
        self.noticed=True;self.success=True;self.path=[(1,0)];self.decisions={}
        def log(c,event):
            args,kw=event;self.assertEqual(kw['visibility'],'private')
            return c.execute('insert into events(day,kind,data,actor) values(?,?,?,?)',(args[0],args[1],args[3],kw['source_actor_id'])).lastrowid
        sim=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],
              advance_connection=lambda c,n:c.execute('update calendar set day=day+?',(n,)),
              SimEvent=lambda *a,**kw:(a,kw),log_event=log)
        def claim(c,key,text,**kwargs):
            self.claims.append((key,text,kwargs));return len(self.claims)
        belief=N(ensure_claim=claim,add_claim_evidence=lambda c,cid,**kw:cid,
                 observe_claim=lambda c,*args:self.observed.append(args) or Belief())
        def world(seed,population):
            self.assertEqual((seed,population),(1947,2))
            w=N(day=0,agents=[N(id='fixture',traits={},stress=9)])
            def intervention(**kw):
                self.assertEqual(w.agents[0].traits,{'discipline':1.,'risk_tolerance':1.})
                self.assertEqual(w.agents[0].stress,0)
                self.dreams.append((w.day,kw))
                w.strength=kw['strength']
            w.create_intervention=intervention
            w.resolve_interventions=lambda:[N(noticed=self.noticed and w.strength>=1,interpretation='fixture')]
            return w
        def check(state,action,context):
            self.rolls.append((state,action,context))
            self.assertEqual(action['roll']['equation'],'1d20')
            return {'degree':'success' if self.success else 'failure','roll':15 if self.success else 2,'natural':15 if self.success else 2}
        def score(ch,w,action):
            self.scores.append((ch,w,action))
            return {'action':action['name'],'score':50 if action['name']=='family' else ch['activity_preferences']['train']+1}
        def match(materials,known):
            self.match.append((materials,known));return 'fire' if materials==['flint','wood'] else None
        def encounters(data):
            known={x['id'] for x in data['player']['knowledge']};self.know.append(known)
            return [x for x in data['encounters'] if x['conditions'][0]['fact_id'] in known]
        self.g=N(match=match)
        self.api=N(simulation=sim,belief=belief,World=world,NAc=Memory,Valence=N(POSITIVE='pos',NEGATIVE='neg'),
                   score_self_directed_action=score,evaluate_action=check,make_context=lambda s,a,k:(a,k),
                   is_narration_grounded=lambda text,rolls:str(rolls[0]) in text,check_encounters=encounters)

    def test_dream_epoch_and_exact_mechanics(self):
        dream(self.api.World,'mastering fire',1.,301,explicit_previous=True)
        self.assertEqual(self.dreams[0][0],300)
        scores=experiment_scores(self.api.score_self_directed_action,301,60,50,False)
        self.assertEqual([k for k,_ in scores],['family'])
        experiment_check(self.api.evaluate_action,self.api.make_context,'142',5)
        self.assertEqual(self.rolls[-1][2],('142',5))
        self.assertEqual(self.rolls[-1][0]['entities'],{'142':{'properties':{},'tags':[]}})

    def test_fire_branches(self):
        cases=[('weak',.1,True,['flint','wood'],True,False),
               ('negative',1.,False,['flint','wood'],True,False),
               ('missing',1.,True,['flint'],True,False),
               ('failed',1.,True,['flint','wood'],False,False),
               ('positive',1.,True,['flint','wood'],True,True)]
        for name,strength,positive,materials,success,known in cases:
            with self.subTest(name=name):
                self.success=success;self.claims.clear();self.rolls.clear()
                n=Memory();r=fire(self.c,name,strength,positive,materials,self.g,self.api,n)
                self.assertEqual(r['encounters'],['fire_lesson'] if known else [])
                self.assertEqual(len(self.claims),int(known))
                expected_choice='experiment' if strength==1 and positive else 'family'
                self.assertEqual(r['choice'],expected_choice)
                self.assertEqual(len(n.history),21 if expected_choice=='experiment' else 20)
                self.assertEqual(len(self.rolls),int(expected_choice=='experiment' and materials==['flint','wood']))
                if self.rolls:
                    self.assertTrue(r['fabricated_rejected'])
                    self.assertTrue(r['grounded'])
                if known:self.assertEqual(self.claims[0][0],'experiment:fire')

    def test_checkpoint_persists_and_reloads_memory_and_receipt(self):
        old=b'{"value":0.5}';self.c.execute('insert into integration_checkpoint values(?)',(json.dumps({'prior':1}),));persist_memory(self.c,142,old);self.c.commit()
        with TemporaryDirectory() as d:
            path=Path(d);before=digest(self.c);self.c.execute('begin immediate')
            r,s=checkpoint(self.c,1.,path,self.g,self.api)
            self.assertTrue(r['success']);self.assertEqual(r['expectation'],.8)
            self.assertEqual(s['prior'],1);self.assertEqual(self.claims[0][0],'experiment:fire:142')
            self.assertEqual(self.c.execute('select * from integration_receipts').fetchone(),('discovery:301',301,'discovery'))
            reload_checkpoint(self.c,r,s,path,self.api)
            self.c.rollback();self.assertEqual(digest(self.c),before)
            self.c.execute("update explore_memory set sha256='bad' where actor=142")
            with self.assertRaises(AssertionError):checkpoint(self.c,1.,path,self.g,self.api)

    def test_checkpoint_weak_and_failed_roll_do_not_create_claim(self):
        b=b'{"value":0.5}';self.c.execute('insert into integration_checkpoint values(?)',(json.dumps({'prior':1}),));persist_memory(self.c,142,b);self.c.commit()
        for strength in (.1,1.):
            with self.subTest(strength=strength), TemporaryDirectory() as d:
                self.success=False
                self.c.execute('begin immediate')
                r,s=checkpoint(self.c,strength,Path(d),self.g,self.api)
                self.assertFalse(r.get('success',False));self.assertNotIn('belief',r)
                self.assertEqual(self.claims,[])
                reload_checkpoint(self.c,r,s,Path(d),self.api);self.c.rollback()

    def test_story_clue_and_no_clue(self):
        @dataclasses.dataclass
        class Room: code:str='fixture'
        class Rumor:
            def __init__(self,content,*a,**kw):self.content=content;self.confidence_level=kw['confidence_level']
            def spread(self,sender,recipient,mutation_chance):
                assert (sender,recipient,mutation_chance)==('140','99',1);return self
            def decay(self,age):self.confidence_level-=.4
        def inference(state,player,tick):
            self.assertEqual((player,tick),('player',1))
            return [N(fact_id='diversion',model_dump=lambda mode:{'fact_id':'diversion'})] if 'ledger' in state.player_known_facts else []
        def adjust(c,a,b,d,trust_delta):self.trust+=trust_delta
        def health(c,*a,**kw):self.health.append((a,kw));return 7
        def proposal(c,*a,**kw):return c.execute("insert into opportunity_proposals(status) values('draft')").lastrowid
        self.api.opportunity=N(create_proposal=proposal,present_proposal=lambda c,pid:c.execute("update opportunity_proposals set status='presented' where id=?",(pid,)))
        self.api.Rumor=Rumor
        self.api.note_perception=lambda mind,*args:'observed'
        self.api.stale_belief=lambda *a:True
        self.api._astar=lambda cost,start,goal:self.path
        self.api.generate_dungeon_instance=lambda *a:N(rooms=[Room()])
        self.api.DungeonTheme=N(EMBER_VAULT='ember');self.api.DungeonDifficulty=N(NORMAL='normal')
        self.api.build_demo_world=lambda:N(player_id='player')
        self.api.Fact=N;self.api.FactInferenceRule=N;self.api.MysteryGraph=N(infer_events=inference)
        self.api.tally=lambda s,g,v:'adopted' if v.votes['99']=='yes' else 'rejected'
        self.api.religion=N(set_affiliation=lambda *a,**kw:self.religion.append(kw),add_obligation=lambda *a,**kw:self.religion.append(kw))
        self.api.relationships=N(relationship_view=lambda *a:{'trust':self.trust},adjust_relationship=adjust)
        self.api.health=N(add_condition=health)
        layout={'tiles':[[8,8]],'entry_x':0,'entry_y':0}
        self.c.execute('insert into locations values(134,?)',(json.dumps(layout),));self.c.commit()
        for branch in ('clue','no_clue'):
            with self.subTest(branch=branch):
                self.c.execute('begin immediate');self.claims.clear();self.trust=0;n=Memory()
                r=story(self.c,branch,{'reports':[{'identity_confidence':.4}]},[{'phase':'SYMPTOMATIC'}],{'location':134},{'rows':[{'actor':99,'kind':'storage','goal':[1,0]}]},N(id='C1',qty=3,reward=10),lambda:self.g,self.api,n)
                clue=branch=='clue'
                self.assertEqual(r['inferred'],['diversion'] if clue else [])
                self.assertEqual(r['vote'],'adopted' if clue else 'rejected')
                self.assertEqual(r['proposal_status'],'presented' if clue else 'draft')
                self.assertEqual(r['encounters'],['recovery','fire_lesson'] if clue else [])
                self.assertEqual(r['day'],308);self.assertEqual(r['condition'],7)
                self.assertEqual(len(n.history),20)
                self.assertEqual('story:ledger' in [x[0] for x in self.claims],clue)
                self.assertEqual(r['path_steps'],1)
                self.c.rollback()
        self.c.execute('begin immediate');self.path=[]
        with self.assertRaises(AssertionError):
            story(self.c,'clue',{'reports':[{'identity_confidence':.4}]},[],{'location':134},{'rows':[{'actor':99,'kind':'storage','goal':[1,0]}]},N(id='C1',qty=3,reward=10),lambda:self.g,self.api,Memory())
        self.c.rollback()
        self.assertEqual(self.c.execute('select count(*) from opportunity_proposals').fetchone()[0],0)

# Native health profiles
ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/'tests/scenarios/discovery_profiles.py'

HEALTH="""
import json
def build_health_packet(c,actor):
    cap,stamina=c.execute('select capacity,stamina from profiles where actor=?',(actor,)).fetchone()
    return dict(functional_capacity=cap,stamina_capacity=stamina,conditions=[
        {'label':r[0],'severity':r[1]} for r in c.execute('select label,severity from health_conditions where actor_id=?',(actor,))])
def add_treatment(c,actor,kind,*,condition_id,quality,adherence,end_day):
    assert (actor,kind,condition_id,quality,adherence,end_day)==(99,'rest',17,80,80,120)
    return c.execute('insert into treatments(actor,kind,condition_id,quality,adherence,end_day) values(?,?,?,?,?,?)',
        (actor,kind,condition_id,quality,adherence,end_day)).lastrowid
def _care_location(c,actor):
    return c.execute('select location from profiles where actor=?',(actor,)).fetchone()[0]
def create_care_site(c,key,name,*,location_id,quality,capacity_per_day,metadata):
    assert (key,name,location_id,quality,capacity_per_day)==('test:clinic','Test clinic',15,80,2)
    assert metadata=={'aggregate_provider_domains':{'medicine':80}}
    return c.execute('insert into care_sites(key,name,location,quality,capacity,metadata) values(?,?,?,?,?,?)',
        (key,name,location_id,quality,capacity_per_day,json.dumps(metadata))).lastrowid
def request_care(c,actor,cid,site_id):
    assert (actor,cid)==(99,17)
    return c.execute("insert into health_care_requests(actor_id,condition_id,site_id,status) values(?,?,?,'pending')",
                     (actor,cid,site_id)).lastrowid
"""

SIMULATION="""
def current_day(c):return c.execute('select day from calendar').fetchone()[0]
def advance_connection(c,n):
    day=current_day(c)
    assert n>=0
    c.execute('update calendar set day=day+?',(n,))
    if c.execute("select 1 from health_care_requests where status='pending'").fetchone():
        c.execute("update health_care_requests set status='treated',treated_day=?,delay_days=1",(day+1,))
        c.execute("insert into interactions(proposer_actor_id,status,interaction_type,resolution_summary) values(99,'completed','care','Treated')")
    rest=c.execute('select end_day from treatments where actor=99').fetchone()
    rate=1
    bonus=2*n if c.execute("select 1 from health_care_requests where status='treated'").fetchone() else 0
    if rest:bonus+=max(0,min(day+n,rest[0])-day)
    gain=n*rate+bonus
    c.execute('update profiles set capacity=min(capacity+?,100),stamina=min(stamina+?,100) where actor=99',(gain,gain))
    c.execute('update health_conditions set severity=max(0,severity-?) where actor_id=99',(gain,))
"""
GATEWAY="""
import json
def set_model_config(c,packet_dir):
    c.execute('insert into gateway_config values(?)',(packet_dir,))
def create_decision_request(c,actor,mode,provider):
    assert (actor,mode,provider)==(99,'ACTIVE','chatgpt')
    opts=[dict(candidate_key='rest',action_kind='hold_position',utility_hint=1),
          dict(candidate_key='request',action_kind='social_request',utility_hint=3),
          dict(candidate_key='chat-low',action_kind='talk',utility_hint=4),
          dict(candidate_key='chat-high',action_kind='talk',utility_hint=8)]
    rid=c.execute('insert into model_requests(input_json) values(?)',(json.dumps(dict(candidate_options=opts)),)).lastrowid
    return {'request_id':rid}
def import_response(c,rid,raw):
    response=json.loads(raw)
    assert response['request_id']==rid and response['task_type']=='npc_decision'
    assert response['proposal']['rationale']=='Aevum score with native utility tie break'
    c.execute('update model_requests set response=? where id=?',(raw,rid))
def apply_model_request(c,rid):
    key=json.loads(c.execute('select response from model_requests where id=?',(rid,)).fetchone()[0])['proposal']['candidate_key']
    c.execute('update model_requests set applied=? where id=?',(key,rid))
    return {'applied':key}
"""
MAXIM="""
import json
from types import SimpleNamespace as N
class NAc:
    def load(self,path,apply_decay):
        assert not apply_decay
        with open(path) as f:self.links=json.load(f)
    def get_links_for_event(self,key):
        return [N(predicted_value=self.links[key])] if key in self.links else []
"""
AEVUM="""
def score_self_directed_action(char,world,action):
    assert world['day']==90 and world['hour']==10 and char['traits']=={'rule_obedience':0}
    assert not char['recent_actions']
    if action['name'] in ('expedition','stay'):
        assert char['needs']=={'connection':57,'family_responsibility':50}
        return {'score':char['activity_preferences'][action['action_type']]}
    assert char['activity_preferences']=={}
    return {'score':sum(char['needs'].get(k,0)*v/100 for k,v in action['satisfies'].items())}
"""
POPSIM_PEOPLE="""
def new_person(actor):
    assert actor=='645'
    return dict(condition={},preferences={},competencies={'recipes':{}},routine={})
def goal(actor,variable,kind,lo,hi):
    assert (actor,variable,kind,lo,hi)==('645','nourishment','pressure',30,70)
    return dict(actor=actor,variable=variable)
"""
POPSIM_PLANNING="""
class PerceivedState:
    def __init__(self,actor,tick,condition,facts,goals,preferences,recipes,depth,routine,promise):
        assert (actor,tick,depth,promise)==('645',0,3,{'due':32,'fulfilled':True})
        assert condition['nourishment']==35 and condition['rest']==100
        assert facts['cash']['value']==16
        assert facts['route:shop']['value']=={'from':'home','to':'bakery','metres':1000,'open':True}
        assert all(x['tick']==0 and x['source']=='fixture' and x['confidence']==1 for x in facts.values())
        assert len(goals)==1
        self.condition=condition;self.facts=facts
class BoundedPlanner:
    def choose(self,view):
        return {'selected':{'steps':[{'recipe':'buy' if view.facts['shop_stock']['value'] else 'wait'}]},
                'projected_health':view.condition['health']}
"""

def fixture(c,injured=True):
    c.executescript("""
        create table calendar(day);insert into calendar values(90);
        create table profiles(actor integer primary key,capacity,stamina,location);
        create table health_conditions(id integer primary key,actor_id,label,severity);
        create table treatments(id integer primary key,actor,kind,condition_id,quality,adherence,end_day);
        create table care_sites(id integer primary key,key,name,location,quality,capacity,metadata);
        create table health_care_requests(id integer primary key,actor_id,condition_id,site_id,status,treated_day,delay_days);
        create table interactions(id integer primary key,proposer_actor_id,status,interaction_type,resolution_summary);
        create table gateway_config(packet_dir);
        create table model_requests(id integer primary key,input_json,response,applied);
    """)
    for actor in (99,645):
        c.execute('insert into profiles values(?,?,?,15)',(actor,60 if injured else 100,10 if injured else 100))
    if injured:c.execute("insert into health_conditions values(17,99,'Expedition injury',80)")
    c.commit()

def ns(source):
    scope={};exec(source,scope)
    return N(**{k:v for k,v in scope.items() if not k.startswith('__')})

def write(root,name,body):
    path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(body)

class NativeHealthProfiles(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close);self.c.row_factory=sqlite3.Row
        self.c.execute('pragma foreign_keys=on');fixture(self.c)

    def test_health_only_scoring_ties_and_memory_independence(self):
        api=N(health=ns(HEALTH),simulation=ns(SIMULATION),mg=ns(GATEWAY),score_self_directed_action=ns(AEVUM).score_self_directed_action)
        rows=[]
        for value in (.1,.9):
            self.c.execute('begin immediate')
            n=N(get_links_for_event=lambda k:[N(predicted_value=value)])
            r=native_health_decision(self.c,'injury',api,n,'packets')
            self.assertEqual(r['choice']['key'],'rest')
            self.assertEqual(r['memory'],value)
            rows.append(r);self.c.rollback()
        self.assertEqual(rows[0]['scores'],rows[1]['scores'])
        self.c.execute('update profiles set capacity=100,stamina=100')
        r=native_health_decision(self.c,'success',api,n,'packets')
        self.assertEqual(r['choice']['key'],'chat-high')
        self.assertEqual(r['result'],{'applied':'chat-high'})
        self.assertEqual(self.c.execute('select day from calendar').fetchone()[0],90)

    def test_missing_candidate_rolls_back(self):
        api=N(health=ns(HEALTH),simulation=ns(SIMULATION),mg=ns(GATEWAY),score_self_directed_action=ns(AEVUM).score_self_directed_action)
        api.mg.create_decision_request=lambda c,*a:{'request_id':c.execute('insert into model_requests(input_json) values(?)',('{"candidate_options":[]}',)).lastrowid}
        before=digest(self.c)
        with self.assertRaises(AssertionError),self.c:
            self.c.execute('begin immediate');native_health_decision(self.c,'injury',api,N(get_links_for_event=lambda k:[N(predicted_value=.5)]),'packets')
        self.assertEqual(digest(self.c),before)

    def test_care_missing_condition_or_clock_rollback(self):
        c=self.c;h=ns(HEALTH);sim=ns(SIMULATION);baseline=digest(c)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');c.execute('delete from health_conditions');native_care(c,'clinic',h,sim)
        self.assertEqual(digest(c),baseline)
        sim.advance_connection=lambda c,n:c.execute('update calendar set day=day+?',(n+1,))
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');native_care(c,'rest',h,sim)
        self.assertEqual(digest(c),baseline)

    def test_planner_read_only_and_fixture_inputs(self):
        api=N(health=ns(HEALTH),simulation=ns(SIMULATION),score_self_directed_action=ns(AEVUM).score_self_directed_action,
              PerceivedState=ns(POPSIM_PLANNING).PerceivedState,BoundedPlanner=ns(POPSIM_PLANNING).BoundedPlanner,
              new_person=ns(POPSIM_PEOPLE).new_person,goal=ns(POPSIM_PEOPLE).goal)
        n=N(get_links_for_event=lambda key:[N(predicted_value=.9)])
        h=digest(self.c);self.c.execute('pragma query_only=on')
        rows=health_replan(self.c,'injured',api,n)
        self.assertEqual(digest(self.c),h)
        self.assertEqual([r['stock'] for r in rows],[0,20])
        self.assertEqual([r['plan']['selected']['steps'][0]['recipe'] for r in rows],['wait','buy'])
        self.assertEqual([r['plan']['projected_health'] for r in rows],[60,60])

    def test_actual_cli_branches_restored_memory_and_source_preservation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);root=p/'sources';source=p/'historical';source.mkdir()
            write(root,'engine/__init__.py','')
            write(root,'engine/db.py','import sqlite3,os\ndef connect():\n c=sqlite3.connect(os.environ["CAERNESS_DB_PATH"]);c.row_factory=sqlite3.Row;return c\n')
            for name,body in [('health',HEALTH),('simulation',SIMULATION),('model_gateway',GATEWAY)]:
                write(root,'engine/'+name+'.py',body)
            write(root,'maxim/decisions/nac.py',MAXIM)
            write(root,'aevum/character/decision.py',AEVUM)
            write(root,'popsim/planning.py',POPSIM_PLANNING);write(root,'popsim/people.py',POPSIM_PEOPLE)
            inputs={}
            for branch,injured in [('success',False),('injury',True),('control',False),('injured',True)]:
                f=source/(branch+'.db')
                with sqlite3.connect(f) as c:fixture(c,injured)
                inputs[f]=f.read_bytes()
                if branch in ('success','injury'):
                    m=source/(branch+'.memory.json');m.write_text(json.dumps({'experiment':.2 if injured else .9}));inputs[m]=m.read_bytes()
            m=source/'team-645.json';m.write_text(json.dumps({'cooperate:140':.8}));inputs[m]=m.read_bytes()
            def run(profile,database,extra=()):
                out=p/profile
                cmd=[sys.executable,str(CANDIDATE),'--profile',profile,'--source',str(root),
                     '--database',str(database),'--output',str(out),*extra]
                r=subprocess.run(cmd,capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertTrue(all(f.read_bytes()==before for f,before in inputs.items()))
                return out,json.loads((out/('care.json' if profile=='native-care' else 'results.json')).read_text())
            out,rows=run('native-health-decision',source)
            self.assertEqual([r['choice']['key'] for r in rows],['chat-high','rest'])
            self.assertEqual([r['memory'] for r in rows],[.9,.2])
            care,rows=run('native-care',source/'injury.db')
            self.assertEqual([r['branch'] for r in rows],['control','rest','clinic'])
            for r in rows:
                self.assertEqual([x['offset'] for x in r['timeline']],[14,30,60])
                with sqlite3.connect(care/(r['branch']+'-care.db')) as c:
                    self.assertEqual(c.execute('select day from calendar').fetchone()[0],150)
                    self.assertEqual(c.execute('pragma integrity_check').fetchone()[0],'ok')
            self.assertEqual(rows[0]['timeline'][0]['requests'],[])
            self.assertEqual(rows[2]['timeline'][0]['requests'],[dict(status='treated',treated_day=91,delay_days=1)])
            self.assertGreater(rows[2]['timeline'][0]['health']['functional_capacity'],rows[0]['timeline'][0]['health']['functional_capacity'])
            out,rows=run('health-replan',source,['--memory',str(m)])
            self.assertEqual([r['branch'] for r in rows],['control','control','injured','injured'])
            self.assertEqual([r['choice'] for r in rows],['expedition','expedition','stay','stay'])
            self.assertEqual([r['plan']['projected_health'] for r in rows],[100,100,60,60])
            for branch in ('control','injured'):
                with sqlite3.connect(out/(branch+'.db')) as c,sqlite3.connect(source/(branch+'.db')) as base:
                    self.assertEqual(digest(c),digest(base))

# Provenance aging profiles
ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/'tests/scenarios/discovery_profiles.py'

GENESIS="""
import json
from pathlib import Path
from types import SimpleNamespace
class MaterialAgingRegistry:
    def __init__(self):self.items={};self.practices={};self.tick_count=0;self.time=0
    def spawn(self,id,material,owner,time,exposure):
        assert type(id)==int and time==0
        self.items[id]=dict(material=material,owner=owner,exposure=exposure,integrity=1)
        return SimpleNamespace(instance_id=id)
    def instance(self,id):
        assert type(id)==int
        return SimpleNamespace(**self.items[id])
    def teach_practice(self,owner,practice):self.practices[str(owner)]=practice
    def tick(self,time):
        assert time>=self.time
        self.time=time;self.tick_count+=1
        year=time/(365*86400)
        for item in self.items.values():
            rate=.03 if self.practices.get(str(item['owner']))=='oiling' else .05
            if item['exposure']=='salt_water':rate=.20
            elif item['material']=='wood_oak':rate=.08
            elif item['material']=='alloy_Cu70Sn30':rate=.015
            item['integrity']=max(0,1-year*rate)
def save_aging_state(sim,folder):
    r=sim._aging_registry
    Path(folder,'aging.json').write_text(json.dumps(dict(items=r.items,practices=r.practices,time=r.time,tick_count=r.tick_count),sort_keys=True))
    return True
def load_aging_state(sim,folder):
    raw=json.loads(Path(folder,'aging.json').read_text())
    r=sim._aging_registry
    r.items={int(k):v for k,v in raw['items'].items()}
    r.practices=raw['practices'];r.time=raw['time'];r.tick_count=raw['tick_count']
    return True
"""

BAKERRRR="""
def stamp_item_provenance(sim,item,source_context):
    assert sim is None
    return {'context':source_context}
def item_entitlement_for_actor(sim,actor,item):
    assert actor==140
    return {'owner':item['owner_eid'],'context':item['metadata']['context'],
            'latent_claim_violation':item['owner_eid'] is not None and item['owner_eid']!=actor,
            'owner_tag':item['owner_tag']}
"""

CIVILIAN="""
def create_enterprise(c,name,kind,location_id,cash,owner_actor_id):
    assert (kind,location_id,cash)==('merchant_house',15,100)
    return c.execute('insert into civilian_enterprises(name,cash,owner) values(?,?,?)',(name,cash,owner_actor_id)).lastrowid
"""

LAW="""
import json
def create_jurisdiction(c,key,name,scope,location_id,priority):
    assert (key,name,scope,location_id,priority)==('test-provenance','Test jurisdiction','local',15,100)
    return c.execute('insert into jurisdictions(key) values(?)',(key,)).lastrowid
def add_rule(c,j,key,name,kind,evidence_threshold,default_remedy):
    assert (key,name,kind,default_remedy)==('test-property','Property claim','property','restitution')
    c.execute('insert into rules values(?,?)',(j,evidence_threshold))
def create_office(c,key,name,j,location_id,capacity,integrity,corruption_pressure):
    assert (key,name,location_id,capacity,integrity,corruption_pressure)==('test-office','Test office',15,100,70,0)
    c.execute('insert into offices values(?,?)',(key,j))
def file_case(c,location_id,matter_kind,claim_text,claimant_enterprise_id,respondent_enterprise_id,amount_claimed):
    assert (location_id,matter_kind,claim_text,amount_claimed)==(15,'property','Disputed item fixture',20)
    return c.execute('insert into law_cases(claimant,respondent,amount,status) values(?,?,?,?)',
                     (claimant_enterprise_id,respondent_enterprise_id,amount_claimed,'filed')).lastrowid
def add_case_evidence(c,case,kind,summary,strength,metadata):
    assert (kind,summary)==('provenance','Item entitlement assessment')
    c.execute('insert into law_evidence values(?,?,?)',(case,strength,json.dumps(metadata,sort_keys=True)))
"""

AGING_SIMULATION="""
def current_day(c):return c.execute('select day from calendar').fetchone()[0]
def advance_connection(c,n):
    c.execute('update calendar set day=day+?',(n,))
    for case,a,b,amount,strength in c.execute('select law_cases.id,claimant,respondent,amount,strength from law_cases join law_evidence on law_cases.id=law_evidence.case_id').fetchall():
        if strength>=c.execute('select threshold from rules').fetchone()[0]:
            c.execute('update civilian_enterprises set cash=cash+? where id=?',(amount,a))
            c.execute('update civilian_enterprises set cash=cash-? where id=?',(amount,b))
            remedy='restitution'
        else:remedy='dismissed'
        c.execute('insert into law_judgments(case_id,remedy) values(?,?)',(case,remedy))
        c.execute("update law_cases set status='decided' where id=?",(case,))
"""

OPPORTUNITY="""
import json
def register_asset(c,kind,name,owner_actor_id,location_id,quality,public_visibility,offered_for_sale,metadata):
    assert (kind,owner_actor_id,location_id,quality,public_visibility,offered_for_sale)==('test_equipment',99,15,100,100,True)
    return c.execute('insert into strategic_assets(kind,name,quality,metadata) values(?,?,?,?)',(kind,name,quality,json.dumps(metadata))).lastrowid
def create_search(c,actor,kind,target,min_quality):
    assert (actor,kind,target,min_quality)==(140,'asset','test_equipment',80)
    return c.execute('insert into searches(kind,min_quality) values(?,?)',(target,min_quality)).lastrowid
def discover_search(c,search):
    return [dict(name=r[0]) for r in c.execute('select name from strategic_assets where kind=(select kind from searches where id=?) and quality>=(select min_quality from searches where id=?) order by id',(search,search))]
"""

def aging_namespace(source):
    scope={};exec(source,scope);return N(**{k:v for k,v in scope.items() if not k.startswith('__')})

def aging_fixture(c):
    c.executescript("""
        create table calendar(day integer);insert into calendar values(90);
        create table strategic_assets(id integer primary key,kind text,name text,quality real,metadata text);
        insert into strategic_assets values(20,'other','Existing asset',100,'{}');
        create table searches(id integer primary key,kind,min_quality);
        create table civilian_enterprises(id integer primary key,name,cash,owner);
        create table jurisdictions(id integer primary key,key);
        create table rules(j,threshold);
        create table offices(key,j);
        create table law_cases(id integer primary key,claimant,respondent,amount,status);
        create table law_evidence(case_id,strength,metadata);
        create table law_judgments(case_id,remedy);
    """)

def write_aging_fixture(root,name,data):
    p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data)

def local_worker(mode,value):
    g=aging_namespace(GENESIS)
    return material_aging_worker(value,g.MaterialAgingRegistry,g.save_aging_state,g.load_aging_state,
                                 sequence=mode=='material_aging_sequence')

class AgingTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close)
        self.c.execute('pragma foreign_keys=on');aging_fixture(self.c)

    def test_native_sequence_and_reload_exact_saved_payload(self):
        args=aging_input();times=[y*YEAR_SECONDS for y in AGE_YEARS]
        expected=local_worker('material_aging_sequence',dict(args,times=times))
        first=local_worker('material_aging',dict(args,time=times[0]))
        self.assertEqual(first,expected[0])
        second=local_worker('material_aging',dict(state=first['state'],instances=list(first['spawned'].values()),time=times[1]))
        self.assertEqual(second,expected[1])
        third=local_worker('material_aging',dict(state=second['state'],instances=list(first['spawned'].values()),time=times[2]))
        self.assertEqual(third,expected[2])
        inspected=local_worker('material_aging',dict(state=third['state'],instances=list(first['spawned'].values()),inspect=True))
        self.assertEqual(inspected,third)
        self.assertLess(third['quality']['3'],80)
        self.assertGreater(third['quality']['2'],third['quality']['1'])

    def test_transactional_native_id_mapping_and_rejection(self):
        c=self.c
        with c:
            c.execute('begin immediate')
            spawn=[dict(id=20,material='alloy_Fe98C2',owner=1,time=0,exposure='humid_air')]
            advance_material_aging(c,local_worker,YEAR_SECONDS,spawn)
            state,time,mapping=material_aging_checkpoint(c)
            self.assertEqual((time,mapping),(YEAR_SECONDS,{20:20}))
        baseline=digest(c)
        with self.assertRaises(ValueError),c:
            c.execute('begin immediate');advance_material_aging(c,local_worker,0)
        self.assertEqual(digest(c),baseline)
        for result in [dict(state=state,quality={},spawned={}),
                       dict(state=state,quality={'20':101},spawned={}),
                       dict(state=state,quality={'20':float('nan')},spawned={}),
                       dict(state={},quality={'20':90},spawned={})]:
            with self.assertRaises(AssertionError),c:
                c.execute('begin immediate');persist_material_aging(c,result,YEAR_SECONDS)
            self.assertEqual(digest(c),baseline)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');c.execute("update material_aging_state set sha256='incorrect'")
            advance_material_aging(c,local_worker,2*YEAR_SECONDS)
        self.assertEqual(digest(c),baseline)
        with c:
            c.execute('begin immediate');advance_material_aging(c,local_worker,2*YEAR_SECONDS)
            self.assertEqual(material_aging_checkpoint(c)[2],{20:20})
        self.assertAlmostEqual(c.execute('select quality from strategic_assets where id=20').fetchone()[0],90)

    def test_legacy_mapping_schema_is_preserved(self):
        c=self.c
        c.execute('create table material_aging_assets(asset integer primary key references strategic_assets(id),instance text not null)')
        c.commit()
        with c:
            c.execute('begin immediate')
            self.assertEqual(material_aging_checkpoint(c),({},None,{}))
            self.assertIn('native_instance',{r[1] for r in c.execute('pragma table_info(material_aging_assets)')})

class ProvenanceTests(unittest.TestCase):
    def test_missing_judgment_rollback(self):
        c=sqlite3.connect(':memory:');self.addCleanup(c.close);aging_fixture(c);c.row_factory=sqlite3.Row
        sim=aging_namespace(AGING_SIMULATION)
        sim.advance_connection=lambda c,n:c.execute('update calendar set day=day+?',(n,))
        baseline=digest(c)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');provenance_case(c,'private',{'latent_claim_violation':True},aging_namespace(LAW),aging_namespace(CIVILIAN),sim)
        self.assertEqual(digest(c),baseline)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');provenance_case(c,'private',{'latent_claim_violation':'yes'},aging_namespace(LAW),aging_namespace(CIVILIAN),sim)
        self.assertEqual(digest(c),baseline)

    def test_real_cli_profiles_with_conflicting_engine_names(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);caerness=p/'caerness';specialists=p/'specialists'
            write_aging_fixture(caerness,'engine/__init__.py','')
            write_aging_fixture(caerness,'engine/db.py',"""import os,sqlite3
def connect():
    c=sqlite3.connect(os.environ['CAERNESS_DB_PATH']);c.row_factory=sqlite3.Row;return c
""")
            for name,source in [('law',LAW),('civilian',CIVILIAN),('simulation',AGING_SIMULATION),('opportunity',OPPORTUNITY)]:
                write_aging_fixture(caerness,'engine/'+name+'.py',source)
            write_aging_fixture(specialists,'genesis-engine-fixture/runtime/engine/__init__.py','')
            write_aging_fixture(specialists,'genesis-engine-fixture/runtime/engine/material_aging.py',GENESIS)
            write_aging_fixture(specialists,'bakerrrr-fixture/game/__init__.py','')
            write_aging_fixture(specialists,'bakerrrr-fixture/game/system_support/item_provenance_runtime.py',BAKERRRR)
            write_aging_fixture(specialists,'bakerrrr-fixture/engine/__init__.py','raise AssertionError("wrong engine namespace")')
            source=p/'source.db'
            with sqlite3.connect(source) as c:aging_fixture(c)
            before=source.read_bytes()
            def run(profile,extra=()):
                out=p/profile
                cmd=[sys.executable,str(CANDIDATE),'--profile',profile,'--database',str(source),'--output',str(out),
                     '--source',str(caerness),'--source-root',str(specialists),*extra]
                r=subprocess.run(cmd,capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertEqual(source.read_bytes(),before)
                return out,json.loads((out/'results.json').read_text())
            out,cases=run('provenance')
            self.assertEqual([r['branch'] for r in cases],['private','salvage','own'])
            self.assertEqual([r['judgment']['remedy'] for r in cases],['restitution','dismissed','dismissed'])
            self.assertEqual([r['cash'] for r in cases],[[120,80],[100,100],[100,100]])
            for case in cases:
                with sqlite3.connect(out/(case['branch']+'.db')) as c:
                    self.assertEqual(c.execute('select day from calendar').fetchone()[0],130)
                    self.assertEqual(c.execute('select strength from law_evidence').fetchone()[0],100 if case['branch']=='private' else 25)
            out,result=run('asset-aging')
            self.assertTrue(all(result[k] for k in ('equal','state_equal','database_equal')))
            rows=result['continuous']['rows']
            self.assertEqual([r['year'] for r in rows],[1,2,5])
            self.assertNotIn('coastal iron',rows[-1]['eligible'])
            self.assertIn('oiled iron',rows[-1]['eligible'])
            for branch in ('continuous','restored'):
                with sqlite3.connect(out/branch/'world.db') as c:
                    self.assertEqual(c.execute('select day from calendar').fetchone()[0],90)
                    self.assertEqual(c.execute('select quality from strategic_assets where id=20').fetchone()[0],100)
                    self.assertEqual(c.execute('select world_time from material_aging_state').fetchone()[0],5*YEAR_SECONDS)
                    self.assertEqual(c.execute('select asset,native_instance from material_aging_assets order by asset').fetchall(),[(i+20,str(i)) for i in range(1,6)])
                    self.assertEqual(c.execute('pragma integrity_check').fetchone()[0],'ok')

if __name__ == "__main__":
    unittest.main()
