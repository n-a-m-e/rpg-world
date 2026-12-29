"""Synthetic transaction and dependency tests for recovered discovery consequences."""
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

from migration.consolidated.discovery_profiles import (charcoal, charcoal_trade, decision_sweep,
    health_chain, health_adaptation, religion_chain, smelting, experiment_outcome)
from rpg_world.state import digest
from tests.test_discovery_profiles import Memory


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
                self.assertEqual(r['produced'],2 if expected=='completed' else None)
                self.assertEqual(r['consumed'],9 if expected=='completed' else None)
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
        from migration.consolidated import discovery_profiles as profile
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
