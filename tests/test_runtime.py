"""Routine runtime verification."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as N
from rpg_world.characters import advance_actor_minds, local_contact_responses, record_actor_outcome, read_actor_memory
from rpg_world.environment import exploration_trace
from rpg_world.runtime import scheduler_cli
from rpg_world.state import connect, digest, val
import ast
import sqlite3
from rpg_world import economy,information,supply,story
from rpg_world.characters import expedition_action_values, apply_native_decision, resolved_social_outcomes
from rpg_world.environment import validate_navigation_path
from rpg_world.runtime import selected_plan_step
from rpg_world.world import transfer_population, register_instability_pressure, import_external_buildings
import random, uuid
from tempfile import TemporaryDirectory
from rpg_world.characters import native_decision_options,apply_tracked_decision,tracked_social_outcomes,apply_daily_need_cycle
from rpg_world.environment import actors_colocated,start_report_guided_travel
from rpg_world.information import objective_actions,publish_rumor_claim
from rpg_world.state import sha
from tests.scenarios import database_digest
from rpg_world.information import read_espionage_state
from tests.fixtures import seed_espionage
from rpg_world.story import apply_mediation_relationship_effects
from rpg_world.upstream import seeded_cartography
from dataclasses import dataclass
from rpg_world import upstream
from rpg_world.characters import capacity_check,loom_state,roll_in_state
from rpg_world.economy import local_stock_projection
from rpg_world.environment import validated_rooms, layout_objects, property_projection, expedition_role_checks, expedition_progress, room_navigation_preview, move_actor_verified
from rpg_world.state import actor_mind, persist_actor_mind, advance_subday_clock, exploration_time
from rpg_world.world import register_site_layout
from rpg_world.economy import (advance_quest_projection, procurement_shortfall,
    project_procurement_terminal, reconcile_procurement)
from rpg_world.characters import local_informant_scores
from tests.scenarios.meal_execution import resolve_family_activity
from rpg_world.information import publish_location_lead,observed_injury_inference
from rpg_world.runtime import perceived_state
from rpg_world.information import (infer_known_facts,completed_anonymous_mission,verify_pending_mission,
    note_anonymous_observation,publish_identity_allegation,unverified_policy_vote)
from rpg_world.story import social_interaction_candidates
from rpg_world.story import relationship_projection
from rpg_world.economy import register_craft_order
from rpg_world.upstream import identity_transmission_series
from unittest.mock import Mock, patch
from rpg_world import runtime
from rpg_world.economy import WorkScheduler
from rpg_world.information import pending_map_objectives
from rpg_world.state import dump

# Runtime audit pass84
class SharedCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/'world.db'
        with connect(self.db) as c:
            c.executescript('create table receipts(id text primary key,actor integer,dc integer);')

    def factory(self,layer):
        outer=self
        class Stub:
            def __init__(self,sources):
                outer.assertEqual(sources,'not-native')
            def verify_full(self,c):outer.assertFalse(c.in_transaction)
            check=verify_full
            def summary_(self,c):return {'layer':layer,'receipts':val(c,'select count(*) from receipts')}
            summary=summary_story=summary_supply=summary_news=summary_
            def scene(self,c,actor):return {'actor':actor,'layer':layer}
            def install_(self,c):
                c.execute(f'create table {layer}_config(id integer)')
            install_work=install_story=install_supply=install_news=install_
        return Stub

    def invoke(self,layer,args,*,factories=None,db=None):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            scheduler_cli(['--sources','not-native','--db',str(db or self.db),*args],
                          factories or {layer:self.factory(layer)},default_layer=layer)
        return [json.loads(v) for v in out.getvalue().splitlines()]

    def test_advance_resumes_after_failed_frontier_rollback(self):
        # Exercise the real checkpointed_tick and scheduler advance loop;
        # only DoltLite publication and the domain tick are injected here.
        with connect(self.db) as c:
            c.executescript('create table world_state(id integer primary key,current_day integer);'
                'insert into world_state values(1,0);create table explore_clock(tick integer);'
                'insert into explore_clock values(0);')
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        factory={'work':Mock(return_value=scheduler)}
        fail_at=1
        def simulate(c):
            self.assertTrue(c.in_transaction)
            tick=scheduler.clock(c)
            c.execute('insert into receipts values(?,?,?)',(f'frontier:{tick}',None,12))
            c.execute('update explore_clock set tick=tick+1')
            if tick==fail_at:raise RuntimeError('injected failure')
        def publish(c):
            tick=scheduler.clock(c);c.commit()
            return f'checkpoint:{tick}'
        scheduler.simulate_tick=simulate
        with patch('rpg_world.state.commit_world_tick',side_effect=publish):
            with self.assertRaisesRegex(RuntimeError,'injected failure'):
                self.invoke('work',['advance','3'],factories=factory)
            with connect(self.db) as c:
                self.assertEqual(val(c,'select tick from explore_clock'),1)
                self.assertEqual([r[0] for r in c.execute('select id from receipts')],['frontier:0'])
            fail_at=None
            self.assertEqual(self.invoke('work',['advance','1'],factories=factory),
                [{'commits':['checkpoint:2'],'tick':2}])
        self.assertEqual(self.invoke('work',['verify']),[{'layer':'work','receipts':2}])

    def test_removed_isolated_commands_rejected_without_copy_or_engine_loading(self):
        destination=self.db.with_name('probe.db')
        with connect(self.db) as c:
            before=digest(c)
        factory=Mock(side_effect=AssertionError('Removed command must not load engines'))
        for command in (['daily-meal-probe','--base',str(self.db),'--actor','645'],
                        ['step','chosen','--actor','645','--choice','idle'],['run','--count','1','--prefix','obsolete']):
            with self.subTest(command=command[0]), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                self.invoke('scheduler',command,factories={'scheduler':factory},db=destination)
            self.assertEqual(error.exception.code,2)
        factory.assert_not_called()
        self.assertFalse(destination.exists())
        with connect(self.db) as c:
            self.assertEqual(digest(c),before)

    def test_instruction_cli_does_not_load_specialist_sources(self):
        with connect(self.db) as c:
            c.executescript(runtime.SCHEMA+"""
                create table cohorts(id integer primary key);
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active');
                create table decisions(id integer primary key);
                create table goals(id integer primary key);
                create table locations(id integer primary key);
                create table explore_clock(tick integer);insert into explore_clock values(40);
            """)
        def unavailable(_):
            raise AssertionError('Native instruction API must not import unrelated engines')
        out=self.invoke('scheduler',['instruct','native-request','--actor','1','--choice','native:hold:current_commitments','--ticks','96'],
                        factories={'scheduler':unavailable})[0]
        self.assertEqual(out['actor'],1)
        with connect(self.db) as c:
            self.assertEqual(val(c,'select expires_tick from sched_instructions where id=?',('native-request',)),136)

    def test_resume_autonomy_cancels_pending_instructions_without_loading_engines(self):
        with connect(self.db) as c:
            c.executescript(runtime.SCHEMA+"""
                create table cohorts(id integer primary key);
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active'),(2,'character','active');
                create table decisions(id integer primary key);
                create table goals(id integer primary key,actor_id integer,description text,priority integer,created_day integer,
                    target_day integer,progress real default 0,status text default 'active');
                create table locations(id integer primary key);
                create table explore_clock(tick integer);insert into explore_clock values(40);
            """)
        def unavailable(_):raise AssertionError('Resume must not import unrelated engines')
        factory={'scheduler':unavailable}
        for id,actor,delay in [('later',1,5),('active',1,0),('other',2,0)]:
            self.invoke('scheduler',['instruct',id,'--actor',str(actor),'--choice','sleep','--delay',str(delay)],factories=factory)
        result=self.invoke('scheduler',['resume-autonomy','--actor','1'],factories=factory)[0]
        self.assertEqual(result,{'actor':1,'cancelled_tick':40,'cancelled':['active','later']})
        with connect(self.db) as c:
            self.assertIsNone(val(c,"select cancelled_tick from sched_instructions where id='other'"))
        self.assertEqual(self.invoke('scheduler',['resume-autonomy','--actor','1'],factories=factory)[0]['cancelled'],[])

    def test_outcomes_cli_addresses_permanent_members_without_loading_engines(self):
        def unavailable(_):raise AssertionError('Read-only outcomes must not import simulation engines')
        with patch.object(runtime.InstructionOperations,'outcomes',return_value={'activities':[]}) as observe:
            factory={'scheduler':unavailable}
            self.assertEqual(self.invoke('scheduler',['outcomes','--group','7','2','--since','4'],factories=factory),[{'activities':[]}])
            self.assertEqual(observe.call_args.args[1:],({'cohort':7,'uid':2},4))
            self.assertEqual(self.invoke('scheduler',['outcomes','--background','3','8'],factories=factory),[{'activities':[]}])
            self.assertEqual(observe.call_args.args[1:],({'partition':3,'uid':8},0))

    def test_stable_identity_cancellation_and_counted_noop_do_not_load_engines(self):
        with connect(self.db) as c:
            c.executescript(runtime.SCHEMA+runtime.GROUP_SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active'),(2,'character','active');
                create table cohorts(id integer primary key);
                insert into cohorts values(7);
                create table decisions(id integer primary key);
                create table goals(id integer primary key);
                create table locations(id integer primary key);
                create table explore_clock(tick integer);insert into explore_clock values(40);
                insert into sched_native_identities values(1,'background',8,1),(2,'cohort',7,1);
                insert into sched_biology values('fixture',1,1,1,70);
                insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm)
                    values(7,'fixture',48,88,0,0);
                insert into sched_group_identities(cohort,uid,reserved_actor_id,actor) values(7,1,2,2),(7,2,3,null);
                insert into sched_group_execution_membership values(7,'{"needs":{}}',2,2,40);
            """)
            before=digest(c)
        def unavailable(_):raise AssertionError('An existing identity or counted no-op must not load simulation engines')
        factory={'scheduler':unavailable}
        result=self.invoke('scheduler',['resume-autonomy','--group','7','2'],factories=factory)[0]
        self.assertEqual(result,{'actor':None,'cancelled_tick':40,'cancelled':[],'target':{'cohort':7,'uid':2}})
        with connect(self.db) as c:self.assertEqual(digest(c),before)
        for id,actor in [('background-order',1),('group-member-order',2)]:
            self.invoke('scheduler',['instruct',id,'--actor',str(actor),'--choice','sleep'],factories=factory)
        result=self.invoke('scheduler',['cancel-instruction','background-order','--background','8','1'],factories=factory)[0]
        self.assertEqual((result['actor'],result['target']),(1,{'partition':8,'uid':1}))
        result=self.invoke('scheduler',['resume-autonomy','--group','7','1'],factories=factory)[0]
        self.assertEqual((result['actor'],result['cancelled'],result['target']),(2,['group-member-order'],{'cohort':7,'uid':1}))
        with connect(self.db) as c:
            self.assertEqual(val(c,'select count(*) from actors'),2)
            self.assertEqual(val(c,'select count(*) from sched_instructions where cancelled_tick=40'),2)
            c.execute("""insert into sched_instructions(id,cohort,choice,kind,priority,issued_tick,activates_tick)
                values('collective-order',7,'sleep','prefer',4,40,40)""")
        with connect(self.db) as c:before=digest(c)
        # A pending inherited order requires the existing causal singleton
        # fallback; unknown request cancellation must not call that fallback.
        failure=Mock(side_effect=ValueError('native fallback unavailable'))
        with self.assertRaisesRegex(ValueError,'No active collective request'):
            self.invoke('scheduler',['cancel-instruction','unknown','--group','7','2'],factories={'scheduler':failure})
        failure.assert_not_called()
        with self.assertRaisesRegex(ValueError,'native fallback unavailable'):
            self.invoke('scheduler',['cancel-instruction','collective-order','--group','7','2'],factories={'scheduler':failure})
        failure.assert_called_once_with('not-native')
        with connect(self.db) as c:self.assertEqual(digest(c),before)

    def test_choices_are_read_only_and_return_state(self):
        with connect(self.db) as c:
            c.execute('create table sched_roster(actor integer)')
            c.execute('insert into sched_roster values(142)')
            before=digest(c)
        base=self.factory('news')
        class Reader(base):
            def decide(self,c,actor):
                return {'tick':40,'scores':{'sleep':10,'idle':0}}
        self.assertEqual(self.invoke('news',['choices','--actor','142'],factories={'news':Reader}),
                         [{'actor':142,'tick':40,'state':before,'actions':['idle','sleep']}])
        combined=self.invoke('news',['choices','--actor','142','--scene'],factories={'news':Reader})[0]
        self.assertEqual(combined,{'actor':142,'tick':40,'state':before,'actions':['idle','sleep'],'scene':{'actor':142,'layer':'news'}})
        class Writer(base):
            def decide(self,c,actor):
                c.execute('delete from sched_roster')
                return {'tick':40,'scores':{}}
        with self.assertRaises(sqlite3.OperationalError):
            self.invoke('news',['choices','--actor','142'],factories={'news':Writer})
        with connect(self.db) as c:self.assertEqual(digest(c),before)

    def test_instruction_snapshot_conflicts_and_idempotent_retry(self):
        with connect(self.db) as c:
            c.executescript(runtime.SCHEMA+"""
                create table cohorts(id integer primary key);
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(142,'character','active');
                create table decisions(id integer primary key);
                create table goals(id integer primary key);
                create table locations(id integer primary key);
                create table explore_clock(tick integer);insert into explore_clock values(40);
                create table world_marker(value integer);insert into world_marker values(1);
            """)
            before=digest(c)
            c.execute('update world_marker set value=2')
            current=digest(c)
        factory={'news':Mock(side_effect=AssertionError('Instruction must not load engines'))}
        args=['instruct','chosen','--actor','142','--choice','sleep']
        for expected,message in ((['--expected-state',before],'World state changed'),
                                 (['--expected-tick','39'],'World tick changed')):
            with self.assertRaisesRegex(ValueError,message):
                self.invoke('news',args+expected,factories=factory)
            with connect(self.db) as c:self.assertEqual(digest(c),current)
        snapshot=['--expected-state',current,'--expected-tick','40']
        result=self.invoke('news',args+snapshot,factories=factory)[0]
        self.assertEqual((result['actor'],result['choice'],result['activates_tick']),(142,'sleep',40))
        with connect(self.db) as c:
            self.assertEqual(val(c,'select count(*) from sched_actions'),0)
            c.execute('update explore_clock set tick=41')
            after=digest(c)
        self.assertEqual(self.invoke('news',args+snapshot,factories=factory)[0],result)
        with self.assertRaisesRegex(ValueError,'Conflicting instruction ID'):
            self.invoke('news',args[:-1]+['idle']+snapshot,factories=factory)
        with connect(self.db) as c:self.assertEqual(digest(c),after)
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            self.invoke('news',['instruct','invalid','--choice','sleep'],factories=factory)
        factory['news'].assert_not_called()

    def test_layer_dispatch_view_and_guard_before_construction(self):
        factories={x:self.factory(x) for x in ('supply','news')}
        self.assertEqual(self.invoke('news',['--layer','supply','view','--actor','142'],factories=factories),
                         [{'actor':142,'layer':'supply'}])
        with connect(self.db) as c:c.execute('create table news_config(id integer)')
        for layer in ('scheduler','work','story','supply'):
            with self.subTest(layer=layer),contextlib.redirect_stderr(io.StringIO()) as err:
                def forbidden(sources):self.fail('constructed obsolete layer')
                with self.assertRaises(SystemExit):
                    self.invoke(layer,['advance','1'],factories={layer:forbidden})
                self.assertIn('news',err.getvalue())
        self.assertEqual(self.invoke('news',['view','--actor','645']),
                         [{'actor':645,'layer':'news'}])

    def test_install_copies_parent(self):
        with connect(self.db) as c:before=digest(c)
        target=self.db.with_name('child.db')
        self.assertEqual(self.invoke('story',['install','--base',str(self.db)],db=target),
                         [{'layer':'story','receipts':0}])
        with connect(self.db) as c:self.assertEqual(digest(c),before)
        with self.assertRaises(FileExistsError):
            self.invoke('story',['install','--base',str(self.db)],db=target)


class SharedOperationTests(unittest.TestCase):
    def test_contact_handlers_nest_and_cancel_only_owned_contact(self):
        with connect(':memory:') as c:
            c.executescript("""
            create table actors(id integer primary key,current_location_id integer,status text);
            insert into actors values(1,3,'active'),(2,3,'active'),(3,4,'active'),(4,null,'active');
            create table story_contacts(interaction integer,actor integer,target integer);
            insert into story_contacts values(10,1,2),(11,1,4);
            create table news_contacts(interaction integer,actor integer,target integer);
            insert into news_contacts values(20,1,2),(21,1,3);
            create table interactions(id integer primary key,status text,resolved_day integer,resolution_summary text);
            insert into interactions values(10,'pending',null,null),(11,'pending',null,null),(20,'pending',null,null),(21,'pending',null,null);
            """)
            def relationship(c,x,y):return (x,y)
            interactions=N(relationship_view=relationship,InteractionResult=lambda *args:args)
            def respond(c,i,day):return interactions.relationship_view(c,1,2)
            interactions._social_response=respond
            relationships=N(relationship_view=relationship)
            with local_contact_responses(interactions,relationships,'news_contacts','news unavailable'):
                with local_contact_responses(interactions,relationships,'story_contacts','story unavailable'):
                    self.assertEqual(interactions._social_response(c,{'id':10},7),(2,1))
                    self.assertEqual(interactions._social_response(c,{'id':20},7),(2,1))
                    self.assertEqual(interactions._social_response(c,{'id':99},7),(1,2))
                    self.assertEqual(interactions._social_response(c,{'id':11},7),(11,'cancelled','undelivered','story unavailable'))
                    self.assertEqual(interactions._social_response(c,{'id':21},7),(21,'cancelled','undelivered','news unavailable'))
            self.assertIs(interactions._social_response,respond)
            self.assertIs(interactions.relationship_view,relationship)
            self.assertEqual([tuple(r) for r in c.execute("select id,resolution_summary from interactions where status='cancelled' order by id")],
                             [(11,'story unavailable'),(21,'news unavailable')])
            with self.assertRaisesRegex(RuntimeError,'fault'):
                with local_contact_responses(interactions,relationships,'news_contacts','x'):
                    raise RuntimeError('fault')
            self.assertIs(interactions._social_response,respond)

    def test_shared_mind_progression_and_trace_receipts(self):
        with connect(':memory:') as c:
            c.executescript("""
            create table explore_minds(actor integer,payload text);
            insert into explore_minds values(1,'{"needs":{"hours":0}}'),(2,'{"needs":{"hours":0}}'),(3,'{"needs":{"hours":0}}');
            create table explore_runs(id text,source integer,recipient integer,site integer,request text,tick integer,result text);
            create table explore_stages(run text,seq integer,stage text,payload text);
            """)
            def awake(ch,h):ch['needs']['hours']+=h
            def sleep(ch,h):ch['needs']['hours']-=h
            advance_actor_minds(c,4,awake,sleep=sleep,sleep_actors=(2,),skip_actors=(3,))
            self.assertEqual([json.loads(r[0])['needs']['hours'] for r in c.execute('select payload from explore_minds order by actor')],[2,-2,0])
            stage,finish=exploration_trace(c,'r',1,2,3,{'retry':'o'},48,lambda c:52)
            stage('first',{'value':1});stage('second',{'value':2})
            result=finish('confirmed',objective='o')
            self.assertEqual(result,{'run':'r','status':'confirmed','tick_before':48,'tick_after':52,'objective':'o'})
            self.assertEqual(json.loads(val(c,'select result from explore_runs')),result)
            self.assertEqual([tuple(r) for r in c.execute('select seq,stage from explore_stages')],[(0,'first'),(1,'second')])

    def test_shared_record_outcome_uses_owned_memory_and_clock(self):
        with connect(':memory:') as c:
            c.executescript("""
            create table explore_memory(actor integer primary key,memory blob,sha256 text);
            """)
            from rpg_world.characters import persist_memory
            persist_memory(c,1,b'1');persist_memory(c,2,b'2')
            def load(prior,path):
                self.assertEqual(tuple(prior),(b'2',sha(b'2')));return 'loaded'
            def observe(memory,path,clock,**kwargs):
                self.assertEqual((memory,clock),('loaded',0))
                self.assertEqual(kwargs,dict(event_type='action',signature='s',outcome='rejected',positive=False,delay=48,first_link=False))
                path.write_bytes(b'observed');return N(predicted_value=.2)
            def store(c,a,blob):
                self.assertEqual((a,blob),(2,b'observed'));return 'hash'
            runtime=N(load_memory=load,observe_outcome=observe,store_memory=store,clock=lambda c:99)
            link,h=record_actor_outcome(runtime,c,2,event_type='action',signature='s',outcome='rejected',positive=False,delay=48,clock=0,first_link=False)
            self.assertEqual((link.predicted_value,h),(.2,'hash'))

    def test_read_actor_memory_does_not_create_memory_for_absent_actor(self):
        with connect(':memory:') as c:
            c.execute('create table explore_memory(actor integer primary key,memory blob,sha256 text)')
            from rpg_world.characters import persist_memory
            persist_memory(c,1,b'1');c.commit()
            seen=[]
            def load(prior,path):
                seen.append(tuple(prior));return 'memory'
            runtime=N(load_memory=load)
            before=digest(c)
            self.assertIsNone(read_actor_memory(runtime,c,2))
            self.assertEqual(read_actor_memory(runtime,c,1),'memory')
            self.assertEqual(seen,[(b'1',sha(b'1'))])
            self.assertEqual(digest(c),before)
            c.execute("update explore_memory set sha256='bad' where actor=1")
            with self.assertRaises(AssertionError):read_actor_memory(runtime,c,1)
            self.assertEqual(seen,[(b'1',sha(b'1'))])
            c.rollback();self.assertEqual(digest(c),before)

    def test_shared_native_worker_adapters_preserve_request_shape(self):
        from rpg_world.upstream import majority_tally, mediation_challenge
        def tally(world,institution,session):
            self.assertEqual(list(world.agents),['1','2','3'])
            self.assertTrue(all(a.alive for a in world.agents.values()))
            self.assertEqual(institution.members,['1','2','3'])
            self.assertEqual(institution.rules,{'decision_rule':'majority'})
            return session.votes
        votes={'1':'yes','2':'no','3':'yes'}
        self.assertEqual(majority_tally(tally,list(votes),votes),votes)
        def create(key,enc,partner,name):
            self.assertEqual((key,partner,name),('rivalry','140','Reeve'))
            return {'step_results':[]}
        def resolve(game,state,attempt):
            self.assertEqual(game.current_character().get_skill('persuasion'),8)
            self.assertEqual((game._consume_invoke_bonus(),attempt),(0,'attempt'))
            state['step_results'].append('success')
        social=N(create_encounter_state=create,resolve_challenge_step=resolve,get_challenge_resolution=lambda state:('full_success','settled'))
        result=mediation_challenge(social,'rivalry',{'type':'challenge','steps':[1,2]},140,'Reeve','Investigator',lambda skill:8,7)
        self.assertEqual(result,{'encounter':'rivalry','steps':['success','success'],'resolution':('full_success','settled')})
        with self.assertRaisesRegex(ValueError,'Not a challenge'):
            mediation_challenge(social,'bad',{'type':'other'},140,'Reeve','Investigator',lambda s:0,7)

class NativeEffectReceiptTests(unittest.TestCase):
    def test_native_receipt_requires_fresh_positive_domain_evidence(self):
        with connect(':memory:') as c:
            c.executescript("""
                create table autonomous_action_attempts(id integer primary key,actor_id integer,day integer,action_kind text,status text);
                insert into autonomous_action_attempts values(1,2,10,'adjust_training_effort','applied');
                create table interactions(id integer primary key,proposer_actor_id integer,created_day integer,status text);
                insert into interactions values(1,2,10,'rejected'),(2,2,10,'pending');
                create table merchant_trade_contracts(id integer primary key,buyer_enterprise_id integer,offer_id integer,agreed_day integer,status text);
                insert into merchant_trade_contracts values(1,7,8,10,'fulfilled');
                create table war_supply_ledger(id integer primary key,force_id integer,day integer,entry_kind text,quantity real);
                insert into war_supply_ledger values(1,5,10,'resupplied',5);
            """)
            def candidate(provider,kind,payload=None):
                return N(execution_kind=provider,action_kind=kind,payload=payload or {},key=kind)
            def check(choice,result,snapshot):
                return runtime.qualify_native_effect(c,2,10,choice,result,snapshot)
            domain=candidate('domain_action','adjust_training_effort')
            before=runtime.native_effect_snapshot(c,domain)
            self.assertEqual(check(domain,{'attempt_id':1},before)[0],'unverified')
            c.execute("insert into autonomous_action_attempts values(2,2,10,'adjust_training_effort','blocked')")
            self.assertEqual(check(domain,{'attempt_id':2},before),('blocked','autonomous_action_attempts',2))
            c.execute("insert into autonomous_action_attempts values(3,2,10,'adjust_training_effort','applied')")
            self.assertEqual(check(domain,{'attempt_id':3},before),('verified','autonomous_action_attempts',3))
            c.execute("insert into autonomous_action_attempts values(4,3,10,'adjust_training_effort','applied')")
            self.assertEqual(check(domain,{'attempt_id':4},before)[0],'unverified')
            generic=candidate('interaction','request')
            before=runtime.native_effect_snapshot(c,generic)
            self.assertEqual(check(generic,{'interaction_id':1},before)[0],'blocked')
            self.assertEqual(check(generic,{'interaction_id':2},before)[0],'unverified')
            c.execute("insert into interactions values(3,2,10,'pending')")
            self.assertEqual(check(generic,{'interaction_id':3},before),('verified','interactions',3))
            domain=candidate('domain_action','seek_work')
            before=runtime.native_effect_snapshot(c,domain)
            c.execute("insert into autonomous_action_attempts values(5,2,10,'seek_work','eligible')")
            self.assertEqual(check(domain,{'attempt_id':5,'interaction_id':1},before)[0],'blocked')
            c.execute("insert into interactions values(4,2,10,'pending')")
            self.assertEqual(check(domain,{'attempt_id':5,'interaction_id':4},before),('verified','interactions',4))
            merchant=candidate('merchant_action','accept_trade_offer',{'enterprise_id':7,'offer_id':8})
            before=runtime.native_effect_snapshot(c,merchant)
            self.assertEqual(check(merchant,{'summary':'success','contract_id':1},before)[0],'unverified')
            c.execute("insert into merchant_trade_contracts values(2,7,8,10,'breached'),(3,7,8,10,'in_transit')")
            self.assertEqual(check(merchant,{'contract_id':2},before)[0],'unverified')
            self.assertEqual(check(merchant,{'blocked':True,'contract_id':3},before)[0],'blocked')
            self.assertEqual(check(merchant,{'contract_id':3},before),('verified','merchant_trade_contracts',3))
            war=candidate('war_action','resupply_force',{'force_id':5})
            before=runtime.native_effect_snapshot(c,war)
            c.execute("insert into war_supply_ledger values(2,5,10,'consumed',2)")
            self.assertEqual(check(war,{'summary':'resupply reviewed','force_id':5},before)[0],'unverified')
            c.execute("insert into war_supply_ledger values(3,5,10,'resupplied',2)")
            self.assertEqual(check(war,{'force_id':5},before),('verified','war_supply_ledger',3))


class ScheduledVerificationTests(unittest.TestCase):
    def fixture(self,c,reported):
        from rpg_world.environment import SCHEMA as EXPLORATION_SCHEMA
        c.executescript("""
            create table locations(id integer primary key,parent_location_id integer);
            insert into locations values(10,null),(20,10);
            create table actors(id integer primary key,name text,actor_type text,status text,current_location_id integer);
            insert into actors values(1,'Witness','character','active',10),(2,'Investigator','character','active',10);
            create table information_claims(id integer primary key);
            insert into information_claims values(1);
            create table actor_beliefs(actor_id integer,claim_id integer,stance text);
            insert into actor_beliefs values(2,1,'accepts');
            create table claim_evidence(id integer primary key,claim integer,source integer,polarity text);
            create table decisions(id integer primary key,day integer,actor_id integer,action_type text,status text,target_goal_id integer);
            create table travel_plans(id integer primary key,subject_kind text,subject_id integer,status text);
            create table goals(id integer primary key);
            create table cohorts(id integer primary key);
            create table civilian_enterprises(id integer primary key);
            create table market_goods(id integer primary key);
            create table possessions(id integer primary key);
        """+EXPLORATION_SCHEMA+runtime.SCHEMA)
        route={'road':{'from':'10','to':'20','metres':2100,'open':True}}
        c.execute("insert into explore_clock values(1,48)")
        c.execute("insert into explore_sites values(20,'fixture','{}',?)",(dump(route),))
        c.execute("insert into explore_rooms values(20,0,'{}')")
        c.execute("insert into explore_runs values('report-run',1,2,20,'{}',48,'{}')")
        c.execute("insert into explore_maps values('map','report-run',1,20,0,'firsthand','[0,0]',100,null)")
        c.execute("insert into explore_reports values('report','report-run','map',1,2,1,'{\"confidence\":80}')")
        objective={'site':20,'room':0,'claim':1,'coords':reported,'report':'report'}
        c.execute("insert into explore_objectives values('verify:map','report-run','map',2,1,'pending',?)",(dump(objective),))
        c.execute("insert into explore_minds values(2,?)",(dump({'needs':{'hunger':0,'fatigue':0,'training_drive':90},'traits':{},'activity_preferences':{},'recent_actions':[]}),))
        c.execute('insert into sched_roster values(2,48)')
        c.execute("""insert into sched_instructions
            (id,actor,choice,kind,priority,issued_tick,activates_tick,expires_tick)
            values('request',2,'verify:map','once',100,48,48,70)""")
        c.commit()
        # Inject only optional upstream kernels and calibrated local evidence.
        # The candidate, activity, verification, observation and receipt
        # implementation below is the production path.
        s=runtime.Scheduler.__new__(runtime.Scheduler)
        def travel(routes,origin,dest):
            road=routes['road']
            return ((road['metres']+1999)//2000,['road']) if road['open'] else None
        def move(db,kind,actor,location):
            self.assertEqual(kind,'actor')
            db.execute('update actors set current_location_id=? where id=?',(location,actor))
        def publish(db,claim,evidence,actor,observation):
            self.assertEqual(val(db,'select current_location_id from actors where id=?',(actor,)),20)
            eid=db.execute('insert into claim_evidence(claim,source,polarity) values(?,?,?)',
                (claim,actor,evidence['polarity'])).lastrowid
            return eid,N(as_dict=lambda:{'stance':'accepts' if evidence['polarity']=='supports' else 'rejects'})
        s.api=N(travel=travel,ecology=N(_move_subject=move),split=lambda *args:([],[]))
        s.sim=N(current_day=lambda db:1)
        s.enable_exploration=Mock()
        s.advance=Mock(side_effect=AssertionError('Verification advanced the shared clock'))
        s.partners=Mock(return_value=[])
        s.meal_view=Mock(return_value=None)
        s.score_action=Mock(return_value=100)
        s.layout=Mock(return_value={'rooms':[dict(x=0,y=0,w=2,h=1)]})
        s.mask=Mock(return_value=(None,[]))
        s.find_room=Mock(return_value=[(0,0),(1,0)])
        s.path=Mock(return_value=[(1,0),(0,0)])
        s.memory=Mock(return_value=.8)
        s.map=Mock(return_value=('verified-map',[0,0]))
        s.publish_evidence=publish
        s.reward_need=Mock()
        return s,route

    def schedule(self,c,s):
        s.schedule_frontier_actor(c,48,2,True,set())
        saved=c.execute('select action,kind,started_tick,due_tick,status from sched_activities').fetchone()
        self.assertEqual(tuple(saved),('frontier:48:2','verify:map',48,52,'running'))
        self.assertEqual(val(c,'select consumed_action from sched_instructions'),None)
        return saved[0]

    def settle(self,c,s,action,now):
        c.execute('update explore_clock set tick=?',(now,))
        s.settle_frontier_actor(c,(action,2,'verify:map',48,52,10,10,1,0),now)

    def test_verification_uses_existing_evidence_pipeline_and_consumes_only_after_completion(self):
        for expected,reported in (('confirmed',[0,0]),('contradicted',[9,9])):
            with self.subTest(expected=expected),connect(':memory:') as c:
                s,route=self.fixture(c,reported)
                original=digest(c)
                outcomes=[]
                for replay in range(2):
                    c.execute('begin immediate')
                    action=self.schedule(c,s)
                    self.settle(c,s,action,51)
                    self.assertEqual(val(c,'select count(*) from claim_evidence'),0)
                    self.assertEqual(val(c,'select result from sched_actions'),None)
                    with patch('rpg_world.characters.capacity_check',return_value={'degree':'success','roll':19}):
                        self.settle(c,s,action,52)
                    s.advance.assert_not_called()
                    self.assertEqual(s.clock(c),52)
                    self.assertEqual(val(c,'select status from explore_objectives'),expected)
                    self.assertEqual(val(c,'select count(*) from claim_evidence'),1)
                    self.assertEqual(val(c,'select count(*) from explore_learning'),1)
                    self.assertEqual(val(c,'select current_location_id from actors where id=2'),10)
                    self.assertEqual(val(c,'select count(*) from explore_position'),0)
                    self.assertEqual(val(c,'select consumed_action from sched_instructions'),action)
                    receipt=s.outcomes(c,2)['activities'][0]['outcome']
                    self.assertEqual((receipt['status'],receipt['actual'],receipt['reported']),(expected,[0,0],reported))
                    outcomes.append(digest(c))
                    c.rollback()
                    self.assertEqual(digest(c),original)
                self.assertEqual(outcomes[0],outcomes[1])

    def test_changed_route_blocked_access_and_failed_check_do_not_consume_instruction(self):
        for failure in ('route','access','challenge'):
            with self.subTest(failure=failure),connect(':memory:') as c:
                s,route=self.fixture(c,[0,0])
                c.execute('begin immediate')
                action=self.schedule(c,s)
                if failure=='route':
                    route['road']['metres']=4100
                    c.execute('update explore_sites set route=?',(dump(route),))
                elif failure=='access':s.find_room.return_value=None
                with patch('rpg_world.characters.capacity_check',return_value={'degree':'failure','roll':1}):
                    self.settle(c,s,action,52)
                s.advance.assert_not_called()
                s.reward_need.assert_not_called()
                self.assertEqual(s.clock(c),52)
                self.assertEqual(val(c,'select status from explore_objectives'),'pending')
                self.assertIsNone(val(c,'select consumed_action from sched_instructions'))
                self.assertEqual(val(c,'select count(*) from claim_evidence'),0)
                self.assertEqual(val(c,'select count(*) from explore_learning'),0)
                self.assertEqual(val(c,'select current_location_id from actors where id=2'),10)
                self.assertEqual(val(c,'select count(*) from explore_position'),0)
                outcome=json.loads(val(c,'select result from sched_actions'))['outcome']
                self.assertEqual(outcome['status'],{'route':'invalidated','access':'access_blocked','challenge':'challenge_failed'}[failure])
                self.assertEqual(val(c,'select count(*) from explore_checks'),int(failure=='challenge'))
                c.rollback()

    def test_no_open_route_means_no_verification_candidate(self):
        with connect(':memory:') as c:
            s,route=self.fixture(c,[0,0])
            route['road']['open']=False
            c.execute('update explore_sites set route=?',(dump(route),))
            self.assertNotIn('verify:map',s.decide(c,2)['scores'])


class CanonicalRuntimeOperations(unittest.TestCase):
    def test_idle_event_wait_is_conservative_and_food_access_wakes_only_hungry_waiters(self):
        with connect(':memory:') as c:
            c.executescript("""
                create table sched_biology(id text primary key,sleep_threshold real);
                insert into sched_biology values('physical',45),('unknown',45),('ordinary',45);
                create table sched_actor_biology(actor integer primary key,model text);
                insert into sched_actor_biology values(1,'physical'),(2,'physical'),(3,'unknown'),(4,'ordinary');
                create table sched_biology_capabilities(model text,activity text);
                insert into sched_biology_capabilities values('physical','sleep'),('physical','eat'),
                    ('unknown','*'),('ordinary','sleep'),('ordinary','family'),('ordinary','social'),
                    ('ordinary','survey'),('ordinary','verify'),('ordinary','work');
                create table explore_visits(actor integer);
                create table explore_objectives(actor integer);
                create table work_sites(actor integer);
                create table explore_minds(actor integer primary key,payload text);
                insert into explore_minds values(1,'{"needs":{"hunger":30}}'),(2,'{"needs":{"hunger":5}}'),
                    (4,'{"needs":{"hunger":50}}');
                create table sched_actor_detail(actor integer primary key,need_state text);
                insert into sched_actor_detail values(4,'shared');
                create table sched_need_values(state text,need text,number_text text);
                insert into sched_need_values values('shared','hunger','14');
                create table sched_reconsider(actor integer primary key,due_tick integer);
                insert into sched_reconsider values(1,null),(2,null),(4,null);
            """)
            def d(**needs):return {'needs':needs,'scores':{'idle':-100,'sleep':-101}}
            self.assertTrue(runtime.idle_waits_for_event(c,1,d(hunger=30,fatigue=10),set()))
            self.assertFalse(runtime.idle_waits_for_event(c,1,d(hunger=30,fatigue=10),{1}))
            self.assertTrue(runtime.idle_waits_for_event(c,1,d(hunger=5,fatigue=10),{1}))
            self.assertFalse(runtime.idle_waits_for_event(c,1,d(hunger=5,fatigue=45),set()))
            self.assertFalse(runtime.idle_waits_for_event(c,3,d(hunger=0,fatigue=0),set()))
            self.assertTrue(runtime.idle_waits_for_event(c,4,d(hunger=0,fatigue=0,social=0,family_responsibility=0),set()))
            self.assertFalse(runtime.idle_waits_for_event(c,4,d(social=10),set()))
            self.assertFalse(runtime.idle_waits_for_event(c,4,d(family_responsibility=10),set()))
            for table in ('explore_visits','explore_objectives','work_sites'):
                c.execute(f'insert into {table} values(4)')
                self.assertFalse(runtime.idle_waits_for_event(c,4,d(),set()))
                c.execute(f'delete from {table}')
            c.commit()
            before=digest(c)
            c.execute('begin immediate')
            runtime.wake_idle_food_access(c,{1,2,4})
            self.assertEqual([r[0] for r in c.execute('select actor from sched_reconsider order by actor')],[2,4])
            c.execute("update sched_need_values set number_text='15' where state='shared'")
            runtime.wake_idle_food_access(c,{2,4})
            self.assertEqual([r[0] for r in c.execute('select actor from sched_reconsider order by actor')],[2])
            c.rollback()
            self.assertEqual(digest(c),before)

    def test_candidate_gate_crossings_wake_specialist_actors_without_native_profiles(self):
        with connect(':memory:') as c:
            c.executescript("""
                create table sched_biology(id text primary key,sleep_threshold real);
                insert into sched_biology values('physical',5);
                create table sched_actor_biology(actor integer primary key,model text);
                insert into sched_actor_biology values(1,'physical'),(2,'physical'),(3,'physical');
                create table explore_minds(actor integer primary key,payload text);
                insert into explore_minds values(1,'{"needs":{"fatigue":9,"hunger":2}}'),
                    (2,'{"needs":{"family_responsibility":9,"social":9}}'),
                    (3,'{"needs":{"fatigue":5,"hunger":2}}');
            """)
            def awake(character,hours):
                for k in character['needs']:character['needs'][k]+=1
            self.assertEqual(advance_actor_minds(c,1,awake),[1,2])

    def test_actor_scoped_new_knowledge_invalidates_an_idle_event_wait(self):
        from rpg_world.environment import record_path_knowledge
        from rpg_world.information import register_map_objective
        with connect(':memory:') as c:
            c.executescript("""
                create table sched_reconsider(actor integer primary key,due_tick integer);
                insert into sched_reconsider values(1,null),(2,null),(3,null);
                create table explore_visits(run text,actor integer,site integer,room integer,kind text,tick integer,observed text);
                create table explore_objectives(id text primary key,run text,map_id text,actor integer,claim integer,status text,payload text);
            """)
            before=digest(c)
            c.execute('begin immediate')
            record_path_knowledge(c,'run',1,10,20,'observation',100,{'objects':[]})
            register_map_objective(c,'run','map',2,3,{'site':10,'room':20})
            self.assertEqual([r[0] for r in c.execute('select actor from sched_reconsider order by actor')],[3])
            c.rollback()
            self.assertEqual(digest(c),before)

    def test_native_background_deadlines_are_independent_of_actor_reviews(self):
        with connect(':memory:') as c:
            c.executescript("""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active'),(2,'character','active'),
                    (3,'character','dead'),(4,'organization','active');
                create table simulation_profiles(actor_id integer primary key,cadence_days integer,next_review_day integer);
                insert into simulation_profiles values(1,5,90),(2,10,6),(3,1,6),(4,4,100);
                create table background_processes(id integer primary key,actor_id integer,last_resolved_day integer,active integer);
                insert into background_processes values(3,1,1,1),(1,4,1,1),(7,1,2,1),
                    (2,2,1,1),(4,3,1,1),(5,1,0,0);
            """)
            self.assertIsNone(runtime.next_native_background_day(c,1,4))
            self.assertEqual(runtime.next_native_background_day(c,4,20),5)
            self.assertEqual(runtime.next_native_background_day(c,6,20),7)
            c.commit()
            before=digest(c);resolved=[]
            def resolve(db,process,day):
                resolved.append((process['id'],day))
                db.execute('update background_processes set last_resolved_day=? where id=?',(day,process['id']))
            c.execute('begin immediate')
            self.assertEqual(runtime.resolve_due_native_background(c,6,resolve),{'resolved':2})
            self.assertEqual(resolved,[(1,6),(3,6)])
            self.assertEqual(runtime.resolve_due_native_background(c,6,resolve),{'resolved':0})
            self.assertEqual(runtime.next_native_background_day(c,6,20),7)
            self.assertEqual(runtime.resolve_due_native_background(c,7,resolve),{'resolved':1})
            self.assertEqual(resolved[-1],(7,7))
            self.assertEqual([tuple(r) for r in c.execute('select actor_id,next_review_day from simulation_profiles order by actor_id')],
                [(1,90),(2,6),(3,6),(4,100)])
            c.rollback()
            self.assertEqual(digest(c),before)

    def test_native_role_clock_ignores_decision_wakeups_and_uses_elapsed_days(self):
        with connect(':memory:') as c:
            c.executescript("""
                create table actors(id integer primary key,status text);
                insert into actors values(1,'active'),(2,'active'),(3,'dead'),(4,'active');
                create table simulation_profiles(actor_id integer primary key,cadence_days integer,next_review_day integer);
                insert into simulation_profiles values(1,5,90),(2,10,6),(3,1,6),(4,3,100);
                create table sched_native_role_reviews(actor integer primary key references actors(id),last_resolved_day integer not null);
            """)
            runtime.synchronize_native_role_reviews(c,3)
            self.assertEqual([tuple(r) for r in c.execute('select * from sched_native_role_reviews order by actor')],
                [(1,3),(2,3),(4,3)])
            c.execute('update sched_native_role_reviews set last_resolved_day=1 where actor=1')
            c.commit()
            before=digest(c);resolved=[];logger=object()
            def resolve(db,actor,elapsed,*,event_logger):
                self.assertIs(db,c);self.assertIs(event_logger,logger)
                resolved.append((actor,elapsed))
            c.execute('begin immediate')
            self.assertIsNone(runtime.next_native_role_day(c,3,5))
            self.assertEqual(runtime.next_native_role_day(c,3,20),6)
            c.execute('update simulation_profiles set next_review_day=4 where actor_id=2')
            runtime.synchronize_native_role_reviews(c,4)
            self.assertEqual(runtime.resolve_due_native_roles(c,4,resolve,logger),{'resolved':0})
            self.assertEqual(runtime.resolve_due_native_roles(c,7,resolve,logger),{'resolved':2})
            self.assertEqual(resolved,[(1,6),(4,4)])
            self.assertEqual(runtime.resolve_due_native_roles(c,7,resolve,logger),{'resolved':0})
            self.assertEqual(runtime.next_native_role_day(c,7,20),10)
            self.assertEqual([tuple(r) for r in c.execute('select * from sched_native_role_reviews order by actor')],
                [(1,7),(2,3),(4,7)])
            c.execute("update actors set status='dead' where id=2")
            runtime.synchronize_native_role_reviews(c,8)
            self.assertIsNone(c.execute('select actor from sched_native_role_reviews where actor=2').fetchone())
            c.execute("update actors set status='active' where id=2")
            runtime.synchronize_native_role_reviews(c,9)
            self.assertEqual(c.execute('select last_resolved_day from sched_native_role_reviews where actor=2').fetchone()[0],9)
            c.rollback()
            self.assertEqual(digest(c),before)
            c.execute('begin immediate')
            def fail(db,actor,elapsed,*,event_logger):
                db.execute('update simulation_profiles set next_review_day=1000 where actor_id=?',(actor,))
                raise RuntimeError('native resolver failed')
            with self.assertRaisesRegex(RuntimeError,'native resolver failed'):
                runtime.resolve_due_native_roles(c,7,fail,logger)
            self.assertEqual(c.execute('select last_resolved_day from sched_native_role_reviews where actor=1').fetchone()[0],1)
            c.rollback()
            self.assertEqual(digest(c),before)

    def test_character_event_wakes_native_and_subday_review_without_delaying_earlier_work(self):
        with connect(':memory:') as c:
            c.executescript("""
                create table simulation_profiles(actor_id integer primary key,next_review_day integer not null);
                insert into simulation_profiles values(1,20),(2,3),(3,40);
                create table sched_reconsider(actor integer primary key,due_tick integer not null);
                insert into sched_reconsider values(1,200),(2,210),(3,220),(4,230);
            """)
            before=digest(c)
            c.execute('begin immediate')
            runtime.wake_character_reviews(c,[4,2,1,2],5)
            self.assertEqual([tuple(r) for r in c.execute('select * from simulation_profiles order by actor_id')],
                [(1,5),(2,3),(3,40)])
            self.assertEqual([tuple(r) for r in c.execute('select * from sched_reconsider order by actor')],[(3,220)])
            after=digest(c)
            runtime.wake_character_reviews(c,[1,2,4],5)
            self.assertEqual(digest(c),after)
            c.rollback()
            self.assertEqual(digest(c),before)

    def test_native_camera_release_preserves_autonomous_character_identity(self):
        with connect(':memory:') as c:
            c.executescript("""
                create table actors(id integer primary key);
                insert into actors values(7),(8);
                create table player_state(id integer primary key,player_actor_id integer,current_location_id integer);
                insert into player_state values(1,7,12);
            """)
            c.execute('savepoint camera')
            runtime.release_native_camera(c)
            self.assertEqual(tuple(c.execute('select player_actor_id,current_location_id from player_state').fetchone()),(None,None))
            self.assertEqual([r[0] for r in c.execute('select id from actors order by id')],[7,8])
            runtime.release_native_camera(c)
            c.execute('rollback to camera')
            self.assertEqual(tuple(c.execute('select player_actor_id,current_location_id from player_state').fetchone()),(7,12))

    def test_action_score_tie_break_is_order_independent(self):
        from rpg_world.characters import best_scored_action
        self.assertEqual(best_scored_action({'z':4,'a':4,'higher':5}),'higher')
        self.assertEqual(best_scored_action({'z':4,'a':4}),'z')
        self.assertEqual(best_scored_action({'a':4,'z':4}),'z')
        with self.assertRaises(ValueError):
            best_scored_action({})

    def test_exit_interior_preserves_operation_order_and_caller_rollback(self):
        from rpg_world.environment import leave_interior
        with connect(':memory:') as c:
            c.executescript('create table explore_position(actor integer primary key, x integer);'
                            'insert into explore_position values(1,10),(2,20);')
            before=digest(c);calls=[]
            def move(conn,actor,site,path):
                self.assertIs(conn,c);calls.append(('walk',actor,site,path))
                c.execute('update explore_position set x=? where actor=?',(path[-1][0],actor))
            def native_move(conn,kind,actor,parent):
                self.assertEqual(c.execute('select x from explore_position where actor=1').fetchone()[0],2)
                calls.append(('native',kind,actor,parent))
            def advance(conn,ticks):
                self.assertEqual([tuple(r) for r in conn.execute('select * from explore_position')],[(2,20)])
                calls.append(('advance',ticks))
            runtime=N(move=move,api=N(ecology=N(_move_subject=native_move)),advance=advance)
            path=[(3,0),(2,0)]
            c.execute('begin immediate')
            leave_interior(runtime,c,1,9,8,path,3)
            self.assertEqual(calls,[('walk',1,9,path),('native','actor',1,8),('advance',3)])
            c.rollback()
            self.assertEqual(digest(c),before)

    def test_need_contract_refresh_keeps_native_call_order_and_validation(self):
        from rpg_world.economy import refresh_need_contracts
        calls=[];world=N(tick=4);report=N(generated=[])
        def update(w):
            self.assertIs(w,world);calls.append('needs')
        def generate(w,r):
            self.assertIs(w,world);self.assertIs(r,report)
            calls.append('generate');r.generated.append('contract')
        board=N(generate=generate)
        def validate(w,b):
            self.assertIs(w,world);self.assertIs(b,board)
            self.assertEqual(report.generated,['contract']);calls.append('validate')
        self.assertIs(refresh_need_contracts(world,N(update=update),board,lambda:report,validate),report)
        self.assertEqual(calls,['needs','generate','validate'])


# Runtime boundary
ROOT = Path(__file__).resolve().parents[1]
MODULES = {'__init__', '__main__', 'characters', 'economy', 'environment',
           'information', 'population', 'runtime', 'state', 'story', 'supply', 'upstream', 'world'}


class RuntimeBoundaryTest(unittest.TestCase):
    def test_clean_runtime_boundary(self):
        self.assertFalse((ROOT/'migration').exists())
        self.assertFalse((ROOT/'finished-migration').exists())
        self.assertFalse((ROOT/'docs/evidence').exists())
        self.assertFalse((ROOT/'configuration/implementation-checksums.json').exists())
        modules = list((ROOT/'rpg_world').glob('*.py'))
        self.assertEqual({p.stem for p in modules}, MODULES)
        for p in modules:
            for node in ast.walk(ast.parse(p.read_text())):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or '']
                else:
                    continue
                for name in names:
                    self.assertNotIn(name.split('.')[0], ('migration', 'finished_migration', 'tests'))

    def test_runtime_does_not_implement_fixture_storage(self):
        modules = (ROOT/'rpg_world').glob('*.py')
        fixture_formats=('integration_checkpoint','integration_actor_memory','integration_popsim',
                         'integration_aeon','integration_questless','integration_aevum',
                         'integration_receipts')
        for p in modules:
            code=p.read_text()
            for name in fixture_formats:
                self.assertNotIn(name,code,(p.name,name))
            self.assertNotIn('pickle.loads',code,p.name)
        self.assertFalse(hasattr(economy,'settle_native_trade'))
        self.assertFalse(hasattr(information,'witness_inference'))


    def test_no_serialized_board_or_retired_worker_profiles(self):
        for root in (ROOT/'rpg_world',ROOT/'tests'/'scenarios'):
            for path in root.glob('*.py'):
                code=path.read_text()
                self.assertNotIn('integration_questless',code,path.name)
                self.assertNotIn('integration_popsim',code,path.name)
                self.assertNotIn('integration_actor_memory',code,path.name)
                self.assertNotIn('pickle.loads',code,path.name)
                self.assertNotIn('pickle.dumps',code,path.name)
                self.assertNotIn('espionage_pending_benchmark',code,path.name)


# Runtime candidate extraction
class CandidateExtraction(unittest.TestCase):
    def test_supply_layer_compatibility(self):
        self.assertFalse(hasattr(information,'SupplyScheduler'))
        for name in ('RegionalSupplyOperations','SUPPLY_SCHEMA','reconcile_supply_shipments'):
            self.assertFalse(hasattr(economy,name),name)
        self.assertIs(information.NewsScheduler.__bases__[0],supply.SupplyScheduler)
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

    def test_party_values_use_solo_fallback(self):
        for reliability in (0,.5,1):
            new=expedition_action_values(.4,.8,reliability,100,10)
            self.assertAlmostEqual(new['solo_ev'],40)
            self.assertAlmostEqual(new['team_ev'],reliability*30+(1-reliability)*40)
            self.assertEqual([a['name'] for a in new['actions']],['solo','team','family'])

    def test_native_decisions_and_outcome_filter(self):
        import json
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript("create table interactions(id integer primary key,status,recipient_actor_id,proposer_actor_id);"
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

# Runtime extraction pass80
class RuntimeExtraction80(unittest.TestCase):
    def test_snapshot_hash_calendar_and_rollback(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table explore_minds(actor integer primary key,payload text not null);')
            raw='{"x": 1}';h=sha(raw)
            c.execute('insert into explore_minds values(7,?)',(raw,))
            seed_espionage(c,96,{'x':1},{'x':1});c.commit()
            self.assertEqual(actor_mind(c,7),{'x':1})
            c.execute('begin')
            persist_actor_mind(c,7,{'x':2})
            self.assertEqual(actor_mind(c,7),{'x':2})
            c.rollback()
            self.assertEqual(actor_mind(c,7),{'x':1})
            c.execute("update explore_minds set payload='not JSON' where actor=7")
            with self.assertRaises(json.JSONDecodeError):actor_mind(c,7)
            c.rollback()
            c.execute('begin')
            seed_espionage(c,97,{'x':2},{'x':3})
            self.assertEqual(read_espionage_state(c,expected_tick=97),(97,{'x':2},{'x':3}))
            with self.assertRaises(ValueError):read_espionage_state(c,expected_tick=98)
            c.rollback()
            self.assertEqual(read_espionage_state(c),(96,{'x':1},{'x':1}))
            c.execute("update espionage_state set payload='{}'")
            with self.assertRaises(AssertionError):read_espionage_state(c)

    def test_need_projection_and_cycle_are_explicit(self):
        ch={'hours':[]}
        apply_daily_need_cycle(ch,lambda ch,h:ch['hours'].append(h),lambda ch,h:ch['hours'].append(h),
                              awake_hours=16,sleep_hours=8)
        self.assertEqual(ch['hours'],[16,8])

    def test_new_interactions_and_belief_gates(self):
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript("create table model_requests(id,input_json);create table interactions(id integer primary key,proposer_actor_id,recipient_actor_id,status);"
                "insert into interactions values(1,2,3,'accepted');"
                "create table actors(id integer primary key,current_location_id);insert into actors values(2,5),(3,5),(4,7),(5,null);"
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
            db=Path(d)/'x.db'
            with sqlite3.connect(db) as c:c.execute('create table fixture(x)')
            with sqlite3.connect(db) as c:self.assertEqual(database_digest(db),digest(c))

# Runtime extraction pass81
class RuntimeExtraction81(unittest.TestCase):
    def test_loom_full_context_and_single_actor_modes(self):
        states=[]
        def evaluate(state,rule,ctx):
            states.append((state,rule,ctx))
            return {'roll':10,'degree':'success'}
        api=N(evaluate_action=evaluate,make_context=lambda state,actor,seed:(actor,seed))
        roles={'nav':{1:8,2:0},'guard':{1:0,2:8}}
        historical=expedition_role_checks(api,[1,2],roles,15,5,full_context=True)
        self.assertTrue(historical['success'])
        self.assertEqual([set(x[0]['entities']) for x in states],[{'1','2'},{'1','2'}])
        states.clear()
        self.assertEqual(expedition_role_checks(api,[1,2],roles,15,5),historical)
        self.assertEqual([set(x[0]['entities']) for x in states],[{'1'},{'2'}])
        state=loom_state([1,2],epoch=100,world_seed=42)
        roll_in_state(state,2,4,12,7,evaluate,api.make_context)
        self.assertIs(states[-1][0],state)

    def test_snapshot_persistence_roundtrip_and_rejection(self):
        @dataclass
        class Economy:
            positions:dict
            holdings:dict
        with sqlite3.connect(':memory:') as c:
            from rpg_world.economy import persist_reservations,restore_reservations
            c.executescript('create table explore_minds(actor integer primary key,payload text not null);')
            e=local_stock_projection(lambda:Economy({},{}),1,7,'food:3',5)
            c.execute('begin')
            persist_reservations(c,e,144)
            self.assertEqual(restore_reservations(c,Economy,144),e)
            c.execute("insert into explore_minds values(1,'{}'),(2,'{}')")
            persist_actor_mind(c,1,{'needs':{'hunger':4}})
            self.assertEqual(actor_mind(c,1),{'needs':{'hunger':4}})
            self.assertEqual(actor_mind(c,2),{})
            c.execute("update procurement_reservations set sha256='bad'")
            with self.assertRaises(ValueError):restore_reservations(c,Economy,144)

    def test_layout_graph_object_policy_and_diagonal_routes(self):
        import numpy as np
        layout={'rooms':[{'x':0,'y':0,'w':1,'h':1,'connected_to':[1]},
                         {'x':1,'y':1,'w':1,'h':1,'connected_to':[0]}]}
        self.assertEqual(len(list(validated_rooms(layout))),2)
        self.assertEqual(list(layout_objects([[8,0],[0,8]],enumerate(layout['rooms']),{8:'BED'})),
                         [(0,0,0,'BED'),(1,1,1,'BED')])
        with self.assertRaises(AssertionError):list(layout_objects([[0,8]],enumerate(layout['rooms']),{8:'BED'}))
        layout['rooms'][0]['connected_to']=[-1]
        with self.assertRaises(AssertionError):list(validated_rooms(layout))
        mask=np.ones((3,3))
        self.assertEqual(validate_navigation_path(mask,(0,0),[(1,1),(2,2)],destination=(2,2),allow_diagonal=True),(2,2))
        with self.assertRaises(AssertionError):validate_navigation_path(mask,(0,0),[(1,1)])
        with self.assertRaises(AssertionError):
            room_navigation_preview(mask,mask,dict(x=2,y=2,w=1,h=1),(0,0),lambda *a:[(2,2)],permitted=True)

    def test_access_context_lifetime_and_identity_shape(self):
        @dataclass
        class Assessment: permitted:bool
        layout=dict(width=3,height=1,rooms=[dict(x=i,y=0,w=1,h=1,room_type='common_room') for i in range(3)])
        prop=property_projection('site',None,[0,23],layout)
        created=[]
        def ecs():
            obj=object();created.append(obj);return obj
        def evaluate(sim,actor,p,**kw):return Assessment(True)
        a=upstream.property_access_matrix(layout,prop,[5],[9],evaluate,ecs,include_actor=False)
        self.assertEqual(len(created),1)
        self.assertEqual(a,[dict(room=i,permitted=True) for i in range(3)])
        b=upstream.property_access_matrix(layout,prop,[5],[9],evaluate,ecs,include_hour=True,fresh_per_room=True)
        self.assertEqual(len(created),4)
        self.assertEqual(b,[dict(room=i,permitted=True,actor=5,hour=9) for i in range(3)])

    def test_native_location_and_arrival_consistency(self):
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript("create table locations(id integer primary key,name,kind,parent_location_id,notes);"
                            "insert into locations values(1,'parent','region',null,'{}');"
                            "create table actors(id integer primary key,current_location_id);insert into actors values(1,1);"
                            "create table travel_plans(id,subject_id,status,current_location_id);")
            site=register_site_layout(c,1,'site','{"rooms":[]}')
            c.execute("insert into travel_plans values(3,1,'arrived',?)",(site,))
            with self.assertRaises(AssertionError):expedition_progress(c,{1:3},target=site)
            move_actor_verified(c,lambda c,k,a,l:c.execute('update actors set current_location_id=? where id=?',(l,a)),1,site,origin=1)
            self.assertTrue(expedition_progress(c,{1:3},target=site)['arrived'])
            with self.assertRaises(AssertionError):expedition_progress(c,{1:3},target=1)
            with self.assertRaises(AssertionError):expedition_progress(c,{2:3},target=site)

# Runtime extraction pass82
class Pass82(unittest.TestCase):
    def test_quest_projection_clock_mismatch_rolls_back(self):
        with sqlite3.connect(':memory:') as c:
            c.execute('create table calendar(day)');c.execute('insert into calendar values(20)');c.commit()
            sim=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],
                  advance_connection=lambda c,n:c.execute('update calendar set day=day+?',(n,)))
            class Quest:
                day=7
                def step(self,n):self.day+=n
            with c:
                self.assertEqual(advance_quest_projection(c,Quest(),sim,3),23)
            class Wrong(Quest):
                def step(self,n):self.day+=n+1
            with self.assertRaises(AssertionError),c:
                advance_quest_projection(c,Wrong(),sim,2)
            self.assertEqual(sim.current_day(c),23)

    def test_terminal_projections_and_stale_drafts_are_not_settlements(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
              create table opportunity_proposals(id,status,fulfilled_day,metadata_json);
              create table opportunity_agreements(proposal_id,status,end_day);
              insert into opportunity_proposals values(1,'accepted',null,'{"external_contract":"a"}'),
                (2,'draft',null,'{"external_contract":"b"}'),(3,'draft',null,'{"external_contract":"c"}');
              insert into opportunity_agreements values(1,'active',null);
            """)
            c.execute('begin immediate')
            project_procurement_terminal(c,1,'fulfilled',12)
            project_procurement_terminal(c,1,'expired',13,draft_expiry_only=True)
            changed=reconcile_procurement(c,lambda cid:'expired' if cid=='b' else 'open')
            self.assertEqual([x['proposal'] for x in changed],[2])
            self.assertEqual(reconcile_procurement(c,lambda cid:'expired' if cid=='b' else 'open'),[])
            self.assertEqual(c.execute('select status,fulfilled_day from opportunity_proposals where id=1').fetchone(),('fulfilled',12))
            self.assertEqual(c.execute('select status,end_day from opportunity_agreements').fetchone(),('fulfilled',12))
            self.assertEqual(procurement_shortfall({'1':{'food':1,'coin':0},'2':{'food':0,'coin':4}},1,2,2,5),
                             dict(gap=5,affordable=2,unaffordable=3,unfilled=1))

    def test_remote_sources_and_injuries_are_not_observed(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table actors(id integer primary key,current_location_id);insert into actors values(1,10),(2,10),(3,11)')
            n=N(get_links_for_event=lambda k:[N(predicted_value=.7)] if k=='lead:2' else self.fail('remote or self memory used'))
            scores,_=local_informant_scores(c,lambda ch,w,a:{'score':ch['activity_preferences']['socialize']},
                lambda:{'day':1,'hour':10},1,[1,2,3],n,connection=57)
            self.assertEqual(scores,{2:70})
            with self.assertRaises(ValueError):
                publish_location_lead(c,None,None,3,1,10,'here',claim_key='lead')
            with self.assertRaises(ValueError):
                observed_injury_inference(c,1,3,None,None,None,None,tick=1,presence_statement='observed')

    def test_family_duration_and_planning_projection(self):
        mind={'needs':{'family_responsibility':80}}
        def resolve(w,c,a):
            c['needs']['family_responsibility']-=40;w['hour']+=1
            return {'duration_hours':1}
        r,n=resolve_family_activity(resolve,lambda *a:None,mind,2,100,require_same_day=True)
        self.assertEqual((n,mind['needs']['family_responsibility']),(2,40))
        with self.assertRaises(ValueError):
            resolve_family_activity(lambda *a:{'duration_hours':0},lambda *a:self.fail('zero activity'),mind,2,100)
        person={'condition':{},'preferences':{},'competencies':{'recipes':['prepare']},'routine':{}}
        v=perceived_state(lambda *args:args,1,100,person,{'food':1},[],source='direct observation',budget=3,commitment={})
        self.assertEqual(v[3]['food'],dict(value=1,tick=100,source='direct observation',confidence=1))
        self.assertEqual(v[6],['prepare'])

# Runtime extraction pass83
class Pass83(unittest.TestCase):
    def test_transitive_inference_prohibits_identity_assertion(self):
        facts={name:name for name in ('testimony','verify','review','identity','sanction')}
        rules={'a':({'testimony'},'verify'),'b':({'verify'},'review'),'c':({'identity'},'sanction')}
        def api(result):
            return N(build_demo_world=lambda:N(player_id='p'),Fact=N,FactInferenceRule=N,
                MysteryGraph=N(infer_events=lambda *a:[N(fact_id=x) for x in result]))
        self.assertEqual([e.fact_id for e in infer_known_facts(api(['verify','review']),facts,rules,{'testimony'},5)],
                         ['verify','review'])
        with self.assertRaises(AssertionError):
            infer_known_facts(api(['sanction']),facts,rules,{'testimony'},5)
        with self.assertRaises(ValueError):
            infer_known_facts(api([]),facts,{'bad':({'secret'},'verify')},{'testimony'},5)

    def test_shared_subday_clock_bounds(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,190);')
            c.execute('begin immediate')
            before=digest(c)
            for elapsed in (0,-1,2):
                with self.assertRaises(ValueError):advance_subday_clock(c,elapsed,expected_tick=190)
                self.assertEqual(digest(c),before)
            self.assertEqual(advance_subday_clock(c,1,expected_tick=190),191)
            self.assertEqual(exploration_time(c),(3,191))

    def test_mission_binding_and_in_place_worker_mutation(self):
        with sqlite3.connect(':memory:') as c:
            def update(description):
                snap={'missions':{'1':{'is_active':False,'rewards':{'intel_gathered':True},'target_entity_id':None,'description':description}}}
                seed_espionage(c,10,snap,[7])
            update('Investigate anonymous report 148')
            with self.assertRaises(AssertionError):completed_anonymous_mission(read_espionage_state(c,expected_tick=10)[1],1,48,False)
            update('Investigate anonymous report 48')
            self.assertEqual(completed_anonymous_mission(read_espionage_state(c,expected_tick=10)[1],1,48,False)['description'],'Investigate anonymous report 48')
        prior={'missions':{'1':{'is_active':True}}};rng=[1]
        def bad_worker(mode,request):
            request['snapshot']['missions']['1']['is_active']=False
            request['rng'].append(2)
            return dict(request,results=[])
        with self.assertRaises(AssertionError):verify_pending_mission(bad_worker,prior,10,rng=rng)
        self.assertTrue(prior['missions']['1']['is_active']);self.assertEqual(rng,[1])

    def test_unnamed_observation_and_testimony_do_not_grant_identity(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table actors(id integer primary key,current_location_id);insert into actors values(1,2),(3,2),(4,null);create table locations(id integer primary key,name);insert into locations values(2,"home")')
            memory={'3':{'where':'old'}}
            account={'suspect_eid':None,'identity_confidence':0,'description':{'shape':'unknown'}}
            key,_=note_anonymous_observation(c,lambda m,k,*a:m.update({k:list(a)}),memory,1,3,2,100,2,account)
            self.assertIn(key,memory)
            self.assertEqual(memory['3'],{'where':'old'})
            with self.assertRaises(AssertionError):publish_identity_allegation(c,None,1,1,account,3)
            with self.assertRaises(AssertionError):unverified_policy_vote(c,lambda *a:'adopted',[1,3,4],['no','no','yes'],False)

    def test_social_projection_excludes_unknown_location_and_keeps_direction(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table actors(id integer primary key,current_location_id,name default "Character",actor_type default "character",status default "active");insert into actors(id,current_location_id) values(3,9),(2,9),(1,null),(4,null);create table relationships(id integer primary key,actor_a_id,actor_b_id,stance,trust default 0,resentment default 0,updated_day default 0);insert into relationships(actor_a_id,actor_b_id,stance) values(3,2,30),(1,4,-20),(4,1,-20)')
            class Recognizer:
                def __init__(self,w):self.people=w.town.residents
                def _excavate_rivalries(self):return [N(subjects=(a,b)) for a in self.people for b in self.people if a.dislikes(b) and b.dislikes(a)]
                def _excavate_asymmetric_friendships(self):return [N(subjects=(a,b)) for a in self.people for b in a.friends if a not in b.friends]
            projection=relationship_projection(c,Recognizer)
            self.assertEqual(projection['rivalries'],[(1,4)])
            self.assertEqual(projection['local_rivalries'],[])
            self.assertEqual(projection['asymmetric_friendships'],[(3,2)])
            self.assertEqual({x['actor'] for x in social_interaction_candidates(c,projection,100)},{2,3})

    def test_identity_transmission_source_is_immutable_and_bad_recipe_rejected(self):
        original={'description':{'quality':1}}
        def mutate(report,**kw):
            report['description']['quality']=kw['propagation_depth']
            return report
        records=identity_transmission_series(mutate,original,1,.9,[1,2])
        self.assertEqual([r['description']['quality'] for r in records],[1,2])
        self.assertEqual(original,{'description':{'quality':1}})
        with self.assertRaises(ValueError):
            register_craft_order(None,None,None,1,2,3,'k','n',[(3,'material',0)],2)

# Scheduler
class SchedulerMigrationTest(unittest.TestCase):
    def test_meal_market_filter_excludes_work_sites_and_escrow(self):
        # Real seller selection SQL; the planner is a double only for this
        # inventory boundary, not a substitute for native meal/craft replay.
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table actors(id integer primary key,current_location_id integer);
                create table civilian_enterprises(id integer primary key,cash real,
                    location_id integer,status text);
                create table commercial_stock(id integer primary key,enterprise_id integer,
                    location_id integer,good_id integer,quantity real);
                create table work_sites(enterprise integer);
                create table work_config(escrow integer);
                create table explore_clock(tick integer);
                insert into explore_clock values(40);
                insert into actors values(645,51);
                insert into civilian_enterprises values
                    (1,0,51,'active'),(2,0,51,'active'),
                    (3,2,51,'active'),(106,4,51,'active');
                insert into commercial_stock values
                    (10,1,51,2,2),(20,2,51,2,2),(30,3,51,2,2);
                insert into work_sites values(1);
                insert into work_config values(2);
            """)
            c.executescript(runtime.SCHEMA)
            c.execute('insert into sched_accounts values(645,106,2)')
            accounts = {645: dict(enterprise=106,good=2,food=0,cash=4,location=51)}
            base = runtime.Scheduler.__new__(runtime.Scheduler)
            work = WorkScheduler.__new__(WorkScheduler)
            for scheduler in (base, work):
                scheduler.planning_person = Mock(return_value={
                    'condition': {}, 'preferences': {}, 'routine': {}})
                scheduler.View = Mock()
                scheduler.goal = Mock()
                scheduler.planner = Mock()
                scheduler.planner.choose.return_value = {
                    'selected': {'steps': [{'recipe': 'purchase'}, {'recipe': 'prepare'}]}}
            before = digest(c)
            self.assertEqual(base.meal_view(c,645,accounts)[0]['enterprise'],1)
            self.assertEqual(work.meal_view(c,645,accounts)[0]['enterprise'],3)
            self.assertEqual(digest(c),before)
            c.execute('delete from commercial_stock where enterprise_id=1')
            before = digest(c)
            self.assertEqual(base.meal_view(c,645,accounts)[0]['enterprise'],2)
            self.assertEqual(work.meal_view(c,645,accounts)[0]['enterprise'],3)
            self.assertEqual(digest(c),before)
            c.execute('delete from commercial_stock where enterprise_id=3')
            before = digest(c)
            self.assertIsNone(work.meal_view(c,645,accounts))
            self.assertEqual(digest(c),before)

    def test_specialist_dispatch_persists_receipts_across_midnight(self):
        # Test scheduler routing, not the native specialist handlers.
        for selected, method, status in (
            ('work:start:C-0001', 'job_action', 'in_progress'),
            ('work:deliver:C-0001', 'job_action', 'completed'),
            ('social:invite:142', 'social_action', 'invited'),
            ('market:bid', 'market_bid', 'unfilled'),
            ('market:delivery', 'food_delivery', 'completed'),
            ('aid:collect', 'aid_action', 'completed'),
            ('news:exchange:142', 'news_action', 'invited'),
        ):
            with self.subTest(selected=selected), sqlite3.connect(':memory:') as c:
                c.row_factory = sqlite3.Row
                c.executescript(runtime.SCHEMA + """
                    create table cohorts(id integer primary key);
                    create table actors(id integer primary key,actor_type text,status text,current_location_id integer);
                    insert into actors values(142,'character','active',5),(645,'character','active',5);
                    create table explore_clock(tick integer);
                    insert into explore_clock values(40);
                    create table explore_minds(actor integer primary key,payload text);
                    insert into explore_minds values(142,'{"needs":{}}'),(645,'{"needs":{}}');
                    insert into sched_roster values(142,40),(645,40);
                    insert into sched_config values(1,'fixture');
                """)
                scheduler = runtime.Scheduler.__new__(runtime.Scheduler)
                scheduler.sim = Mock()
                scheduler.sim.current_day.side_effect = lambda db: scheduler.clock(db)//48
                scheduler.decide = lambda db, actor: {'selected': selected, 'scores': {selected: 1, 'idle': -100}} if actor==645 else {'selected':'idle','scores':{'idle':0}}
                scheduler.check = Mock()
                def advance(db, n, *, settle_actors=False):
                    db.execute('update explore_clock set tick=tick+?', (n,))
                    db.execute('update sched_roster set observed_tick=observed_tick+?', (n,))
                    if settle_actors:scheduler.settle_activity_frontier(db,scheduler.clock(db))
                scheduler.advance = advance

                def handle(db, action, actor, decision):
                    self.assertEqual(scheduler.clock(db),int(action.split(':')[1])+1)
                    return {'status': status, 'duration': 1}
                handler = Mock(side_effect=handle)
                setattr(scheduler, method, handler)
                c.execute('savepoint dispatch')
                opening=digest(c)
                def run():
                    scheduler.simulate_tick(c)
                    receipt=scheduler.action_receipt(c,'frontier:40:645')
                    self.assertEqual(receipt['outcome']['status'],status)
                    self.assertEqual(receipt['tick_after'],41)
                    self.assertEqual(scheduler.action_receipt(c,'frontier:40:142')['selected'],'idle')
                    handler.assert_called_once_with(c,'frontier:40:645',645,
                        {'selected':selected,'scores':{selected:1,'idle':-100}})
                    self.assertEqual(tuple(c.execute("select started_tick,due_tick,finished_tick,status from sched_activities where action='frontier:40:645'").fetchone()),(40,41,41,'completed'))
                    before=digest(c)
                    self.assertEqual(scheduler.action_receipt(c,'frontier:40:645'),receipt)
                    self.assertEqual(digest(c),before)
                    handler.reset_mock()
                    return receipt,before
                first=run()
                c.execute('rollback to dispatch')
                self.assertEqual(digest(c),opening)
                self.assertEqual(run(),first)
                c.execute('release dispatch')
                c.execute('update explore_clock set tick=47')
                c.execute('update sched_roster set observed_tick=47')
                scheduler.simulate_tick(c)
                next_receipt=scheduler.action_receipt(c,'frontier:47:645')
                self.assertEqual(next_receipt['outcome']['status'],status)
                self.assertEqual(next_receipt['tick_after'],48)
                self.assertEqual(scheduler.action_receipt(c,'frontier:47:142')['tick_after'],48)
                handler.assert_called_once_with(c,'frontier:47:645',645,
                    {'selected':selected,'scores':{selected:1,'idle':-100}})

    def test_family_dispatch_reuses_completion_and_preserves_clock_ownership(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        scheduler.sim=N(current_day=lambda c:scheduler.clock(c)//48)
        scheduler.check=lambda c:None
        scheduler.partners=lambda c,actor:[2]
        scheduler.finish_family=Mock(return_value={'status':'completed'})
        scheduler.api=N(apply_awake_need_drift=lambda mind,hours:mind['needs'].__setitem__('family_responsibility',mind['needs']['family_responsibility']+hours*2))
        scheduler.sleep=lambda *args:None
        def resolve(world,mind,request):
            self.assertEqual(request['action_type'],'family_duty')
            # The upstream resolver's projected reward must never reach the
            # authoritative mind before the shared closing frontier.
            mind['needs']['family_responsibility']-=40
            return {'duration_hours':1}
        scheduler.resolve_action=resolve
        scheduler.recent=lambda *args:None
        scheduler.decide=lambda c,actor:{'scores':{'family':1,'idle':-100},'selected':'family'}
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+"""
                create table cohorts(id integer primary key);
                create table actors(id integer primary key,name text,actor_type text,status text,current_location_id integer);
                insert into actors values(1,'one','character','active',5),(2,'kin','character','active',5);
                create table explore_clock(tick integer);
                insert into explore_clock values(40);
                create table explore_minds(actor integer primary key,payload text);
                insert into explore_minds values(1,'{"needs":{"family_responsibility":80}}');
                insert into sched_roster values(1,40);
                insert into sched_config values(1,'fixture');
            """)
            c.execute('savepoint family')
            opening=digest(c)
            def run():
                scheduler.simulate_tick(c)
                self.assertEqual(actor_mind(c,1)['needs']['family_responsibility'],81)
                scheduler.finish_family.assert_not_called()
                scheduler.simulate_tick(c)
                actual=scheduler.action_receipt(c,'frontier:40:1')
                self.assertEqual(actual['outcome'],{'status':'completed','duration':2})
                self.assertEqual(actual['needs']['family_responsibility'],42)
                self.assertEqual(actual['tick_after'],42)
                scheduler.finish_family.assert_called_once_with(c,'frontier:40:1',1,[2],2)
                self.assertEqual(tuple(c.execute("select started_tick,due_tick,finished_tick,status from sched_activities").fetchone()),(40,42,42,'completed'))
                committed=digest(c)
                self.assertEqual(scheduler.action_receipt(c,'frontier:40:1'),actual)
                self.assertEqual(digest(c),committed)
                scheduler.finish_family.reset_mock()
                return actual,committed
            first=run()
            c.execute('rollback to family')
            self.assertEqual(digest(c),opening)
            self.assertEqual(run(),first)
            c.execute('rollback to family')
            scheduler.simulate_tick(c)
            scheduler.partners=lambda *args:[]
            scheduler.simulate_tick(c)
            self.assertEqual(scheduler.action_receipt(c,'frontier:40:1')['outcome']['status'],'invalidated')
            self.assertEqual(actor_mind(c,1)['needs']['family_responsibility'],82)
            scheduler.finish_family.assert_not_called()

    def test_collective_instruction_inheritance_and_cancellation(self):
        scheduler=runtime.InstructionOperations()
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+runtime.GROUP_SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active'),(2,'character','active'),(3,'character','active');
                create table explore_clock(tick integer);insert into explore_clock values(10);
                create table cohorts(id integer primary key,name text,location_id integer,population_estimate integer,status text);
                create table cohort_memberships(cohort_id integer,actor_id integer,membership_status text,joined_day integer,left_day integer);
                insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm) values(7,'fixture',48,48,0,0);
                insert into cohort_memberships values(7,1,'member',null,null),(7,3,'member',null,null);
                insert into sched_group_identities(cohort,uid,reserved_actor_id,actor) values(7,1,1,1),(7,2,2,null);
            """)
            c.execute('begin immediate')
            target={'cohort':7}
            with patch.object(runtime,'group_view',return_value={'location_id':1}):
                scheduler.instruct(c,'pack',target,'sleep',8,priority=4)
                scheduler.instruct(c,'pack',target,'sleep',8,priority=4)
                scheduler.instruct(c,'personal',2,'idle',8,priority=4)
                self.assertEqual(val(c,'select count(*) from sched_collective_members'),1)
                c.execute('update explore_clock set tick=12')
                c.execute("update cohort_memberships set membership_status='former' where actor_id=1")
                c.execute('update sched_group_identities set actor=2 where cohort=7 and uid=2')
                c.execute('savepoint promotion')
                scheduler.refresh_collective_instructions(c)
                inherited=val(c,"select execution from sched_collective_members where actor=2")
                self.assertEqual(tuple(c.execute('select issued_tick,activates_tick,expires_tick from sched_instructions where id=?',(inherited,)).fetchone()),(10,10,18))
                self.assertEqual(runtime.instruction_selection(c,2,12,{'sleep','idle'})[1][1],'sleep')
                c.execute('rollback to promotion')
                scheduler.refresh_collective_instructions(c)
                self.assertEqual(val(c,"select execution from sched_collective_members where actor=2"),inherited)
                self.assertEqual(runtime.instruction_selection(c,1,12,{'sleep','idle'})[1][1],'sleep')
                self.assertEqual(val(c,'select count(*) from sched_collective_members where actor=3'),0)
                c.execute('update sched_group_identities set retired=1 where cohort=7 and uid=1')
                scheduler.refresh_collective_instructions(c)
                self.assertIsNone(runtime.instruction_selection(c,1,12,{'sleep','idle'})[1])
                scheduler.cancel_instruction(c,'pack',target)
                self.assertEqual(runtime.instruction_selection(c,2,12,{'sleep','idle'})[1][1],'idle')
                self.assertIsNone(runtime.instruction_selection(c,1,12,{'sleep','idle'})[1])

    def test_representation_independent_instruction_admission_and_order(self):
        scheduler=runtime.InstructionOperations()
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+runtime.GROUP_SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active'),(2,'character','active');
                create table explore_clock(tick integer);insert into explore_clock values(10);
                create table cohorts(id integer primary key,name text,location_id integer,population_estimate integer,status text);
                create table cohort_memberships(cohort_id integer,actor_id integer,membership_status text,joined_day integer,left_day integer);
                insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm) values(7,'fixture',48,48,0,0);
                insert into sched_group_identities(cohort,uid,reserved_actor_id) values(7,1,1),(7,2,2);
            """)
            c.execute('begin immediate')
            group={'cohort':7}
            candidates={'sleep','idle'}
            with patch.object(runtime,'group_view',return_value={'location_id':1}):
                for choice,ticks,terms in (
                    ('sleep',0,{}),('sleep',8,{'priority':True}),
                    ('sleep',8,{'delay':-1}),('sleep',8,{'kind':'unknown'}),
                    ('idle',8,{'kind':'avoid'}),('sleep',8,{'window':(4,4)}),
                    ('sleep',8,{'kind':'goal','priority':101}),
                ):
                    errors=[]
                    for target in (1,group):
                        with self.assertRaises(ValueError) as failure:
                            scheduler.instruct(c,'invalid',target,choice,ticks,**terms)
                        errors.append(str(failure.exception))
                    self.assertEqual(errors[0],errors[1])
                self.assertEqual(val(c,'select count(*) from sched_instructions'),0)
                scheduler.instruct(c,'z-group',group,'sleep',8,priority=4)
                scheduler.instruct(c,'m-direct',1,'idle',8,priority=4)
                scheduler.instruct(c,'b-direct',2,'idle',8,priority=4)
                scheduler.instruct(c,'a-group',group,'sleep',8,priority=4)
                self.assertEqual(runtime.instruction_selection(c,group,10,candidates,subset_receipts=[])[1],
                                 ('a-group','sleep','once'))
                c.execute('savepoint promotion')
                before=digest(c)
                def promote():
                    c.execute("update sched_group_identities set actor=uid where cohort=7")
                    scheduler.refresh_collective_instructions(c)
                    for actor in (1,2):
                        _,request=runtime.instruction_selection(c,actor,10,candidates)
                        self.assertEqual(request[1],'sleep')
                        self.assertEqual(val(c,'select instruction from sched_collective_members where execution=?',(request[0],)),'a-group')
                    scheduler.cancel_instruction(c,'a-group',group)
                    self.assertEqual(runtime.instruction_selection(c,1,10,candidates)[1],('m-direct','idle','once'))
                    self.assertEqual(runtime.instruction_selection(c,2,10,candidates)[1],('b-direct','idle','once'))
                    return digest(c)
                expected=promote()
                c.execute('rollback to promotion')
                self.assertEqual(digest(c),before)
                self.assertEqual(promote(),expected)

    def test_native_social_cohort_requests_share_individual_execution(self):
        scheduler=runtime.InstructionOperations()
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+runtime.GROUP_SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active'),(2,'character','active'),(3,'character','active'),(4,'character','deceased');
                create table explore_clock(tick integer);insert into explore_clock values(48);
                create table cohorts(id integer primary key,name text,location_id integer,population_estimate integer,status text);
                insert into cohorts values(7,'Native cohort',5,8,'active'),(8,'Other cohort',5,1,'active');
                create table cohort_memberships(cohort_id integer,actor_id integer,membership_status text,joined_day integer,left_day integer);
                insert into cohort_memberships values(7,1,'member',0,null),(7,2,'member',0,null),
                    (7,3,'member',2,null),(7,4,'member',0,null),(8,1,'member',0,null);
                insert into sched_native_identities values(1,'background',1,2),(2,'native',0,2),(3,'native',0,3),(4,'native',0,4);
                create table goals(id integer primary key,actor_id integer,description text,priority integer,created_day integer,
                    target_day integer,progress real default 0,status text default 'active');
            """)
            c.execute('begin')
            opening=digest(c)
            c.execute('savepoint social_replay')
            def execute():
                group={'cohort':7}
                before=digest(c)
                with patch.object(scheduler,'project_collective_instruction',side_effect=ValueError('projection failed')):
                    with self.assertRaisesRegex(ValueError,'projection failed'):
                        scheduler.instruct(c,'failed',group,'native:work',100,priority=5)
                self.assertEqual(digest(c),before)
                result=scheduler.instruct(c,'team',group,'native:work',100,priority=5)
                self.assertEqual((result['scope'],result['known_members'],result['population_estimate']),('known_native_members',2,8))
                self.assertEqual([r[0] for r in c.execute('select actor from sched_collective_members order by actor')],[1,2])
                scheduler.instruct(c,'personal',1,'native:hold:current_commitments',priority=5)
                scheduler.instruct(c,'other-team',{'cohort':8},'native:work',100,priority=5)
                choices={'native:work','native:hold:current_commitments'}
                self.assertEqual(runtime.instruction_selection(c,1,48,choices)[1][0],'collective:["other-team",1]')
                self.assertEqual(runtime.instruction_selection(c,2,48,choices)[1][1],'native:work')
                self.assertIsNone(runtime.instruction_selection(c,3,48,choices)[1])
                c.execute('update explore_clock set tick=96')
                c.execute("update cohort_memberships set membership_status='former',left_day=2 where cohort_id=7 and actor_id=2")
                scheduler.refresh_collective_instructions(c)
                self.assertIsNone(runtime.instruction_selection(c,2,96,choices)[1])
                self.assertEqual(runtime.instruction_selection(c,3,96,choices)[1][1],'native:work')
                self.assertEqual(val(c,"select issued_tick from sched_instructions where id='collective:[\"team\",3]'"),48)
                report=scheduler.collective_outcomes(c,7)
                self.assertEqual(report['known_members'],2)
                self.assertEqual([m['actor'] for m in report['members']],[1,2,3])
                self.assertIsNone(report['members'][1]['cancelled_tick'])
                self.assertEqual(report['members'][1]['interrupted_tick'],96)
                self.assertEqual(report['members'][1]['interruption_reason'],runtime.MEMBERSHIP_SUSPENDED)
                # A rejoin restores the same unexpired request, not a new one.
                c.execute("update cohort_memberships set membership_status='member',joined_day=2,left_day=null where cohort_id=7 and actor_id=2")
                scheduler.refresh_collective_instructions(c)
                inherited=runtime.instruction_selection(c,2,96,choices)[1][0]
                self.assertEqual(inherited,'collective:["team",2]')
                self.assertEqual(tuple(c.execute("select issued_tick,activates_tick,expires_tick from sched_instructions where id=?",(inherited,)).fetchone()),(48,48,148))
                # Settle a once request through the shared receipt writer.
                action='frontier:96:2'
                c.execute('insert into sched_actions values(?,?,?,?,null)',(action,2,96,dump({'instruction':inherited})))
                runtime.Scheduler.__new__(runtime.Scheduler).complete_action(c,action,{'tick_after':96,'outcome':{'status':'completed'}})
                scheduler.instruct(c,'team-goal',group,'Maintain supplies',kind='goal',priority=50)
                scheduler.instruct(c,'already-paused',group,'Independent goal',kind='goal',priority=40)
                scheduler.instruct(c,'team-preference',group,'native:work',kind='prefer',priority=1)
                scheduler.instruct(c,'short-preference',group,'native:work',ticks=2,kind='prefer',priority=2)
                goal=val(c,"select native_goal from sched_instructions where id=?",('collective:["team-goal",2]',))
                paused=val(c,"select native_goal from sched_instructions where id=?",('collective:["already-paused",2]',))
                c.execute("update goals set progress=37 where id=?",(goal,))
                c.execute("update goals set status='paused' where id=?",(paused,))
                c.execute('update explore_clock set tick=97')
                c.execute("update cohort_memberships set membership_status='former',left_day=2 where cohort_id=7 and actor_id=2")
                scheduler.refresh_collective_instructions(c)
                self.assertEqual(val(c,'select status from goals where id=?',(goal,)),'paused')
                self.assertTrue(runtime.instruction_cancelled(c,'collective:["team-preference",2]',97))
                cancel=scheduler.cancel_instruction(c,'team-preference',2)
                self.assertEqual(cancel['id'],'collective:["team-preference",2]')
                self.assertIsNone(val(c,"select cancelled_tick from sched_instructions where id='team-preference'"))
                c.execute('update explore_clock set tick=98')
                c.execute("update cohort_memberships set membership_status='member',joined_day=2,left_day=null where cohort_id=7 and actor_id=2")
                scheduler.refresh_collective_instructions(c)
                self.assertEqual(tuple(c.execute('select status,progress from goals where id=?',(goal,)).fetchone()),('active',37))
                self.assertEqual(val(c,'select status from goals where id=?',(paused,)),'paused')
                self.assertEqual(val(c,'select consumed_action from sched_instructions where id=?',(inherited,)),action)
                self.assertEqual(val(c,'select interrupted_tick from sched_instructions where id=?',('collective:["short-preference",2]',)),97)
                self.assertIsNone(runtime.instruction_selection(c,2,98,choices)[1])
                # Resume autonomy while temporarily absent must be terminal.
                c.execute('update explore_clock set tick=99')
                c.execute("update cohort_memberships set membership_status='former',left_day=2 where cohort_id=7 and actor_id=2")
                scheduler.refresh_collective_instructions(c)
                result=scheduler.resume_autonomy(c,2)
                self.assertIn('collective:["team-goal",2]',result['cancelled'])
                self.assertNotIn(inherited,result['cancelled'])
                c.execute('update explore_clock set tick=100')
                c.execute("update cohort_memberships set membership_status='member',joined_day=2,left_day=null where cohort_id=7 and actor_id=2")
                scheduler.refresh_collective_instructions(c)
                self.assertEqual(val(c,'select status from goals where id=?',(goal,)),'paused')
                self.assertIsNone(runtime.instruction_selection(c,2,100,choices)[1])
                c.execute("update actors set status='deceased' where id=3")
                scheduler.refresh_collective_instructions(c)
                self.assertEqual(val(c,'select cancelled_tick from sched_instructions where id=?',('collective:["team",3]',)),100)
                scheduler.resume_autonomy(c,group)
                self.assertIsNone(runtime.instruction_selection(c,3,100,choices)[1])
                self.assertEqual(runtime.instruction_selection(c,1,100,choices)[1][0],'collective:["other-team",1]')
                self.assertEqual(val(c,'select count(*) from sched_group_identities'),0)
                # A stay outside a member's area has no execution yet. Explicit
                # cancellation and autonomy resumption must survive later entry.
                locations={1:5,2:6}
                with patch.object(runtime,'actor_location',side_effect=lambda c,actor:locations[actor]), \
                     patch.object(runtime,'within_location',side_effect=lambda c,current,area:current==area):
                    scheduler.instruct(c,'stay-entry',group,ticks=20,kind='stay',location=5)
                    scheduler.instruct(c,'stay-autonomy',group,ticks=30,kind='stay',location=5,delay=3)
                    self.assertEqual(val(c,"select count(*) from sched_collective_members where actor=2 and instruction like 'stay-%'"),0)
                    with self.assertRaisesRegex(ValueError,'Unknown instruction for target'):
                        scheduler.cancel_instruction(c,'stay-entry',4)
                    cancelled=scheduler.cancel_instruction(c,'stay-entry',2)
                    execution='collective:["stay-entry",2]'
                    self.assertEqual(cancelled['id'],execution)
                    self.assertEqual(scheduler.cancel_instruction(c,'stay-entry',2),cancelled)
                    self.assertEqual(tuple(c.execute("select issued_tick,activates_tick,expires_tick,cancelled_tick from sched_instructions where id=?",(execution,)).fetchone()),(100,100,120,100))
                    result=scheduler.resume_autonomy(c,2)
                    self.assertIn('collective:["stay-autonomy",2]',result['cancelled'])
                    self.assertEqual(tuple(c.execute("select activates_tick,expires_tick,cancelled_tick from sched_instructions where id=?",('collective:["stay-autonomy",2]',)).fetchone()),(103,133,100))
                    locations[2]=5
                    c.execute('update explore_clock set tick=104')
                    scheduler.refresh_collective_instructions(c)
                    self.assertEqual(val(c,"select count(*) from sched_instructions where actor=2 and kind='stay' and cancelled_tick=100"),2)
                    self.assertEqual(val(c,"select count(*) from sched_instructions where actor=1 and kind='stay' and cancelled_tick is null"),2)
                    self.assertEqual(val(c,"select count(*) from sched_instructions where cohort=7 and kind='stay' and cancelled_tick is null"),2)
                return digest(c)
            closing=execute()
            c.execute('rollback to social_replay')
            self.assertEqual(digest(c),opening)
            self.assertEqual(execute(),closing)

    def test_collective_stay_retry_preserves_original_area(self):
        scheduler=runtime.InstructionOperations()
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+runtime.GROUP_SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                create table explore_clock(tick integer);insert into explore_clock values(10);
                create table cohorts(id integer primary key,name text,location_id integer,population_estimate integer,status text);
                create table cohort_memberships(cohort_id integer,actor_id integer,membership_status text,joined_day integer,left_day integer);
                insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm) values(7,'fixture',48,48,0,0);
            """)
            c.execute('begin')
            group={'cohort':7}
            with patch.object(runtime,'group_view',return_value={'location_id':1}), patch.object(runtime,'within_location',return_value=True):
                scheduler.instruct(c,'stay',group,ticks=8,kind='stay')
            with patch.object(runtime,'group_view',return_value={'location_id':2}):
                scheduler.instruct(c,'stay',group,ticks=8,kind='stay')
            self.assertEqual(val(c,"select target_location from sched_instructions where id='stay'"),1)

    def test_population_partition_activity_policy_equivalence(self):
        def run(partition):
            result=[]
            for count in partition:
                decision={'needs':{'fatigue':80,'hunger':20},'scores':{'sleep':10,'idle':-100}}
                request=('rest','sleep','once')
                kind,selected,urgent=runtime.choose_frontier_activity(decision,set(decision['scores']),request)
                activity=runtime.frontier_activity(kind,40,8,selected[0] if selected else None,selected[2] if selected else None)
                phases=[runtime.frontier_completion_status(kind,40,48,tick) for tick in range(40,49)]
                result.extend([dump([activity,phases,urgent])]*count)
            return result
        expected=run([100])
        self.assertEqual(len(expected),100)
        self.assertEqual(run([1]*100),expected)
        self.assertEqual(run([17,33,50]),expected)
        activity,phases,urgent=json.loads(expected[0])
        self.assertEqual(activity['kind'],'sleep')
        self.assertEqual(phases,['running']*8+['completed'])

    def test_group_actor_reservation_is_independent_of_extraction_order(self):
        from rpg_world.population import GROUP_SCHEMA,allocate_group_identities,verify_group_actor_reservations
        with sqlite3.connect(':memory:') as c:
            c.executescript(GROUP_SCHEMA+"""
                create table actors(id integer primary key autoincrement,name text unique);
                insert into actors(name) values('existing native');
            """)
            c.execute('begin')
            opening=digest(c)
            c.execute('savepoint replay')
            def exercise(order):
                allocate_group_identities(c,7,3)
                reserved=dict(c.execute('select uid,reserved_actor_id from sched_group_identities where cohort=7'))
                self.assertEqual(reserved,{1:2,2:3,3:4})
                self.assertEqual(val(c,'select count(*) from actors'),1)
                self.assertEqual(c.execute("insert into actors(name) values('ordinary native')").lastrowid,5)
                verify_group_actor_reservations(c)
                c.execute('savepoint invalid')
                c.execute("insert into actors(id,name) values(2,'collision')")
                with self.assertRaisesRegex(ValueError,'already allocated'):
                    verify_group_actor_reservations(c)
                c.execute('rollback to invalid')
                c.execute('release invalid')
                for uid in order:
                    actor=reserved[uid]
                    c.execute('insert into actors(id,name) values(?,?)',(actor,f'member:{uid}'))
                    c.execute('update sched_group_identities set actor=? where cohort=7 and uid=?',(actor,uid))
                allocate_group_identities(c,7,2)
                self.assertEqual(dict(c.execute('select uid,reserved_actor_id from sched_group_identities where cohort=7')),
                    {1:2,2:3,3:4,4:6,5:7})
                c.execute('update sched_group_identities set retired=1 where cohort=7 and uid=4')
                self.assertEqual(c.execute("insert into actors(name) values('next native')").lastrowid,8)
                verify_group_actor_reservations(c)
                return digest(c)
            expected=exercise((1,2,3))
            c.execute('rollback to replay')
            self.assertEqual(digest(c),opening)
            self.assertEqual(exercise((3,1,2)),expected)

    def test_population_mind_and_duration_are_representation_independent(self):
        from rpg_world.characters import new_activity_mind
        from rpg_world.population import advance_execution_subsets
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        scheduler._activity_score_cache={}
        scheduler._activity_duration_cache={}
        fields={'traits':{'rule_obedience':4},'activity_preferences':{'sleep':80},
            'recent_actions':[{'action_type':'sleep','day':0,'hour':1,'duration_hours':1}],
            'subjective_note':{'source':'firsthand'}}
        needs={'fatigue':80}
        state={'needs':needs,'mind':fields}
        before=dump(state)
        def score(mind,world,action):
            self.assertNotIn('name',mind)
            self.assertEqual(mind['recent_actions'],fields['recent_actions'])
            return mind['activity_preferences']['sleep']-190 if action['name']=='sleep' else 0
        # A preference of 80 alone gives -110 and must lose to idle's -100.
        # A different preference changes the result without changing storage type.
        scheduler.score_action=Mock(side_effect=score)
        scheduler.resolve_action=Mock(return_value={'duration_hours':8})
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+runtime.GROUP_SCHEMA+"""
                create table actors(id integer primary key,name text,actor_type text,status text);
                insert into actors values(1,'Native name','character','active');
                create table explore_minds(actor integer primary key,payload text);
                create table explore_clock(tick integer);
                insert into explore_clock values(4);
                create table cohorts(id integer primary key,location_id integer);
                insert into cohorts values(7,9);
            """)
            c.execute('begin')
            scheduler.define_biology(c,'fixture',capabilities=['sleep'],needs=['fatigue'],
                initial_needs=needs)
            scheduler.bind_biology(c,1,'fixture',initial_needs=needs,
                initial_mind_fields=fields,aggregate=True)
            self.assertEqual(actor_mind(c,1),new_activity_mind(needs,fields))
            def choose(mind):
                scores=scheduler.score_activity_candidates(c,mind,scheduler.basic_activity_candidates(mind['needs']),10)
                return scheduler.select_activity(c,1,4,dict(needs=needs,scores=scores))[0]
            self.assertEqual(choose(actor_mind(c,1)),'idle')
            self.assertEqual(scheduler.select_subset_activity(c,7,state,4,'fixture',1,10),state)
            self.assertEqual(scheduler.score_action.call_count,2)
            preferred=dict(state,mind=dict(fields,activity_preferences={'sleep':100}))
            preferred_native=new_activity_mind(needs,preferred['mind'])
            persist_actor_mind(c,1,preferred_native)
            self.assertEqual(choose(actor_mind(c,1)),'sleep')
            running=scheduler.select_subset_activity(c,7,preferred,4,'fixture',1,10)
            self.assertEqual(running['activity']['kind'],'sleep')
            self.assertEqual(running['activity']['due_tick'],20)
            self.assertEqual(scheduler.waking_duration(c,1,'sleep'),16)
            self.assertEqual(scheduler.resolve_action.call_count,1)
            self.assertEqual(scheduler.resolve_action.call_args.args[1]['name'],'character')
            self.assertEqual(scheduler.score_action.call_count,4)
            # Both configured representations retain exactly the supported
            # needs, even if the upstream kernel supplies an additional need.
            def drift(mind,hours):
                mind['needs']['fatigue']-=hours*10
                mind['needs']['unsupported']=50
            advance_actor_minds(c,1,drift,sleep=drift,sleep_actors=[1],rates={1:(1,1)})
            advanced=advance_execution_subsets([(250,running)],4,5,drift,drift)
            self.assertEqual(advanced[0][0],250)
            self.assertEqual(advanced[0][1]['needs'],actor_mind(c,1)['needs'])
            self.assertEqual(advanced[0][1]['mind'],preferred['mind'])
            self.assertEqual(actor_mind(c,1)['recent_actions'],fields['recent_actions'])
            self.assertEqual(dump(state),before)

    def test_population_partition_physiology_equivalence_across_frontiers(self):
        from rpg_world.population import advance_execution_subsets
        def awake(mind,hours):mind['needs']['fatigue']+=4*hours
        def sleep(mind,hours):mind['needs']['fatigue']-=10*hours
        initial={'needs':{'fatigue':80},'activity':{'kind':'sleep','started_tick':0,'due_tick':8}}
        def run(partition):
            states=[(n,json.loads(dump(initial))) for n in partition]
            for tick in range(8):
                a,b=runtime.frontier_physiology_kernels(awake,sleep)
                states=advance_execution_subsets(states,tick,tick+1,a,b)
            return sorted(dump(state) for n,state in states for _ in range(n))
        expected=run([100])
        self.assertEqual(len(expected),100)
        self.assertEqual(run([1]*100),expected)
        self.assertEqual(run([17,33,50]),expected)
        self.assertEqual(run([100]),expected)

    def test_mixed_population_frontier_kernel_equivalence(self):
        from rpg_world.population import advance_execution_subsets
        def drift(mind,hours):mind['needs']['fatigue']+=hours*4
        def recover(mind,hours):mind['needs']['fatigue']-=hours*10
        awake=Mock(side_effect=drift)
        sleep=Mock(side_effect=recover)
        def run():
            a,b=runtime.frontier_physiology_kernels(awake,sleep)
            with connect(':memory:') as c:
                c.execute('create table explore_minds(actor integer primary key,payload text)')
                c.executemany('insert into explore_minds values(?,?)',[(i,dump({'needs':{'fatigue':80},'identity':i})) for i in range(1,101)])
                advance_actor_minds(c,1,a,sleep=b,sleep_actors=range(1,51))
                states=advance_execution_subsets([(600,{'needs':{'fatigue':80},'activity':{'kind':'sleep','started_tick':0,'due_tick':4}}),(400,{'needs':{'fatigue':80}})],0,1,a,b)
                self.assertEqual(sum(n for n,_ in states),1000)
                self.assertEqual(sorted((n,s['needs']['fatigue']) for n,s in states),[(400,82),(600,75)])
                for i,raw in c.execute('select actor,payload from explore_minds order by actor'):
                    self.assertEqual(json.loads(raw),{'identity':i,'needs':{'fatigue':75 if i<=50 else 82}})
                return dump([list(map(tuple,c.execute('select * from explore_minds order by actor'))),states])
        first=run()
        self.assertEqual((awake.call_count,sleep.call_count),(1,1))
        self.assertEqual(run(),first)
        self.assertEqual((awake.call_count,sleep.call_count),(2,2))

    def test_execution_subset_activity_divergence(self):
        from rpg_world.population import advance_execution_subsets,feed_execution_subsets,extract_identified_execution_member
        sleeping={'needs':{'fatigue':80,'hunger':80},'activity':{'kind':'sleep','started_tick':0,'due_tick':4}}
        waking={'needs':{'fatigue':80,'hunger':80},'instruction':'stay'}
        def awake(mind,hours):mind['needs']['fatigue']+=hours*4
        def sleep(mind,hours):mind['needs']['fatigue']-=hours*10
        states=advance_execution_subsets([(60,sleeping),(40,waking)],0,1,awake,sleep)
        self.assertEqual(sorted((n,s['needs']['fatigue']) for n,s in states),[(40,82),(60,75)])
        fed=feed_execution_subsets(states,30,lambda needs:needs.update(hunger=40))
        self.assertEqual(sum(n for n,s in fed if s['needs']['hunger']==40),30)
        self.assertEqual(sum(n for n,s in fed if 'activity' in s),60)
        identified=[];first=1
        for count,state in fed:
            identified.append(([(first,first+count-1)],state))
            first+=count
        selected,remaining=extract_identified_execution_member(identified,1)
        self.assertEqual(sum(b-a+1 for members,_ in remaining for a,b in members),99)
        self.assertIn('needs',selected)

    def test_counted_physiology_partition_storage_and_replay(self):
        from rpg_world.population import GROUP_SCHEMA,feed_execution_subsets,store_identified_group_execution,load_identified_group_execution,transform_identified_execution_subsets
        from unittest.mock import patch
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(GROUP_SCHEMA)
            c.execute('begin')
            with patch('rpg_world.population.group_view',return_value={'anonymous':100}):
                def recover(needs):needs['hunger']=max(0,needs['hunger']-40)
                c.executemany('insert into sched_group_identities(cohort,uid,reserved_actor_id) values(7,?,?)',[(uid,1000+uid) for uid in range(1,101)])
                initial=[([(1,100)],{'needs':{'hunger':80}})]
                store_identified_group_execution(c,7,initial,0)
                c.execute('savepoint feeding')
                def execute():
                    states,tick=load_identified_group_execution(c,7)
                    self.assertEqual(tick,0)
                    fed=transform_identified_execution_subsets(states,lambda n,x:feed_execution_subsets([(n,x)],60,recover))
                    self.assertEqual(sorted((sum(b-a+1 for a,b in members),x['needs']['hunger']) for members,x in fed),[(40,80),(60,40)])
                    store_identified_group_execution(c,7,fed,1)
                    self.assertEqual(load_identified_group_execution(c,7),(fed,1))
                    merged=transform_identified_execution_subsets(fed,lambda n,x:[(n,{'needs':{'hunger':40}})])
                    self.assertEqual(merged,[([(1,100)],{'needs':{'hunger':40}})])
                    store_identified_group_execution(c,7,merged,2)
                    with self.assertRaises(ValueError):
                        store_identified_group_execution(c,7,[([(1,99)],{'needs':{'hunger':40}})],2)
                    self.assertEqual(load_identified_group_execution(c,7),(merged,2))
                    return digest(c)
                expected=execute()
                c.execute('rollback to feeding')
                self.assertEqual(load_identified_group_execution(c,7),(initial,0))
                self.assertEqual(execute(),expected)

    def test_quantity_aware_food_debit_conserves_native_inventory(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript("""
                create table possessions(id integer primary key,name text,quantity integer,
                    holder_actor_id integer,status text,item_type text);
                insert into possessions values(1,'grain',150,7,'held','food');
                insert into possessions values(2,'wood',150,7,'held','material');
            """)
            c.execute('savepoint food')
            def execute():
                self.assertIsNone(scheduler.debit_food_possession(c,1,8,100))
                self.assertIsNone(scheduler.debit_food_possession(c,2,7,100))
                self.assertEqual(scheduler.debit_food_possession(c,1,7,1),'grain')
                self.assertEqual(scheduler.debit_food_possession(c,1,7,100),'grain')
                self.assertIsNone(scheduler.debit_food_possession(c,1,7,60))
                self.assertEqual(val(c,'select quantity from possessions where id=1'),49)
                self.assertEqual(scheduler.debit_food_possession(c,1,7,49),'grain')
                self.assertEqual(tuple(c.execute('select quantity,status from possessions where id=1').fetchone()),(0,'consumed'))
                self.assertIsNone(scheduler.debit_food_possession(c,1,7,1))
                with self.assertRaises(ValueError):scheduler.debit_food_possession(c,1,7,-1)
                return digest(c)
            expected=execute()
            c.execute('rollback to food')
            self.assertEqual(val(c,'select quantity from possessions where id=1'),150)
            self.assertEqual(execute(),expected)

    def test_equivalent_scoring_reuses_and_splits_on_changed_inputs(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        scheduler.clock=lambda c:12
        calls=[]
        def score(mind,world,action):
            calls.append(action['name'])
            return mind['needs']['fatigue']
        scheduler.score_action=score
        scheduler._activity_score_cache={}
        first={'needs':{'fatigue':80},'traits':{}}
        second={'needs':{'fatigue':80},'traits':{}}
        candidates=scheduler.basic_activity_candidates(first['needs'])
        a=scheduler.score_activity_candidates(None,first,candidates,10)
        b=scheduler.score_activity_candidates(None,second,candidates,10)
        self.assertEqual(a,b)
        self.assertEqual(len(calls),2)
        b['sleep']=-999
        self.assertEqual(scheduler.score_activity_candidates(None,first,candidates,10),a)
        second['needs']['fatigue']=60
        self.assertEqual(scheduler.score_activity_candidates(None,second,candidates,10)['sleep'],60)
        self.assertEqual(len(calls),4)
        second['needs']['fatigue']=80
        self.assertEqual(scheduler.score_activity_candidates(None,second,candidates,10),a)
        self.assertEqual(len(calls),4)
        scheduler._activity_score_cache=None
        self.assertEqual(scheduler.score_activity_candidates(None,first,candidates,10),a)
        self.assertEqual(len(calls),6)

    def test_collective_sleep_handoff_preserves_due_tick(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key);
                create table cohorts(id integer primary key);
                create table explore_clock(tick integer);
                insert into explore_clock values(12);
                insert into actors values(1);
                insert into cohorts values(7);
                insert into sched_instructions(id,cohort,choice,kind,priority,issued_tick,activates_tick)
                    values('pack',7,'sleep','once',4,0,0);
                insert into sched_instructions(id,actor,choice,kind,priority,issued_tick,activates_tick)
                    values('member',1,'sleep','once',4,0,0);
                insert into sched_collective_members values('pack',1,'member');
            """)
            with patch.object(runtime,'actor_location',return_value=5):
                c.execute('savepoint handoff')
                def execute():
                    scheduler.transfer_subset_activity(c,7,1,runtime.frontier_activity('sleep',10,8,'pack',start_location=5))
                    self.assertEqual(tuple(c.execute("select started_tick,due_tick,kind,status from sched_activities where actor=1").fetchone()),(10,18,'sleep','running'))
                    self.assertEqual(val(c,"select tick_before from sched_actions where id='frontier:10:1'"),10)
                    self.assertIsNone(val(c,"select consumed_action from sched_instructions where id='member'"))
                    self.assertIsNone(runtime.instruction_selection(c,1,12,{'sleep','idle'})[1])
                    return digest(c)
                expected=execute()
                c.execute('rollback to handoff')
                self.assertEqual(val(c,'select count(*) from sched_activities where actor=1'),0)
                self.assertEqual(execute(),expected)
                c.execute("update explore_clock set tick=18")
                scheduler.complete_action(c,'frontier:10:1',{'tick_after':18,'outcome':{'status':'completed'}})
                self.assertEqual(tuple(c.execute("select status,finished_tick from sched_activities where actor=1").fetchone()),('completed',18))
                self.assertEqual(val(c,"select consumed_action from sched_instructions where id='member'"),'frontier:10:1')
                c.execute('rollback to handoff')
                c.execute('update explore_clock set tick=20')
                history=runtime.record_subset_receipt({'needs':{'fatigue':80}},
                    runtime.frontier_activity('sleep',2,8,'pack','once',start_location=4),5,{'status':'interrupted','reason':'native location changed'})
                history['needs']={'fatigue':70}
                runtime.record_subset_receipt(history,runtime.frontier_activity('idle',5,2,start_location=5),7,{'status':'completed'})
                history['needs']={'fatigue':4}
                runtime.record_subset_receipt(history,
                    runtime.frontier_activity('sleep',10,8,'pack','once',start_location=5),18,{'status':'completed'})
                with patch.object(scheduler,'refresh_collective_instructions'):
                    scheduler.inherit_subset_execution(c,7,1,history)
                self.assertEqual(val(c,"select consumed_action from sched_instructions where id='member'"),'frontier:10:1')
                self.assertEqual([tuple(r) for r in c.execute('select started_tick,due_tick,finished_tick,status,start_location from sched_activities order by started_tick')],
                    [(2,10,5,'interrupted',4),(5,7,7,'completed',5),(10,18,18,'completed',5)])
                result=json.loads(val(c,"select result from sched_actions where id='frontier:10:1'"))
                self.assertEqual((result['tick_before'],result['tick_after'],result['needs']),(10,18,{'fatigue':4}))
                self.assertEqual(result['outcome'],{'status':'completed','duration':8})
                c.execute('rollback to handoff')
                scheduler.transfer_subset_activity(c,7,1,runtime.frontier_activity('sleep',10,8,start_location=5))
                self.assertIsNone(val(c,"select consumed_action from sched_instructions where id='member'"))
                self.assertNotIn('instruction',json.loads(val(c,"select decision from sched_actions where actor=1")))

    def test_specialist_handoff_preserves_opening_plan_and_location(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        scheduler.sim=N(current_day=lambda c:0)
        kind='verify:9'
        journey={'ticks':4,'path':[5,6]}
        opening=dict(selected=kind,scores={kind:1},verification_journeys={kind:journey},dc=17)
        fresh=dict(opening,dc=12)
        scheduler.decide=lambda c,actor:fresh
        scheduler.reward_need=lambda *args:None
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key,current_location_id integer);
                insert into actors values(1,5),(2,6),(3,5);
                create table explore_clock(tick integer);
                insert into explore_clock values(12);
                create table explore_minds(actor integer primary key,payload text);
                insert into explore_minds values(1,'{"needs":{}}'),(2,'{"needs":{}}');
                create table verified_effects(actor integer primary key,dc integer,journey text);
            """)
            c.execute('savepoint handoff')
            def retry(c,action,selected,*,dc,advance_clock,journey):
                self.assertFalse(advance_clock)
                self.assertEqual((selected,dc,journey),(kind,17,opening['verification_journeys'][kind]))
                c.execute('insert into verified_effects values(?,?,?)',(1,dc,dump(journey)))
                return {'status':'confirmed'}
            scheduler.retry=retry
            def execute():
                before=digest(c)
                with self.assertRaisesRegex(ValueError,'requires opening decision'):
                    scheduler.transfer_subset_activity(c,7,3,runtime.frontier_activity(kind,10,4,start_location=5))
                self.assertEqual(digest(c),before)
                activity=runtime.frontier_activity(kind,10,4,start_location=5,decision=opening)
                for actor in (1,2):
                    scheduler.transfer_subset_activity(c,7,actor,activity)
                self.assertEqual(val(c,"select count(*) from verified_effects"),0)
                self.assertEqual(tuple(c.execute("select started_tick,due_tick,start_location from sched_activities where actor=2").fetchone()),(10,14,5))
                c.execute('update explore_clock set tick=14')
                # The same native completion adapter settles inherited actions.
                scheduler.settle_frontier_actor(c,('frontier:10:1',1,kind,10,14,5,5,True,False),14)
                scheduler.settle_frontier_actor(c,('frontier:10:2',2,kind,10,14,5,6,True,False),14)
                self.assertEqual(val(c,"select dc from verified_effects where actor=1"),17)
                self.assertEqual(val(c,"select status from sched_activities where actor=2"),'interrupted')
                self.assertEqual(val(c,"select count(*) from verified_effects"),1)
                self.assertEqual(scheduler.clock(c),14)
                return digest(c)
            with patch.object(runtime,'wake_character_reviews'):
                expected=execute()
                c.execute('rollback to handoff')
                self.assertEqual(execute(),expected)

    def test_expired_collective_requests_preserve_activity_and_receipt_lineage(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+runtime.GROUP_SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active'),(2,'character','active'),(3,'character','active');
                create table cohorts(id integer primary key,name text,location_id integer,population_estimate integer,status text);
                create table cohort_memberships(cohort_id integer,actor_id integer,membership_status text,joined_day integer,left_day integer);
                insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm) values(7,'fixture',48,48,0,0);
                insert into cohorts values(7,'fixture',5,3,'active');
                insert into sched_group_identities(cohort,uid,reserved_actor_id,actor) values(7,1,1,1),(7,2,2,2),(7,3,3,3);
                create table explore_clock(tick integer);
                insert into explore_clock values(12);
                insert into sched_instructions(id,cohort,choice,kind,priority,issued_tick,activates_tick,expires_tick,cancelled_tick)
                    values('finished',7,'idle','once',4,1,2,8,null),
                          ('running',7,'sleep','once',4,3,4,11,null),
                          ('cancelled',7,'sleep','once',4,3,4,11,11);
            """)
            c.execute('savepoint handoff')
            opening=digest(c)
            with patch.object(runtime,'actor_location',return_value=5):
                def execute():
                    # No expired request should be projected to an uninvolved member.
                    scheduler.refresh_collective_instructions(c)
                    self.assertEqual(val(c,'select count(*) from sched_collective_members'),0)
                    history=runtime.record_subset_receipt({'needs':{}},
                        runtime.frontier_activity('idle',2,2,'finished','once',start_location=5),4,{'status':'completed'})
                    history['activity']=runtime.frontier_activity('sleep',10,8,'running','once',start_location=5)
                    scheduler.inherit_subset_execution(c,7,1,history)
                    scheduler.inherit_subset_execution(c,7,2,{'activity':runtime.frontier_activity('sleep',10,8,'cancelled','once',start_location=5)})
                    def projected(id,actor):
                        return c.execute("""select i.* from sched_instructions i join sched_collective_members m on m.execution=i.id
                            where m.instruction=? and m.actor=?""",(id,actor)).fetchone()
                    finished=projected('finished',1);running=projected('running',1);cancelled=projected('cancelled',2)
                    self.assertEqual((finished['issued_tick'],finished['activates_tick'],finished['expires_tick']),(1,2,8))
                    self.assertEqual(finished['consumed_action'],'frontier:2:1')
                    self.assertEqual((running['issued_tick'],running['activates_tick'],running['expires_tick']),(3,4,11))
                    self.assertEqual(cancelled['cancelled_tick'],11)
                    self.assertTrue(runtime.instruction_cancelled(c,cancelled['id'],12))
                    self.assertFalse(runtime.instruction_cancelled(c,running['id'],12))
                    self.assertEqual(val(c,'select count(*) from sched_collective_members where actor=3'),0)
                    action='frontier:10:1'
                    self.assertEqual(json.loads(val(c,'select decision from sched_actions where id=?',(action,)))['instruction'],running['id'])
                    self.assertEqual(tuple(c.execute("select started_tick,due_tick from sched_activities where actor=1 and status='running'").fetchone()),(10,18))
                    self.assertIsNone(runtime.instruction_selection(c,1,12,{'sleep','idle'})[1])
                    scheduler.complete_action(c,action,{'tick_after':18,'outcome':{'status':'completed'}})
                    self.assertEqual(tuple(c.execute("select status,finished_tick from sched_activities where action=?",(action,)).fetchone()),('completed',18))
                    self.assertEqual(projected('running',1)['consumed_action'],action)
                    before=digest(c)
                    with self.assertRaisesRegex(ValueError,'Unknown originating collective instruction'):
                        scheduler.transfer_subset_activity(c,7,3,runtime.frontier_activity('sleep',10,8,'missing',start_location=5))
                    self.assertEqual(digest(c),before)
                    return before
                expected=execute()
                c.execute('rollback to handoff')
                self.assertEqual(digest(c),opening)
                self.assertEqual(execute(),expected)

    def test_one_shot_instruction_receipt_requires_completed_effect(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key);
                insert into actors values(1);
                create table possessions(id integer primary key,name text,quantity integer,holder_actor_id integer,status text,item_type text);
                insert into possessions values(5,'ration',1,1,'held','food');
                insert into sched_instructions(id,actor,choice,kind,priority,issued_tick,activates_tick)
                    values('request',1,'eat:5','once',10,0,0);
            """)
            for index,status in enumerate((None,'unfilled','interrupted','invalidated','replan_next_day','unknown','completed')):
                action=f'attempt:{index}'
                self.assertEqual(runtime.instruction_selection(c,1,12,{'eat:5','idle'})[1][0],'request')
                c.execute('insert into sched_actions values(?,?,?,?,null)',(action,1,12,dump({'instruction':'request'})))
                self.assertIsNone(val(c,"select consumed_action from sched_instructions where id='request'"))
                self.assertIsNone(runtime.instruction_selection(c,1,12,{'eat:5','idle'})[1])
                outcome=scheduler.settle_food_possession(c,5,1,1) if status=='completed' else {'status':status}
                scheduler.complete_action(c,action,{'outcome':outcome})
                self.assertEqual(val(c,"select consumed_action from sched_instructions where id='request'"),
                                 action if status=='completed' else None)
                self.assertEqual(val(c,'select quantity from possessions where id=5'),0 if status=='completed' else 1)
            self.assertIsNone(runtime.instruction_selection(c,1,12,{'eat:5','idle'})[1])

    def test_anonymous_sleep_physiology_frontier_replay(self):
        from rpg_world.population import GROUP_SCHEMA,advance_group_needs
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+GROUP_SCHEMA+"""
                create table cohorts(id integer primary key,status text);
                insert into cohorts values(7,'active');
                insert into sched_biology values('fixture',1,2,1,10);
                insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm)
                    values(7,'fixture',48,48,0,0);
                insert into sched_group_execution_membership(cohort,payload,first_uid,last_uid,observed_tick) values(7,'{"needs":{"fatigue":80},"activity":{"kind":"sleep","started_tick":0,"due_tick":2}}',1,100,0);
            """)
            c.executemany('insert into sched_group_identities(cohort,uid,reserved_actor_id) values(7,?,?)',[(uid,1000+uid) for uid in range(1,101)])
            def awake(mind,hours):mind['needs']['fatigue']+=hours*4
            def sleep(mind,hours):mind['needs']['fatigue']-=hours*10
            def fatigue():
                return json.loads(val(c,'select payload from sched_group_execution_membership where cohort=7'))['needs']['fatigue']
            with patch('rpg_world.population.group_view',return_value={'anonymous':100}):
                c.execute('savepoint physiology')
                def execute():
                    advance_group_needs(c,0,1,awake,sleep)
                    self.assertEqual(fatigue(),70)
                    advance_group_needs(c,1,2,awake,sleep)
                    self.assertEqual(fatigue(),60)
                    c.execute("update sched_group_execution_membership set payload=json_remove(payload,'$.activity') where cohort=7")
                    advance_group_needs(c,2,3,awake,sleep)
                    self.assertEqual(fatigue(),62)
                    return digest(c)
                expected=execute()
                c.execute('rollback to physiology')
                self.assertEqual(fatigue(),80)
                self.assertEqual(execute(),expected)
                with self.assertRaisesRegex(ValueError,'frontier mismatch'):
                    advance_group_needs(c,2,3,awake,sleep)

    def test_unified_target_selection_and_collective_activity_replay(self):
        from rpg_world.population import (store_identified_group_execution,load_identified_group_execution,
            transform_identified_execution_subsets,advance_execution_subsets)
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        scheduler.score_action=lambda mind,world,action:0
        scheduler.activity_duration=lambda c,mind,kind,scale=1:8
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+runtime.GROUP_SCHEMA+"""
                create table actors(id integer primary key);
                create table cohorts(id integer primary key,location_id integer,status text);
                create table explore_clock(tick integer);
                insert into explore_clock values(40);
                insert into actors values(7);
                insert into cohorts values(7,5,'active');
                insert into sched_biology values('fixture',1,1,1,70);
                insert into sched_biology_capabilities values('fixture','sleep');
                insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm)
                    values(7,'fixture',48,88,0,0);
                insert into sched_group_identities(cohort,uid,reserved_actor_id) values(7,1,101),(7,2,102);
                insert into sched_instructions(id,actor,choice,kind,priority,issued_tick,activates_tick)
                    values('individual',7,'idle','once',4,0,0);
                insert into sched_instructions(id,cohort,choice,kind,priority,issued_tick,activates_tick,window_start,window_end)
                    values('collective',7,'sleep','once',4,0,0,36,12);
            """)
            c.execute('begin')
            store_identified_group_execution(c,7,[([(1,1)],{'needs':{'fatigue':80}}),
                ([(2,2)],{'needs':{'fatigue':0}})],40)
            candidates={'idle','sleep'}
            self.assertEqual(runtime.instruction_selection(c,{'actor':7},40,candidates)[1][0],'individual')
            self.assertEqual(runtime.instruction_selection(c,{'cohort':7},40,candidates,subset_receipts=[])[1][0],'collective')
            self.assertIsNone(runtime.instruction_selection(c,{'cohort':7},20,candidates,subset_receipts=[])[1])
            with self.assertRaisesRegex(ValueError,'requires subset receipts'):
                runtime.instruction_selection(c,{'cohort':7},40,candidates)
            before=digest(c)
            c.execute('savepoint replay')
            def state(uid):
                subsets,tick=load_identified_group_execution(c,7)
                return next(s for intervals,s in subsets if any(a<=uid<=b for a,b in intervals))
            def execute():
                scheduler.schedule_subset_activities(c,7,40,'fixture',1,70)
                first=state(1)
                observed=digest(c)
                report=scheduler.outcomes(c,{'cohort':7,'uid':1},40)
                self.assertEqual((report['actor'],report['reserved_actor_id'],report['representation']),(None,101,'counted'))
                self.assertEqual(report['activities'],[dict(action='frontier:40:101',kind='sleep',
                    started_tick=40,due_tick=48,finished_tick=None,status='running',start_location=5)])
                self.assertIsNone(report['instructions'][0]['consumed_action'])
                self.assertEqual(scheduler.outcomes(c,{'cohort':7,'uid':2},40)['activities'],[])
                self.assertEqual(digest(c),observed)
                self.assertEqual(first['activity'],runtime.frontier_activity('sleep',40,8,'collective','once',start_location=5))
                self.assertNotIn('activity',state(2))
                scheduler.schedule_subset_activities(c,7,40,'fixture',1,70)
                self.assertEqual(state(1),first)
                self.assertNotIn('activity_receipts',state(1))
                self.assertEqual(runtime.instruction_selection(c,{'actor':7},41,candidates)[1][0],'individual')
                subsets,_=load_identified_group_execution(c,7)
                def awake(mind,hours):mind['needs']['fatigue']+=4*hours
                def sleep(mind,hours):mind['needs']['fatigue']-=10*hours
                advanced=transform_identified_execution_subsets(subsets,lambda count,st:
                    advance_execution_subsets([(count,st)],40,48,awake,sleep))
                store_identified_group_execution(c,7,advanced,48)
                c.execute('update explore_clock set tick=48')
                scheduler.settle_activity_frontier(c,48,include_actors=False)
                self.assertEqual(runtime.completed_subset_instructions(state(1)),{'collective'})
                observed=digest(c)
                report=scheduler.outcomes(c,{'cohort':7,'uid':1},40)
                self.assertEqual(report['activities'][0]['outcome'],{'status':'completed','duration':8})
                self.assertEqual(report['activities'][0]['own_needs_after'],state(1)['needs'])
                self.assertEqual(report['instructions'][0]['consumed_action'],'frontier:40:101')
                self.assertIsNone(scheduler.outcomes(c,{'cohort':7,'uid':2},40)['instructions'][0]['consumed_action'])
                self.assertEqual(digest(c),observed)
                self.assertEqual(val(c,'select count(*) from actors'),1)
                with self.assertRaisesRegex(ValueError,'Unknown permanent group member'):
                    scheduler.outcomes(c,{'cohort':7,'uid':3})
                with self.assertRaisesRegex(ValueError,'no resolved actor execution history'):
                    scheduler.outcomes(c,{'partition':7,'uid':3})
                self.assertEqual(digest(c),observed)
                self.assertNotIn('activity',state(1))
                self.assertNotIn('activity_receipts',state(2))
                self.assertIsNone(runtime.instruction_selection(c,{'cohort':7},48,candidates,subset_receipts=runtime.completed_subset_instructions(state(1)))[1])
                self.assertEqual(runtime.instruction_selection(c,{'cohort':7},48,candidates,subset_receipts=[])[1][0],'collective')
                scheduler.schedule_subset_activities(c,7,48,'fixture',1,70)
                self.assertNotIn('activity',state(1))
                self.assertEqual(state(2)['activity'],runtime.frontier_activity('sleep',48,8,'collective','once',start_location=5))
                return digest(c)
            after=execute()
            c.execute('rollback to replay')
            self.assertEqual(digest(c),before)
            self.assertEqual(execute(),after)
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute("""insert into sched_instructions(id,actor,cohort,choice,kind,priority,issued_tick,activates_tick)
                    values('invalid',7,7,'sleep','once',0,0,0)""")

    def test_compressed_sleep_admission_fails_closed_at_unqualified_frontiers(self):
        from rpg_world.population import store_identified_group_execution,load_identified_group_execution
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        scheduler.score_action=lambda mind,world,action:10
        scheduler.activity_duration=lambda c,mind,kind,scale=1:4
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+runtime.GROUP_SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text,current_location_id integer);
                create table cohorts(id integer primary key,name text,location_id integer,population_estimate integer,status text);
                create table possessions(id integer primary key,holder_actor_id integer,quantity integer,status text,item_type text);
                create table cohort_memberships(cohort_id integer,actor_id integer,membership_status text);
                create table explore_clock(tick integer);
                insert into explore_clock values(40);
                insert into cohorts values(7,'fixture',5,2,'active');
                insert into sched_biology values('fixture',1,1,1,70);
                insert into sched_biology_capabilities values('fixture','sleep'),('fixture','eat');
                insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm)
                    values(7,'fixture',48,88,0,0);
                insert into sched_group_identities(cohort,uid,reserved_actor_id) values(7,1,101),(7,2,102);
            """)
            c.execute('begin')
            store_identified_group_execution(c,7,[([(1,2)],{'needs':{'fatigue':80,'hunger':20}})],40)
            participant=(7,'fixture',1,70)
            self.assertTrue(scheduler.compressed_basic_environment(c,40))
            self.assertFalse(scheduler.compressed_basic_environment(c,47))
            before=digest(c)
            plan=scheduler.compressed_basic_plan(c,40,participant)
            self.assertEqual(digest(c),before)
            self.assertEqual(len(plan),1)
            activity=plan[0][1]['activity']
            self.assertEqual((activity['kind'],activity['started_tick'],activity['due_tick']),('sleep',40,44))
            self.assertIsNone(activity['decision']['actor'])
            self.assertIsNone(scheduler.compressed_basic_plan(c,40,participant,running_only=True))
            store_identified_group_execution(c,7,plan,40)
            self.assertEqual(scheduler.compressed_basic_plan(c,40,participant,running_only=True),plan)
            for change in (
                "insert into actors values(1,'character','active',5)",
                "update sched_population_groups set next_tick=40 where cohort=7",
                "insert into sched_biology_capabilities values('fixture','family')",
                "insert into sched_instructions(id,cohort,choice,kind,priority,issued_tick,activates_tick) values('other',7,'family','once',0,40,40)",
            ):
                c.execute('savepoint denied')
                c.execute(change)
                self.assertIsNone(scheduler.compressed_basic_plan(c,40,participant),change)
                c.execute('rollback to denied')
                c.execute('release denied')
            # An upcoming review that accrues fractional mortality without
            # killing a member may retain the exact opening activity.
            c.execute('savepoint nonlethal_review')
            c.execute("update sched_population_groups set next_tick=41,birth_ppm=500000,death_ppm=250000,death_carry=499999 where cohort=7")
            before=digest(c)
            self.assertEqual(scheduler.compressed_basic_plan(c,40,participant,running_only=True),plan)
            self.assertEqual(digest(c),before)
            c.execute('rollback to nonlethal_review')
            c.execute('release nonlethal_review')
            c.execute('savepoint lethal_review')
            c.execute("update sched_population_groups set next_tick=41,death_ppm=250000,death_carry=500000 where cohort=7")
            before=digest(c)
            self.assertEqual(scheduler.compressed_basic_plan(c,40,participant),[([(2,2)],plan[0][1])])
            self.assertIsNone(scheduler.compressed_basic_plan(c,40,participant,running_only=True))
            self.assertEqual(digest(c),before)
            c.execute('update sched_population_groups set death_ppm=1000000,death_carry=0 where cohort=7')
            before=digest(c)
            self.assertEqual(scheduler.compressed_basic_plan(c,40,participant),[])
            self.assertIsNone(scheduler.compressed_basic_plan(c,40,participant,running_only=True))
            self.assertEqual(digest(c),before)
            c.execute('rollback to lethal_review')
            c.execute('release lethal_review')
            # A genuine owner grant is a qualified external resource, not
            # a reason to expand the entire cohort. An already-started
            # sleep may now interrupt and restart without allocating actors.
            scheduler.recovery={'consume':('eat',40)}
            c.execute("insert into actors values(1,'character','active',5)")
            c.execute("insert into sched_actor_biology values(1,'fixture')")
            c.execute("insert into possessions values(10,1,2,'held','food')")
            c.execute('insert into sched_collective_food_access values(7,10,1)')
            self.assertEqual(scheduler.compressed_basic_plan(c,40,participant,running_only=True),plan)
            # An explicitly identified basic peer can coexist without a
            # grant to this cohort; unqualified native activity cannot.
            c.execute('savepoint colocated_peer')
            c.execute("insert into cohorts values(8,'peer',5,1,'active')")
            c.execute("insert into sched_biology values('peer',1,1,1,70)")
            c.execute("insert into sched_biology_capabilities values('peer','sleep')")
            c.execute("insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm) values(8,'peer',48,88,0,0)")
            c.execute("insert into actors values(2,'character','active',5)")
            c.execute("insert into sched_actor_biology values(2,'peer')")
            c.execute("insert into sched_group_identities(cohort,uid,reserved_actor_id,actor) values(8,1,2,2)")
            self.assertEqual(scheduler.compressed_basic_plan(c,40,participant,running_only=True),plan)
            c.execute("insert into sched_biology_capabilities values('peer','family')")
            self.assertIsNone(scheduler.compressed_basic_plan(c,40,participant))
            c.execute("delete from sched_biology_capabilities where model='peer' and activity='family'")
            c.execute("insert into sched_activities(action,actor,kind,started_tick,due_tick,start_location,status) values('peer-task',2,'family',39,42,5,'running')")
            self.assertIsNone(scheduler.compressed_basic_plan(c,40,participant))
            c.execute('rollback to colocated_peer')
            c.execute('release colocated_peer')
            hungry={'needs':{'fatigue':0,'hunger':100}}
            store_identified_group_execution(c,7,[([(1,2)],hungry)],40)
            meal=scheduler.compressed_basic_plan(c,40,participant)
            self.assertEqual(meal[0][1]['activity']['kind'],'eat:10')
            self.assertEqual(meal[0][1]['activity']['decision']['interruption'],'urgent feasible food action')
            urgent=dict(plan[0][1],needs={'fatigue':80,'hunger':100})
            store_identified_group_execution(c,7,[([(1,2)],urgent)],40)
            # Same-tick restart requires native execution, not local rejection:
            # an empty plan retains no member; the closing guard still rejects it.
            self.assertEqual(scheduler.compressed_basic_plan(c,40,participant),[])
            self.assertIsNone(scheduler.compressed_basic_plan(c,40,participant,running_only=True))
            c.execute('update explore_clock set tick=41')
            store_identified_group_execution(c,7,[([(1,2)],urgent)],41)
            before=digest(c)
            self.assertIsNone(scheduler.compressed_basic_plan(c,41,participant,running_only=True))
            restarted=scheduler.compressed_basic_plan(c,41,participant)[0][1]
            self.assertEqual(restarted['activity']['kind'],'eat:10')
            self.assertEqual(restarted['activity']['started_tick'],41)
            receipt=restarted['activity_receipts'][0]
            self.assertEqual(receipt['outcome'],{'status':'interrupted','reason':'urgent feasible food action','duration':1})
            self.assertEqual(receipt['needs'],urgent['needs'])
            self.assertEqual(val(c,'select quantity from possessions where id=10'),2)
            self.assertEqual(digest(c),before)
            c.execute("""insert into sched_instructions(id,cohort,choice,kind,priority,issued_tick,activates_tick,cancelled_tick)
                values('cancelled',7,'sleep','once',0,40,40,41)""")
            cancelled=dict(plan[0][1],activity=dict(activity,instruction='cancelled',instruction_kind='once'))
            store_identified_group_execution(c,7,[([(1,2)],cancelled)],41)
            before=digest(c)
            self.assertIsNone(scheduler.compressed_basic_plan(c,41,participant,running_only=True))
            restarted=scheduler.compressed_basic_plan(c,41,participant)[0][1]
            self.assertEqual(restarted['activity']['kind'],'sleep')
            self.assertIsNone(restarted['activity']['instruction'])
            self.assertEqual(restarted['activity_receipts'][0]['outcome'],
                {'status':'interrupted','reason':'originating instruction cancelled','duration':1})
            self.assertEqual(runtime.completed_subset_instructions(restarted),set())
            self.assertEqual(digest(c),before)
            c.execute('update explore_clock set tick=40')
            store_identified_group_execution(c,7,plan,40)
            c.execute('create table explore_visits(actor integer)')
            c.execute('insert into explore_visits values(1)')
            self.assertFalse(scheduler.compressed_basic_environment(c,40))
            self.assertEqual(load_identified_group_execution(c,7)[0],plan)

    def test_compressed_idle_reconsideration_matches_native_deadline_and_wake_rules(self):
        from rpg_world.population import (store_identified_group_execution,load_identified_group_execution,
            advance_execution_subsets,merge_identified_execution_subsets)
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        scheduler.score_action=lambda mind,world,action:10
        scheduler.activity_duration=lambda c,mind,kind,scale=1:4
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+runtime.GROUP_SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text,current_location_id integer);
                create table cohorts(id integer primary key,name text,location_id integer,population_estimate integer,status text);
                create table possessions(id integer primary key,holder_actor_id integer,quantity integer,status text,item_type text);
                create table cohort_memberships(cohort_id integer,actor_id integer,membership_status text);
                create table explore_clock(tick integer);
                insert into explore_clock values(40);
                insert into cohorts values(7,'fixture',5,2,'active');
                insert into sched_biology values('fixture',1,1,1,70),('native/unknown',1,1,1,70);
                insert into sched_biology_capabilities values('fixture','sleep'),('fixture','eat');
                insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm)
                    values(7,'fixture',48,88,0,0);
                insert into sched_group_identities(cohort,uid,reserved_actor_id) values(7,1,101),(7,2,102);
            """)
            c.execute('begin')
            participant=(7,'fixture',1,70)
            store_identified_group_execution(c,7,[([(1,2)],{'needs':{'fatigue':69,'hunger':20}})],40)
            waiting=scheduler.compressed_basic_plan(c,40,participant)
            state=waiting[0][1]
            self.assertIn('reconsider_due_tick',state)
            self.assertIsNone(state['reconsider_due_tick'])
            self.assertNotIn('activity',state)
            store_identified_group_execution(c,7,waiting,40)
            self.assertEqual(scheduler.compressed_basic_plan(c,40,participant,running_only=True),waiting)
            def drift(mind,hours):mind['needs']['fatigue']+=2*hours
            advanced=advance_execution_subsets([(2,state)],40,41,drift,drift,sleep_threshold=70)[0][1]
            self.assertNotIn('reconsider_due_tick',advanced)
            store_identified_group_execution(c,7,[([(1,2)],advanced)],41)
            c.execute('update explore_clock set tick=41')
            sleeping=scheduler.compressed_basic_plan(c,41,participant)
            self.assertEqual(sleeping[0][1]['activity']['kind'],'sleep')
            # If an eligible sleep is not preferred, bounded attention is four
            # ticks, exactly as for individual native actors.
            scheduler.score_action=lambda *args:-200
            bounded=scheduler.compressed_basic_plan(c,41,participant)
            self.assertEqual(bounded[0][1]['reconsider_due_tick'],45)
            store_identified_group_execution(c,7,bounded,41)
            self.assertEqual(scheduler.compressed_basic_plan(c,41,participant,running_only=True),bounded)
            c.execute("""insert into sched_instructions(id,cohort,choice,kind,priority,issued_tick,activates_tick)
                values('wake',7,'sleep','once',10,41,42)""")
            self.assertEqual(scheduler.compressed_basic_plan(c,41,participant),bounded)
            self.assertEqual(scheduler.compressed_basic_plan(c,41,participant,running_only=True),bounded)
            self.assertEqual(load_identified_group_execution(c,7)[0],bounded)
            c.execute("update sched_instructions set activates_tick=41,window_start=44,window_end=2 where id='wake'")
            self.assertEqual(scheduler.compressed_basic_plan(c,41,participant),bounded)
            c.execute("""insert into sched_instructions(id,cohort,choice,kind,priority,issued_tick,activates_tick,window_start,window_end)
                values('specialist',7,'family','once',10,41,42,44,2)""")
            self.assertEqual(scheduler.compressed_basic_plan(c,41,participant),bounded)
            c.execute("update sched_instructions set activates_tick=41,window_start=40 where id='specialist'")
            self.assertIsNone(scheduler.compressed_basic_plan(c,41,participant))
            c.execute("delete from sched_instructions where id='specialist'")
            # The same active wrapping window wakes both identities. Only
            # the tired member executes; the other stays compressed, idle.
            c.execute("update sched_instructions set window_start=40 where id='wake'")
            scheduler.score_action=lambda *args:10
            resting={'needs':{'fatigue':0,'hunger':20},'reconsider_due_tick':45}
            mixed=[([(1,1)],{'needs':{'fatigue':80,'hunger':20}}), ([(2,2)],resting)]
            store_identified_group_execution(c,7,mixed,41)
            before=digest(c)
            retained=scheduler.compressed_basic_plan(c,41,participant)
            self.assertEqual(len(retained),2)
            by_uid={intervals[0][0]:state for intervals,state in retained}
            self.assertEqual(by_uid[1]['activity']['instruction'],'wake')
            self.assertIsNone(by_uid[2]['reconsider_due_tick'])
            self.assertNotIn('activity',by_uid[2])
            self.assertIsNone(scheduler.compressed_basic_plan(c,41,participant,running_only=True))
            self.assertEqual(digest(c),before)
            store_identified_group_execution(c,7,retained,41)
            canonical=merge_identified_execution_subsets(retained)
            self.assertEqual(load_identified_group_execution(c,7),(canonical,41))
            self.assertEqual(scheduler.compressed_basic_plan(c,41,participant,running_only=True),canonical)
            # An uncaptured legacy activity still requires selective native
            # extraction; the independently qualified member is retained.
            legacy={'needs':{'fatigue':80,'hunger':20},'activity':runtime.frontier_activity(
                'sleep',40,4,start_location=5)}
            store_identified_group_execution(c,7,[([(1,1)],by_uid[1]), ([(2,2)],legacy)],41)
            before=digest(c)
            partial=scheduler.compressed_basic_plan(c,41,participant)
            self.assertEqual(partial,[([(1,1)],by_uid[1])])
            self.assertIsNone(scheduler.compressed_basic_plan(c,41,participant,running_only=True))
            self.assertEqual(digest(c),before)
            # An ongoing specialist effect invalidates the location even if
            # another state can use the shared kernel.
            specialist=dict(legacy,activity=dict(legacy['activity'],kind='family'))
            store_identified_group_execution(c,7,[([(1,1)],by_uid[1]), ([(2,2)],specialist)],41)
            before=digest(c)
            self.assertIsNone(scheduler.compressed_basic_plan(c,41,participant))
            self.assertEqual(digest(c),before)
            # A completed one-shot no longer wakes an equivalent waiter.
            done={'needs':{'fatigue':80,'hunger':20},'reconsider_due_tick':49}
            runtime.record_subset_receipt(done,by_uid[1]['activity'],45,{'status':'completed'})
            c.execute('update explore_clock set tick=45')
            store_identified_group_execution(c,7,[([(1,2)],done)],45)
            self.assertEqual(scheduler.compressed_basic_plan(c,45,participant),[([(1,2)],done)])
            scheduler.score_action=lambda *args:-200
            c.execute('delete from sched_instructions')
            store_identified_group_execution(c,7,bounded,45)
            c.execute('update explore_clock set tick=45')
            self.assertIsNone(scheduler.compressed_basic_plan(c,45,participant,running_only=True))
            self.assertEqual(scheduler.compressed_basic_plan(c,45,participant)[0][1]['reconsider_due_tick'],49)

    def test_activity_frontier_orders_interruptions_and_starts_by_permanent_uid(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        scheduler.expand_native_populations=lambda c,**kwargs:None
        events=[]
        scheduler.interrupt_frontier_actor=lambda c,tick,entry,food:events.append(('interrupt',entry[1]))
        scheduler.schedule_frontier_actor=lambda c,tick,actor,universal,food:events.append(('start',actor))
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+runtime.GROUP_SCHEMA+"""
                create table actors(id integer primary key,status text);
                create table cohorts(id integer primary key,status text);
                insert into actors values(81,'active'),(95,'active'),(82,'active'),(96,'active');
                create table explore_minds(actor integer primary key,payload text);
                insert into explore_minds values(81,'{"needs":{}}'),(95,'{"needs":{}}'),(82,'{"needs":{}}'),(96,'{"needs":{}}');
                insert into sched_roster values(81,40),(95,40),(82,40),(96,40);
                insert into sched_native_identities values(81,'cohort',7,2),(95,'cohort',7,1),(82,'cohort',7,4),(96,'cohort',7,3);
                insert into sched_activities(action,actor,kind,started_tick,due_tick,status)
                    values('second',81,'sleep',38,46,'running'),('first',95,'sleep',38,46,'running');
            """)
            with patch.object(runtime,'synchronize_detail'):
                scheduler.schedule_activity_frontier(c,40)
            self.assertEqual(events,[('interrupt',95),('interrupt',81),('start',96),('start',82)])

    def test_activity_settlement_orders_counted_and_individual_by_permanent_uid(self):
        from rpg_world.population import store_identified_group_execution,load_identified_group_execution
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        scheduler.sim=N(current_day=lambda c:1)
        scheduler.recovery={'consume':('eat',40)}
        scheduler.decide=lambda c,actor:{'selected':'eat:5','scores':{'eat:5':1,'idle':0}}
        scheduler.recent=lambda mind,clock,activity,duration:mind.setdefault('recent_actions',[]).append([clock,activity,duration])
        scheduler.load_memory=lambda prior,path:prior
        def observe(memory,path,clock,**kwargs):
            path.write_bytes(b'fixture learned meal')
            return N(predicted_value=.5)
        scheduler.observe_outcome=observe
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+runtime.GROUP_SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text,current_location_id integer);
                insert into actors values(81,'character','active',4),(95,'character','active',4);
                create table cohorts(id integer primary key,name text,location_id integer,population_estimate integer,status text);
                insert into cohorts values(7,'fixture',4,3,'active');
                create table explore_clock(tick integer);
                insert into explore_clock values(48);
                create table cohort_memberships(cohort_id integer,actor_id integer,membership_status text);
                insert into cohort_memberships values(7,81,'member');
                create table explore_minds(actor integer primary key,payload text);
                create table explore_memory(actor integer primary key,memory blob,sha256 text);
                create table possessions(id integer primary key,name text,quantity integer,holder_actor_id integer,status text,item_type text);
                insert into possessions values(5,'ration',2,95,'held','food');
                insert into sched_biology values('fixture',1,1,1,70);
                insert into sched_biology_capabilities values('fixture','eat');
                insert into sched_population_groups(cohort,model,cadence_ticks,next_tick,birth_ppm,death_ppm) values(7,'fixture',48,96,0,0);
                insert into sched_group_identities(cohort,uid,reserved_actor_id,actor) values(7,1,80,null),(7,2,81,81),(7,3,82,null);
                insert into sched_native_identities values(81,'cohort',7,2);
                insert into sched_collective_food_access(cohort,item,owner) values(7,5,95);
                insert into sched_activities(action,actor,kind,started_tick,due_tick,start_location,status) values('meal',81,'eat:5',40,48,4,'running');
            """)
            c.execute('insert into explore_minds values(?,?)',(81,dump({'needs':{'hunger':80}})))
            c.execute('insert into sched_actions values(?,?,?,?,null)',('meal',81,40,dump(dict(collective_cohort=7))))
            state={'needs':{'hunger':80},'activity':runtime.frontier_activity('eat:5',40,8,'collective','once',start_location=4)}
            store_identified_group_execution(c,7,[([(1,1),(3,3)],state)],48)
            c.execute('savepoint before_food')
            def execute():
                scheduler.settle_activity_frontier(c,48)
                subsets,tick=load_identified_group_execution(c,7)
                states={uid:st for intervals,st in subsets for first,last in intervals for uid in range(first,last+1)}
                self.assertEqual(tick,48)
                self.assertEqual(states[1]['needs']['hunger'],40)
                self.assertEqual(runtime.completed_subset_instructions(states[1]),{'collective'})
                self.assertEqual(actor_mind(c,81)['needs']['hunger'],40)
                self.assertEqual(val(c,"select status from sched_activities where action='meal'"),'completed')
                self.assertEqual(states[3]['needs']['hunger'],80)
                self.assertEqual(runtime.completed_subset_instructions(states[3]),set())
                self.assertEqual(val(c,'select quantity from possessions where id=5'),0)
                return digest(c)
            expected=execute()
            c.execute('rollback to before_food')
            self.assertEqual(execute(),expected)
            c.execute('rollback to before_food')
            c.execute('savepoint all_counted')
            c.execute("update sched_group_identities set actor=null where cohort=7 and uid=2")
            c.execute('delete from sched_native_identities where actor=81')
            c.execute('delete from cohort_memberships where actor_id=81')
            c.execute("delete from sched_activities where action='meal'")
            store_identified_group_execution(c,7,[([(1,3)],state)],48)
            scheduler.settle_activity_frontier(c,48)
            subsets,tick=load_identified_group_execution(c,7)
            states={uid:st for intervals,st in subsets for first,last in intervals for uid in range(first,last+1)}
            self.assertEqual(tick,48)
            self.assertEqual([states[i]['needs']['hunger'] for i in (1,2,3)],[40,40,80])
            self.assertEqual([runtime.completed_subset_instructions(states[i]) for i in (1,2,3)],[{'collective'},{'collective'},set()])
            self.assertEqual(val(c,'select quantity from possessions where id=5'),0)
            c.execute('rollback to all_counted')
            c.execute('release all_counted')
            c.execute('update possessions set quantity=1 where id=5')
            outcomes=scheduler.finish_subset_activity(c,7,48,2,json.loads(dump(state)))
            self.assertEqual([(n,s['needs']['hunger']) for n,s in outcomes],[(1,40),(1,80)])
            self.assertEqual(runtime.completed_subset_instructions(outcomes[0][1]),{'collective'})
            self.assertEqual(runtime.completed_subset_instructions(outcomes[1][1]),set())
            receipt=outcomes[0][1]['activity_receipts'][0]
            self.assertEqual(receipt['outcome']['food_consumed'],1)
            self.assertEqual(receipt['outcome']['learning'],.5)
            self.assertEqual(receipt['learning']['sha256'],sha(b'fixture learned meal'))
            self.assertEqual(outcomes[0][1]['memory']['sha256'],receipt['learning']['sha256'])
            self.assertEqual(outcomes[0][1]['mind']['recent_actions'],[[{'day':1,'hour':0.0},'eat',4.0]])
            self.assertNotIn('memory',outcomes[1][1])
            self.assertNotIn('learning',outcomes[1][1]['activity_receipts'][0])
            self.assertEqual(outcomes[1][1]['activity_receipts'][0]['outcome']['status'],'invalidated')
            c.execute('rollback to before_food')
            # A move interrupts immediately, even when the original due tick is
            # still in the future. At completion time it still cannot debit food.
            for tick in (44,48):
                c.execute('savepoint moved')
                c.execute('update cohorts set location_id=6 where id=7')
                c.execute('update explore_clock set tick=?',(tick,))
                store_identified_group_execution(c,7,[([(1,1),(3,3)],state)],tick)
                scheduler.settle_activity_frontier(c,tick,include_actors=False)
                subsets,_=load_identified_group_execution(c,7)
                self.assertEqual(len(subsets),1)
                st=subsets[0][1]
                self.assertNotIn('activity',st)
                self.assertEqual(st['needs']['hunger'],80)
                self.assertEqual(val(c,'select quantity from possessions where id=5'),2)
                self.assertFalse(runtime.completed_subset_instructions(st))
                receipt=st['activity_receipts'][0]
                self.assertEqual((receipt['finished_tick'],receipt['outcome']['status'],receipt['outcome']['duration']),
                    (tick,'interrupted',tick-40))
                c.execute('rollback to moved')
                c.execute('release moved')

    def test_character_instruction_replay_and_expiry(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        scheduler.decide=lambda c,a:{'selected':'sleep','scores':{'sleep':10,'idle':-100}}
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+"create table actors(id integer primary key,actor_type text,status text);insert into actors values(142,'character','active'),(645,'character','active');create table explore_clock(tick integer);insert into explore_clock values(40);insert into sched_roster values(645,40);insert into sched_roster values(142,40);insert into sched_config values(1,'fixture');")
            scheduler.instruct(c,'one',645,'idle',5)
            scheduler.instruct(c,'two',142,'idle',1)
            before=digest(c)
            c.execute('savepoint replay')
            self.assertEqual(scheduler.register_action(c,'a',645,12)[3],'idle')
            self.assertEqual(scheduler.register_action(c,'b',645,12)[3],'sleep')
            c.execute('update explore_clock set tick=41')
            self.assertEqual(scheduler.register_action(c,'c',142,12)[3],'sleep')
            after=digest(c)
            c.execute('rollback to replay')
            self.assertEqual(digest(c),before)
            scheduler.register_action(c,'a',645,12);scheduler.register_action(c,'b',645,12)
            c.execute('update explore_clock set tick=41');scheduler.register_action(c,'c',142,12)
            self.assertEqual(digest(c),after)

    def test_instruction_time_window_repeats_with_midnight_wrap(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active');
                create table explore_clock(tick integer);insert into explore_clock values(12);
            """)
            scheduler.instruct(c,'night-only',1,'sleep',kind='prefer',window=(36,12))
            candidates={'sleep','idle'}
            for tick,expected in [(12,None),(35,None),(36,'sleep'),(47,'sleep'),(48,'sleep'),(59,'sleep'),(60,None),(84,'sleep')]:
                _,request=runtime.instruction_selection(c,1,tick,candidates)
                self.assertEqual(request[1] if request else None,expected,tick)
            with self.assertRaisesRegex(ValueError,'Conflicting instruction ID'):
                scheduler.instruct(c,'night-only',1,'sleep',kind='prefer',window=(35,12))

    def test_meal_intention_revalidation_preserves_steps_and_supplier(self):
        start={'meal':{'steps':[{'recipe':'prepare'}],'score':[10]},
               'meal_seller':None}
        fresh={'meal':{'steps':[{'recipe':'prepare'}],'score':[9]},
               'meal_seller':{'actor':2,'enterprise':3,'food':8}}
        self.assertTrue(runtime.same_meal_intention(start,fresh))
        start['meal']['steps'].insert(0,{'recipe':'purchase'})
        self.assertFalse(runtime.same_meal_intention(start,fresh))
        fresh['meal']['steps'].insert(0,{'recipe':'purchase'})
        start['meal_seller']={'actor':2,'enterprise':3,'food':10}
        self.assertTrue(runtime.same_meal_intention(start,fresh))
        fresh['meal_seller']['enterprise']=4
        self.assertFalse(runtime.same_meal_intention(start,fresh))

    def test_bidirectional_aggregate_physiology_copy_on_write_and_batch(self):
        from rpg_world.state import actor_detail,shared_needs
        scheduler=runtime.InstructionOperations()
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active'),(2,'character','active'),(3,'character','active'),
                    (4,'character','active'),(5,'character','deceased'),(6,'institution','active');
                create table explore_clock(tick integer);insert into explore_clock values(16);
                create table explore_minds(actor integer primary key,payload text);
            """)
            c.execute('begin immediate')
            for actor in (1,2,3):
                c.execute('insert into explore_minds values(?,?)',(actor,dump({'needs':{'hunger':20,'fatigue':80.0},
                    'traits':{'identity':actor},'recent_actions':[actor]})))
            original={a:actor_mind(c,a) for a in (1,2,3)}
            c.execute('savepoint before_modes')
            for a in (1,2):
                scheduler.set_detail(c,a,'aggregate')
                self.assertEqual(actor_mind(c,a),original[a])
                self.assertNotIn('needs',json.loads(val(c,'select payload from explore_minds where actor=?',(a,))))
            self.assertEqual(val(c,'select count(*) from sched_need_states'),1)
            self.assertEqual(actor_detail(c,1)['physiology_members'],2)
            self.assertEqual(actor_detail(c,1)['need_state'],actor_detail(c,2)['need_state'])
            self.assertEqual(shared_needs(c,actor_detail(c,1)['need_state']),original[1]['needs'])
            def drift(ch,hours):
                ch['needs']['hunger']+=hours*2
                ch['needs']['fatigue']+=hours
            awake=Mock(side_effect=drift)
            advance_actor_minds(c,2,awake)
            self.assertEqual(awake.call_count,1,'one shared invocation across both detail modes')
            for a in (1,2,3):
                self.assertEqual(actor_mind(c,a)['needs'],{'hunger':22.0,'fatigue':81.0})
                self.assertEqual(actor_mind(c,a)['traits'],original[a]['traits'])
            # Individual action effects split only the affected member.
            mind=actor_mind(c,1);mind['needs']['hunger']=5
            persist_actor_mind(c,1,mind)
            self.assertEqual(actor_mind(c,2)['needs']['hunger'],22.0)
            self.assertEqual(val(c,'select count(*) from sched_need_states'),2)
            scheduler.set_detail(c,1,'detailed')
            self.assertEqual(actor_mind(c,1),mind)
            self.assertIsNone(actor_detail(c,1)['need_state'])
            self.assertEqual(val(c,'select count(*) from sched_need_states'),1)
            mind['needs']=actor_mind(c,2)['needs']
            persist_actor_mind(c,1,mind)
            scheduler.set_detail(c,1,'aggregate')
            self.assertEqual(actor_detail(c,1)['need_state'],actor_detail(c,2)['need_state'])
            # No specialist provider is fabricated for a native-only identity.
            self.assertEqual(scheduler.set_detail(c,4,'detailed')['mode'],'detailed')
            self.assertEqual(scheduler.set_detail(c,4,'aggregate')['provider'],'unconfigured')
            for a in (5,6,99):
                with self.assertRaises(ValueError):scheduler.set_detail(c,a,'detailed')
            # Auto mode promotes for an individual instruction, later merges.
            scheduler.set_detail(c,1,'auto')
            scheduler.instruct(c,'wake',1,'sleep',ticks=8)
            runtime.synchronize_detail(c,16)
            self.assertEqual(actor_detail(c,1)['mode'],'detailed')
            scheduler.cancel_instruction(c,'wake',1)
            runtime.synchronize_detail(c,16)
            self.assertEqual(actor_detail(c,1)['mode'],'aggregate')
            self.assertEqual(actor_mind(c,1),mind)
            self.assertGreater(val(c,'select count(*) from sched_detail_events'),0)
            c.execute('rollback to before_modes')
            self.assertEqual({a:actor_mind(c,a) for a in (1,2,3)},original)
            self.assertEqual(val(c,'select count(*) from sched_need_states'),0)
            c.execute('release before_modes')

    def test_large_identified_aggregate_splits_and_merges_without_individual_drift_calls(self):
        from rpg_world.state import actor_detail,validate_detail_storage
        scheduler=runtime.InstructionOperations()
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                create table explore_clock(tick integer);insert into explore_clock values(16);
                create table explore_minds(actor integer primary key,payload text);
            """)
            c.execute('begin immediate')
            size=1000
            c.executemany("insert into actors values(?,'character','active')",[(a,) for a in range(1,size+1)])
            c.executemany('insert into explore_minds values(?,?)',[
                (a,dump({'needs':{'hunger':20.0,'fatigue':80.0},'traits':{'identity':a}}))
                for a in range(1,size+1)])
            for a in range(1,size+1):scheduler.set_detail(c,a,'aggregate')
            self.assertEqual(val(c,'select count(*) from sched_need_states'),1)
            self.assertEqual(val(c,'select count(*) from sched_need_values'),2)
            self.assertEqual(actor_detail(c,1)['physiology_members'],size)
            def drift(ch,hours):ch['needs']['hunger']+=2*hours
            awake=Mock(side_effect=drift)
            advance_actor_minds(c,1,awake)
            self.assertEqual(awake.call_count,1)
            self.assertEqual(actor_mind(c,1)['needs']['hunger'],21.0)
            scheduler.set_detail(c,1,'detailed')
            self.assertEqual(actor_detail(c,2)['physiology_members'],size-1)
            awake.reset_mock()
            advance_actor_minds(c,1,awake)
            self.assertEqual(awake.call_count,1)
            scheduler.set_detail(c,1,'aggregate')
            self.assertEqual(actor_detail(c,2)['physiology_members'],size)
            self.assertEqual(actor_mind(c,1),{'needs':{'hunger':22.0,'fatigue':80.0},'traits':{'identity':1}})
            self.assertEqual(actor_mind(c,size)['traits'],{'identity':size})
            validate_detail_storage(c)

    def test_concurrent_frontier_sleep_and_idle_replay(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        scheduler.sim=N(current_day=lambda c:scheduler.clock(c)//48)
        scheduler.api=N(apply_awake_need_drift=lambda mind,hours:mind['needs'].__setitem__('fatigue',mind['needs']['fatigue']+hours))
        scheduler.sleep=lambda mind,hours:mind['needs'].__setitem__('fatigue',mind['needs']['fatigue']-hours)
        scheduler.check=lambda c:None
        scheduler.resolve_action=lambda world,mind,request:{'duration_hours':8}
        scheduler.decide=Mock(side_effect=lambda c,a:{'selected':'sleep' if a==1 else 'idle','scores':{'sleep':10 if a==1 else -101,'idle':-100}})
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+"""
                create table cohorts(id integer primary key);
                create table actors(id integer primary key,actor_type text,status text,current_location_id integer,name text);
                insert into actors values(1,'character','active',7,'one'),(2,'character','active',7,'two');
                create table explore_clock(tick integer);
                insert into explore_clock values(16);
                create table explore_minds(actor integer primary key,payload text);
                insert into explore_minds values(1,'{"needs":{"fatigue":20}}'),(2,'{"needs":{"fatigue":20}}');
                insert into sched_roster values(2,16),(1,16);
                insert into sched_config values(1,'fixture');
            """)
            before=digest(c)
            def run():
                for _ in range(16):scheduler.simulate_tick(c)
                self.assertEqual(scheduler.clock(c),32)
                self.assertEqual([call.args[1] for call in scheduler.decide.call_args_list].count(1),1)
                scheduler.decide.reset_mock()
                self.assertEqual(tuple(c.execute("select started_tick,finished_tick from sched_activities where actor=1").fetchone()),(16,32))
                self.assertEqual(val(c,"select count(*) from sched_activities where actor=2 and status='completed'"),16)
                self.assertEqual(actor_mind(c,1)['needs']['fatigue'],12)
                self.assertEqual(actor_mind(c,2)['needs']['fatigue'],28)
            c.execute('savepoint replay')
            run();first=digest(c)
            c.execute('rollback to replay')
            self.assertEqual(digest(c),before)
            run();self.assertEqual(digest(c),first)
            receipt=scheduler.action_receipt(c,'frontier:16:1')
            self.assertEqual((receipt['tick_after'],receipt['outcome']['duration']),(32,16))
            self.assertEqual(tuple(c.execute("select started_tick,due_tick,finished_tick from sched_activities where actor=1").fetchone()),(16,32,32))
            self.assertEqual(digest(c),first)
            c.execute('release replay')

    def test_concurrent_meal_instruction_revalidates_and_replays(self):
        # Exercise real selection, frontier advancement and receipts with an
        # injected meal kernel; actual meal effects belong to pinned qualification.
        for scenario in ('feasible','unavailable','changed'):
            with self.subTest(scenario=scenario), sqlite3.connect(':memory:') as c:
                c.row_factory=sqlite3.Row
                scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
                scheduler.sim=N(current_day=lambda db:scheduler.clock(db)//48)
                scheduler.api=N(apply_awake_need_drift=lambda mind,hours:mind['needs'].__setitem__('fatigue',mind['needs']['fatigue']+hours))
                scheduler.sleep=lambda mind,hours:None
                scheduler.check=lambda db:None
                def decide(db,actor):
                    scores={'idle':0}
                    meal=None
                    if actor==1 and scenario!='unavailable':
                        scores['meal']=-1
                        recipe='consume' if scenario=='changed' and scheduler.clock(db)>16 else 'prepare'
                        meal={'steps':[{'recipe':recipe}]}
                    return {'selected':'idle','scores':scores,'meal':meal,'meal_seller':None}
                scheduler.decide=decide
                scheduler.meal=Mock(return_value={'status':'completed','food_consumed':1,'coin_conserved':True})
                c.executescript(runtime.SCHEMA+"""
                    create table cohorts(id integer primary key);
                    create table actors(id integer primary key,actor_type text,status text,current_location_id integer,name text);
                    insert into actors values(1,'character','active',7,'one'),(2,'character','active',7,'two');
                    create table explore_clock(tick integer);insert into explore_clock values(16);
                    create table explore_minds(actor integer primary key,payload text);
                    insert into explore_minds values(1,'{"needs":{"fatigue":20}}'),(2,'{"needs":{"fatigue":20}}');
                    insert into sched_roster values(1,16),(2,16);
                    insert into sched_config values(1,'fixture');
                """)
                scheduler.instruct(c,'meal-request',1,'meal')
                before=digest(c)
                c.execute('savepoint replay')
                def run():
                    scheduler.simulate_tick(c)
                    self.assertEqual(scheduler.clock(c),17)
                    first=scheduler.action_receipt(c,'frontier:16:1')
                    other=scheduler.action_receipt(c,'frontier:16:2')
                    self.assertEqual(other['selected'],'idle')
                    self.assertEqual(other['outcome']['status'],'completed')
                    self.assertEqual(first['selected'],'idle' if scenario=='unavailable' else 'meal')
                    self.assertEqual(first['outcome']['status'],'invalidated' if scenario=='changed' else 'completed')
                    self.assertEqual(val(c,"select consumed_action from sched_instructions where id='meal-request'"),
                        'frontier:16:1' if scenario=='feasible' else None)
                    if scenario=='feasible':
                        scheduler.meal.assert_called_once()
                        self.assertEqual(scheduler.meal.call_args.kwargs,{})
                        self.assertEqual(first['outcome']['food_consumed'],1)
                    else:scheduler.meal.assert_not_called()
                    self.assertEqual([actor_mind(c,a)['needs']['fatigue'] for a in (1,2)],[20.5,20.5])
                    scheduler.meal.reset_mock()
                    return digest(c)
                first=run()
                c.execute('rollback to replay')
                self.assertEqual(digest(c),before)
                self.assertEqual(run(),first)
                c.execute('release replay')

    def test_native_goal_lifecycle_preserves_progress_and_other_goals(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active');
                create table explore_clock(tick integer);insert into explore_clock values(40);
                create table goals(id integer primary key,actor_id integer,description text,priority integer,created_day integer,
                    target_day integer,progress real default 0,status text default 'active');
                insert into goals(actor_id,description,priority,created_day) values(1,'personal goal',20,0);
            """)
            scheduler.instruct(c,'employment',1,'Find employment',96,kind='goal',priority=50,delay=2)
            self.assertIsNone(val(c,'select native_goal from sched_instructions where id=?',('employment',)))
            c.execute('update explore_clock set tick=42')
            runtime.synchronize_native_goals(c,42)
            goal=val(c,'select native_goal from sched_instructions where id=?',('employment',))
            self.assertEqual(val(c,'select description from goals where id=?',(goal,)),'Find employment')
            c.execute('update goals set progress=12 where id=?',(goal,))
            scheduler.cancel_instruction(c,'employment',1)
            self.assertEqual(c.execute('select progress,status from goals where id=?',(goal,)).fetchone(),(12,'paused'))
            self.assertEqual(val(c,'select status from goals where id=1'),'active')

    def test_universal_default_enrolment_life_stage_and_new_species(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text,subtype text);
                insert into actors values(1,'character','active','merchant'),(2,'character','active','newborn'),
                    (3,'character','active','unknown_species'),(4,'character','deceased','merchant'),
                    (5,'institution','active','guild'),(6,'character','historical','merchant');
                create table actor_life_profiles(actor_id integer primary key,life_stage text);
                insert into actor_life_profiles values(1,'adult'),(2,'infant');
                create table explore_clock(tick integer);insert into explore_clock values(40);
                create table explore_minds(actor integer primary key,payload text);
            """)
            c.execute('begin immediate')
            scheduler.install_default_biologies(c)
            scheduler.refresh_roster(c)
            self.assertEqual(c.execute('select actor,model from sched_actor_biology order by actor').fetchall(),
                [(1,'native/adult'),(2,'native/infant'),(3,'native/unknown')])
            self.assertEqual(val(c,'select count(*) from sched_roster'),3)
            self.assertEqual(val(c,'select count(*) from sched_need_states'),1)
            self.assertTrue(runtime.allowed_activity(c,1,'work:start:1'))
            self.assertFalse(runtime.allowed_activity(c,2,'work:start:1'))
            before=actor_mind(c,2)
            c.execute("update actor_life_profiles set life_stage='child' where actor_id=2")
            scheduler.refresh_roster(c)
            self.assertEqual(val(c,'select model from sched_actor_biology where actor=2'),'native/child')
            self.assertEqual(actor_mind(c,2),before)
            scheduler.define_biology(c,'test-animal',needs=('hunger','fatigue'),
                capabilities=('sleep','eat'),native_subtypes=('lupine',),initial_needs={'hunger':10,'fatigue':70})
            c.execute("insert into actors values(7,'character','active','lupine')")
            scheduler.refresh_roster(c)
            self.assertEqual(val(c,'select model from sched_actor_biology where actor=7'),'test-animal')
            mind=actor_mind(c,7)
            self.assertEqual(mind['needs'],{'hunger':10.0,'fatigue':70.0})
            self.assertEqual(scheduler.set_detail(c,7,'detailed')['provider'],'specialist')
            self.assertEqual(actor_mind(c,7),mind)
            self.assertEqual(scheduler.set_detail(c,7,'aggregate')['mode'],'aggregate')
            self.assertEqual(actor_mind(c,7),mind)
            # A lightweight direct instruction uses the exact same enrolment
            # as the running Scheduler, with no special controlled identity.
            c.execute("insert into actors values(8,'character','active','unclassified')")
            runtime.InstructionOperations().instruct(c,'new-instruction',8,'sleep',8)
            self.assertEqual(val(c,'select model from sched_actor_biology where actor=8'),'native/unknown')
            self.assertEqual(runtime.InstructionOperations().set_detail(c,8,'detailed')['provider'],'specialist')
            prior=actor_mind(c,3)['needs']
            scheduler.define_biology(c,'corrected-species',needs=('hunger','fatigue'),capabilities=('sleep','eat'),
                native_subtypes=('unknown_species',),initial_needs={'hunger':5,'fatigue':5})
            scheduler.refresh_roster(c)
            self.assertEqual(val(c,'select model from sched_actor_biology where actor=3'),'corrected-species')
            self.assertEqual(actor_mind(c,3)['needs'],{k:prior[k] for k in ('hunger','fatigue')})
            self.assertEqual(val(c,'select count(*) from sched_accounts'),0)
            # Death retires execution membership without erasing historical mind state.
            prior=actor_mind(c,7)
            c.execute("update actors set status='deceased' where id=7")
            scheduler.refresh_roster(c)
            self.assertIsNone(c.execute('select actor from sched_roster where actor=7').fetchone())
            self.assertEqual(actor_mind(c,7),prior)
            scheduler.refresh_roster(c)
            self.assertIsNone(c.execute('select actor from sched_roster where actor=7').fetchone())

    def test_native_boundary_arrival_physiology_and_transaction_replay(self):
        scheduler=Mock()
        scheduler.clock.return_value=47
        scheduler.sim.current_day.return_value=0
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key,status text);
                insert into actors values(1,'active');
                create table explore_clock(tick integer);
                insert into explore_clock values(47);
                create table explore_position(actor integer);
                create table explore_minds(actor integer primary key,payload text);
                insert into explore_minds values(1,'{}');
            """)
            def native(sim,conn,day):
                conn.execute("insert into actors values(2,'active')")
                conn.execute("insert into explore_minds values(2,'{}')")
                return []
            with contextlib.ExitStack() as stack:
                for name in ('synchronize_native_goals','enforce_stay_constraints',
                             'install_world_clock','wake_character_reviews','advance_groups',
                             'advance_group_needs'):
                    stack.enter_context(patch.object(runtime,name))
                stack.enter_context(patch('rpg_world.population.reconcile_population'))
                stack.enter_context(patch.object(runtime,'advance_native_with_instructions',side_effect=native))
                stack.enter_context(patch.object(runtime,'frontier_physiology_kernels',return_value=(Mock(),Mock())))
                drift=stack.enter_context(patch.object(runtime,'advance_actor_minds',return_value=[]))
                results=[]
                for _ in range(2):
                    c.execute('begin')
                    runtime.Scheduler.advance(scheduler,c,1)
                    self.assertEqual(drift.call_args.kwargs['skip_actors'],{2})
                    results.append(tuple(c.iterdump()))
                    c.rollback()
                    self.assertEqual(val(c,'select count(*) from explore_minds'),1)
                self.assertEqual(results[0],results[1])

    def test_roster_discovers_native_minds_without_provisioning_economy(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(8,'character','active'),(3,'character','active'),(2,'character','dead'),(9,'institution','active');
                create table explore_clock(tick integer);insert into explore_clock values(40);
                create table explore_minds(actor integer primary key,payload text);
                insert into explore_minds values(8,'{}'),(3,'{}'),(2,'{}'),(9,'{}');
                create table civilian_enterprises(id integer primary key,owner_actor_id integer,cash integer);
                insert into civilian_enterprises values(1,3,5);
                create table market_goods(id integer primary key);
                insert into market_goods values(2);
            """)
            scheduler.refresh_roster(c)
            self.assertEqual(c.execute('select actor,observed_tick from sched_roster order by actor').fetchall(),[(3,40),(8,40)])
            self.assertEqual(val(c,'select count(*) from sched_accounts'),0)
            scheduler.bind_account(c,3,1,2)
            self.assertEqual(val(c,'select cash from civilian_enterprises where id=1'),5)
            with self.assertRaises(ValueError):scheduler.bind_account(c,8,1,2)
            c.execute("insert into actors values(5,'character','active')")
            c.execute("insert into explore_minds values(5,'{}')")
            scheduler.refresh_roster(c)
            self.assertEqual(val(c,'select count(*) from sched_roster'),3)

    def test_linked_population_actor_shares_native_physiology_in_both_detail_modes(self):
        from rpg_world.population import GROUP_SCHEMA
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+GROUP_SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active'),(2,'character','active');
                create table explore_clock(tick integer);insert into explore_clock values(40);
                create table explore_minds(actor integer primary key,payload text);
                insert into sched_group_identities(cohort,uid,reserved_actor_id,actor) values(7,1,1,1);
            """)
            for actor in (1,2):
                c.execute('insert into explore_minds values(?,?)',(actor,dump({'needs':{'hunger':20},'traits':{'identity':actor}})))
            scheduler.refresh_roster(c)
            self.assertEqual(c.execute('select actor from sched_roster order by actor').fetchall(),[(1,),(2,)])
            scheduler.set_detail(c,1,'aggregate')
            scheduler.set_detail(c,2,'detailed')
            def drift(mind,hours):mind['needs']['hunger']+=hours*2
            awake=Mock(side_effect=drift)
            advance_actor_minds(c,2,awake)
            self.assertEqual(awake.call_count,1)
            self.assertEqual(actor_mind(c,1)['needs']['hunger'],22)
            self.assertEqual(actor_mind(c,2)['needs']['hunger'],22)
            scheduler.set_detail(c,1,'detailed')
            scheduler.set_detail(c,2,'aggregate')
            scheduler.refresh_roster(c)
            self.assertEqual(c.execute('select actor from sched_roster order by actor').fetchall(),[(1,),(2,)])
            advance_actor_minds(c,2,awake)
            self.assertEqual(awake.call_count,2)
            for actor in (1,2):
                self.assertEqual(actor_mind(c,actor),{'needs':{'hunger':24},'traits':{'identity':actor}})
            self.assertEqual(val(c,'select actor from sched_group_identities where cohort=7 and uid=1'),1)

    def test_stay_constraint_uses_native_location_hierarchy_and_interrupts(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text,current_location_id integer);
                insert into actors values(1,'character','active',3);
                create table locations(id integer primary key,parent_location_id integer);
                insert into locations values(1,null),(2,1),(3,2),(4,1);
                create table travel_plans(id integer primary key,subject_kind text,subject_id integer,
                    status text,destination_location_id integer,metadata_json text);
                create table explore_clock(tick integer);
                insert into explore_clock values(40);
            """)
            self.assertTrue(runtime.within_location(c,3,2))
            self.assertFalse(runtime.within_location(c,4,2))
            with self.assertRaises(ValueError):scheduler.instruct(c,'invalid',1,ticks=336,kind='stay',location=4)
            receipt=scheduler.instruct(c,'town',1,ticks=336,kind='stay',location=2)
            self.assertEqual(receipt['expires_tick'],376)
            runtime.enforce_stay_constraints(c,40)
            self.assertIsNone(val(c,'select interrupted_tick from sched_instructions where id=?',('town',)))
            c.execute('update actors set current_location_id=4 where id=1')
            runtime.enforce_stay_constraints(c,41)
            self.assertEqual(val(c,'select interrupted_tick from sched_instructions where id=?',('town',)),41)
            self.assertEqual(val(c,'select current_location_id from actors where id=1'),4)

    def test_physical_floor_overrides_requested_sleep_only_when_food_feasible(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active');
                create table explore_clock(tick integer);
                insert into explore_clock values(40);
                insert into sched_roster values(1,40);
                insert into sched_config values(1,'fixture');
            """)
            scheduler.instruct(c,'rest',1,'sleep',10,priority=999)
            scheduler.decide=lambda c,a:{'selected':'sleep','scores':{'sleep':10,'meal':1,'idle':-100},'needs':{'hunger':100}}
            self.assertEqual(scheduler.register_action(c,'urgent',1,12)[3],'meal')
            self.assertIsNone(val(c,'select consumed_action from sched_instructions where id=?',('rest',)))
            scheduler.decide=lambda c,a:{'selected':'idle','scores':{'sleep':10,'idle':-100},'needs':{'hunger':100}}
            self.assertEqual(scheduler.register_action(c,'feasible',1,12)[3],'sleep')

    def test_instruction_lifecycle_and_universal_native_identity(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.executescript(runtime.SCHEMA+"""
                create table actors(id integer primary key,actor_type text,status text);
                insert into actors values(1,'character','active'),(2,'character','active'),(3,'character','dead'),(4,'institution','active');
                create table explore_clock(tick integer);
                insert into explore_clock values(40);
            """)
            # No entries in the integrated specialist roster are needed.
            candidates=('native:walk','native:rest','native:hold:current_commitments')
            scheduler.instruct(c,'low',1,'native:walk',kind='prefer')
            scheduler.instruct(c,'block',1,'native:walk',5,kind='avoid',priority=10)
            scheduler.instruct(c,'later',1,'native:rest',2,kind='once',priority=20,delay=2)
            scheduler.instruct(c,'other',2,'native:walk',kind='prefer')
            self.assertEqual(runtime.instruction_selection(c,1,40,candidates),({candidates[1],candidates[2]},None))
            self.assertEqual(runtime.instruction_selection(c,2,40,candidates)[1],('other','native:walk','prefer'))
            self.assertEqual(runtime.instruction_selection(c,1,42,candidates)[1],('later','native:rest','once'))
            self.assertIsNone(runtime.instruction_selection(c,1,44,candidates)[1])
            self.assertEqual(runtime.instruction_selection(c,1,45,candidates)[1],('low','native:walk','prefer'))
            before=digest(c)
            self.assertEqual(scheduler.instruct(c,'low',1,'native:walk',kind='prefer')['activates_tick'],40)
            self.assertEqual(digest(c),before)
            with self.assertRaises(ValueError):scheduler.instruct(c,'low',1,'native:rest',kind='prefer')
            with self.assertRaises(ValueError):scheduler.instruct(c,'dead',3,'native:walk')
            with self.assertRaises(ValueError):scheduler.instruct(c,'institution',4,'native:walk')
            with self.assertRaises(ValueError):scheduler.instruct(c,'fallback',1,'native:hold:current_commitments',kind='avoid')
            scheduler.cancel_instruction(c,'block',1)
            self.assertEqual(runtime.instruction_selection(c,1,40,candidates)[1],('low','native:walk','prefer'))
            self.assertEqual(scheduler.cancel_instruction(c,'block',1)['cancelled_tick'],40)

    def test_concurrent_instruction_replay_and_conflicts(self):
        scheduler=runtime.Scheduler.__new__(runtime.Scheduler)
        scheduler.sim=N(current_day=lambda db:scheduler.clock(db)//48)
        scheduler.decide=lambda db,actor:{'selected':'sleep' if actor==645 else 'idle',
            'scores':{'sleep':10 if actor==645 else -101,'idle':-100,'unimplemented':-102}}
        scheduler.check=Mock()
        scheduler.api=N(apply_awake_need_drift=lambda *args:None)
        scheduler.sleep=lambda *args:None
        scheduler.resolve_action=lambda *args:{'duration_hours':.5}
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.executescript(runtime.SCHEMA+"""
                create table cohorts(id integer primary key);
                create table actors(id integer primary key,actor_type text,status text,current_location_id integer);
                insert into actors values(645,'character','active',5),(142,'character','active',5);
                create table explore_clock(tick integer);
                insert into explore_clock values(40);
                create table explore_minds(actor integer,payload text);
                insert into explore_minds values(645,'{"needs":{}}'),(142,'{"needs":{}}');
                insert into sched_roster values(645,40),(142,40);
                insert into sched_config values(1,'fixture');
            """)
            before=digest(c)
            c.execute('SAVEPOINT replay')
            scheduler.instruct(c,'unavailable',645,'teleport')
            scheduler.simulate_tick(c)
            self.assertEqual(scheduler.action_receipt(c,'frontier:40:645')['selected'],'sleep')
            self.assertIsNone(val(c,"select consumed_action from sched_instructions where id='unavailable'"))
            c.execute('ROLLBACK TO replay')
            self.assertEqual(digest(c),before)
            scheduler.instruct(c,'unsupported',645,'unimplemented')
            with self.assertRaisesRegex(ValueError,'No action handler'):
                scheduler.simulate_tick(c)
            c.execute('ROLLBACK TO replay')
            self.assertEqual(digest(c),before)
            def run():
                instruction=scheduler.instruct(c,'chosen',645,'idle')
                scheduler.simulate_tick(c)
                receipt=scheduler.action_receipt(c,'frontier:40:645')
                self.assertEqual((receipt['selected'],receipt['tick_after']),('idle',41))
                self.assertEqual(scheduler.action_receipt(c,'frontier:40:142')['selected'],'idle')
                self.assertEqual(val(c,"select consumed_action from sched_instructions where id='chosen'"),'frontier:40:645')
                after=digest(c)
                self.assertEqual(scheduler.instruct(c,'chosen',645,'idle'),instruction)
                with self.assertRaisesRegex(ValueError,'Conflicting instruction ID'):
                    scheduler.instruct(c,'chosen',645,'sleep')
                self.assertEqual(digest(c),after)
                return receipt,after
            expected=run()
            c.execute('ROLLBACK TO replay')
            self.assertEqual(digest(c),before)
            self.assertEqual(run(),expected)
            c.execute('RELEASE replay')

    def test_duplicate_receipt_rejects_conflicting_request_without_mutation(self):
        scheduler = runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.row_factory = sqlite3.Row
            c.executescript(runtime.SCHEMA)
            receipt = {'id': 'done', 'actor': 645, 'tick_before': 40, 'tick_after': 41}
            c.execute('insert into sched_actions values(?,?,?,?,?)',
                      ('done', 645, 40, dump({'dc': 12}), dump(receipt)))
            before = digest(c)
            self.assertEqual(scheduler.action_receipt(c, 'done'), receipt)
            self.assertEqual(scheduler.action_receipt(c, 'done', 645, 12), receipt)
            with self.assertRaisesRegex(ValueError, 'conflicting duplicate actor'):
                scheduler.action_receipt(c, 'done', 142)
            with self.assertRaisesRegex(ValueError, 'conflicting duplicate DC'):
                scheduler.action_receipt(c, 'done', 645, 13)
            self.assertEqual(digest(c), before)

    def test_pending_objectives_require_own_accepted_belief(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table explore_objectives(id text,actor integer,payload text,
                    claim integer,status text);
                create table actor_beliefs(actor_id integer,claim_id integer,stance text,
                    primary key(actor_id,claim_id));
                insert into explore_objectives values
                    ('verify:1',645,'{}',1,'pending'),
                    ('verify:2',645,'{}',2,'pending'),
                    ('verify:3',645,'{}',3,'pending'),
                    ('verify:4',645,'{}',4,'confirmed'),
                    ('verify:5',142,'{}',5,'pending'),
                    ('verify:6',645,'{}',6,'pending');
                insert into actor_beliefs values
                    (645,1,'accepts'),(645,2,'rejects'),(142,3,'accepts'),
                    (645,4,'accepts'),(142,5,'accepts'),(645,6,'accepts');
            """)
            before = digest(c)
            self.assertEqual(pending_map_objectives(c, 645), [
                ('verify:1', '{}', 1), ('verify:6', '{}', 6)])
            self.assertEqual(pending_map_objectives(c, 142), [('verify:5', '{}', 5)])
            self.assertEqual(digest(c), before)

    def test_fractional_roster_balances_are_rejected_not_rounded(self):
        scheduler = runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table sched_accounts(actor integer,enterprise integer,food_good integer);
                create table civilian_enterprises(id integer primary key,cash real,location_id integer);
                create table commercial_stock(enterprise_id integer,location_id integer,
                    good_id integer,quantity real);
                insert into sched_accounts values(645,106,2);
                insert into civilian_enterprises values(106,12,51);
                insert into commercial_stock values(106,51,2,3);
            """)
            self.assertEqual(scheduler.accounts(c), {
                645: {'enterprise': 106, 'good': 2, 'food': 3, 'cash': 12, 'location': 51}})
            for table, update, restore in (
                ('civilian_enterprises', 'cash=11.5', 'cash=12'),
                ('commercial_stock', 'quantity=2.5', 'quantity=3'),
            ):
                c.execute(f'update {table} set {update}')
                before = digest(c)
                with self.assertRaisesRegex(ValueError, 'Fractional accounting'):
                    scheduler.accounts(c)
                self.assertEqual(digest(c), before)
                c.execute(f'update {table} set {restore}')

    def test_scheduler_cli_refuses_later_layers_before_loading_engines(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'campaign.db'
            prefix = ['--sources', directory, '--db', str(path)]
            for table, entrypoint in (
                ('work_config', 'rpg_world.economy'),
                ('story_config', 'rpg_world.story'),
                ('supply_config', 'rpg_world --layer supply'),
                ('news_config', 'rpg_world --layer news'),
            ):
                with sqlite3.connect(path) as c:
                    c.execute(f'create table {table}(id integer)')
                    before = digest(c)
                for command in (['advance', '1'], ['verify']):
                    with self.subTest(table=table, command=command[0]), \
                         patch.object(runtime, 'Scheduler') as scheduler, \
                         contextlib.redirect_stderr(io.StringIO()) as err:
                        with self.assertRaises(SystemExit) as stopped:
                            runtime.main(prefix + command)
                        self.assertEqual(stopped.exception.code, 2)
                        self.assertIn(entrypoint, err.getvalue())
                        scheduler.assert_not_called()
                        with connect(path) as c:
                            self.assertEqual(digest(c), before)

class ImplicitIdentityAllocationTests(unittest.TestCase):
    def test_birth_epochs_retirement_and_nonrecycling(self):
        from rpg_world.population import (GROUP_SCHEMA,reserve_background_uids,
            apply_background_identity_demography,background_uid_alive,background_uid_reserved)
        with sqlite3.connect(':memory:') as c:
            c.executescript("""create table world_state(id integer primary key,current_day integer);
                insert into world_state values(1,10);
                create table background_population_partitions(id integer primary key,sample_size integer);
                insert into background_population_partitions values(1,32);
                create table background_population_identity_links(partition_id integer,local_uid integer,status text);
                """+GROUP_SCHEMA)
            c.execute('begin immediate')
            self.assertEqual(reserve_background_uids(c,1,3),(33,35))
            c.execute('update world_state set current_day=25 where id=1')
            apply_background_identity_demography(c,1,2,1)
            self.assertEqual([tuple(r) for r in c.execute(
                'select first_uid,last_uid,allocated_day,origin from sched_background_uid_ranges order by first_uid')],
                [(33,35,10,'opening'),(36,37,25,'birth')])
            self.assertTrue(background_uid_reserved(c,1,33))
            self.assertFalse(background_uid_alive(c,1,33))
            self.assertTrue(background_uid_alive(c,1,34))
            self.assertTrue(background_uid_alive(c,1,37))
            self.assertFalse(background_uid_reserved(c,1,38))
            self.assertEqual(reserve_background_uids(c,1,1),(38,38))
            with self.assertRaises(sqlite3.DatabaseError):
                c.execute("update sched_background_uid_ranges set allocated_day=27 where first_uid=33")
            with self.assertRaises(sqlite3.DatabaseError):
                c.execute("delete from sched_background_uid_ranges where first_uid=33")
            c.rollback()
            self.assertEqual(val(c,'select count(*) from sched_background_uid_ranges'),0)


class OpeningCensusTests(unittest.TestCase):
    def setUp(self):
        from rpg_world.population import GROUP_SCHEMA,reconcile_native_identities
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.row_factory=sqlite3.Row
        self.c.executescript("""create table world_state(id integer primary key,current_day integer);
            insert into world_state values(1,0);
            create table locations(id integer primary key,parent_location_id integer);
            insert into locations values(1,null),(2,1),(3,null),(4,2),(5,null);
            create table actors(id integer primary key,actor_type text,status text,home_location_id integer,current_location_id integer);
            insert into actors values(1,'character','active',4,3),(2,'character','active',null,5),
                (3,'character','active',1,1),(4,'character','active',3,3),(5,'character','historical',null,null);
            create table households(id integer primary key,location_id integer);
            insert into households values(1,2);
            create table actor_life_profiles(actor_id integer,current_household_id integer,birth_day integer,life_status text);
            insert into actor_life_profiles values(4,1,-10000,'living');
            create table life_events(id integer primary key,day integer,event_kind text,actor_id integer,location_id integer);
            insert into life_events values(1,-10000,'birth',4,2);
            create table background_population_yearly_balances(source_id integer,period_day integer,births real,deaths real);
            create table background_population_movements(id integer primary key,from_source_id integer,to_source_id integer,population real);
            create table excess_mortality_ledger(id integer primary key,population_source_id integer,applied_population_deaths real,status text);
            insert into excess_mortality_ledger values(1,null,0,'unresolved');
            create table background_population_sources(id integer primary key,location_id integer,population_estimate real);
            insert into background_population_sources values(10,1,12.5),(20,3,8.5),(30,null,6);
            create table background_population_partitions(id integer primary key,source_id integer,sample_size integer);
            insert into background_population_partitions values(1,10,3),(2,20,2),(3,30,1);
            create table background_population_identity_links(partition_id integer,local_uid integer,status text,actor_id integer);
            insert into background_population_identity_links values(1,1,'crystallized',3),(1,2,'dead',null);
            """+GROUP_SCHEMA)
        reconcile_native_identities(self.c);self.c.commit()

    def test_unresolved_census_is_read_only_and_failed_allocation_is_atomic(self):
        from rpg_world.population import background_census_report,reserve_opening_background_identities
        before=digest(self.c)
        report=background_census_report(self.c)
        self.assertEqual(report['unattributed'],[2])
        self.assertEqual([(a['actor'],a['source'],a['anchor_location']) for a in report['attributed']],
                         [(1,10,4),(4,10,2)])
        self.assertEqual([s['identity_population'] for s in report['sources']],[13,8,6])
        self.assertEqual(digest(self.c),before)
        self.c.execute('begin immediate')
        with self.assertRaisesRegex(ValueError,'no unique population source'):
            reserve_opening_background_identities(self.c)
        self.assertEqual(digest(self.c),before)
        with self.assertRaisesRegex(ValueError,'nonresident identity'):
            reserve_opening_background_identities(self.c,assignments={3:10})
        self.assertEqual(digest(self.c),before)

    def test_allocation_conserves_native_totals_and_residence_is_not_travel(self):
        from rpg_world.population import (background_census_report,reserve_opening_background_identities,
            verify_background_identity_coverage)
        before=digest(self.c)
        self.c.execute('begin immediate')
        result=reserve_opening_background_identities(self.c,assignments={2:20})
        self.assertEqual(result['state'],'opening_allocated')
        self.assertEqual(result['world_population'],27)
        self.assertEqual([s['reserved_slots'] for s in result['sources']],[9,5,5])
        self.assertEqual([s['provisional_residual'] for s in result['sources']],[0,0,0])
        self.assertEqual([tuple(r) for r in self.c.execute('select population_estimate from background_population_sources order by id')],
                         [(12.5,),(8.5,),(6.0,)])
        self.assertEqual(val(self.c,'select count(*) from sched_background_uid_ranges'),3)
        self.assertEqual(val(self.c,'select count(*) from actors'),5)
        with self.assertRaisesRegex(ValueError,'unallocated native world'):
            reserve_opening_background_identities(self.c)
        self.c.execute('update actors set home_location_id=3,current_location_id=3 where id=1')
        self.assertEqual([s['provisional_residual'] for s in verify_background_identity_coverage(self.c)],[0,0,0])
        with self.assertRaises(sqlite3.DatabaseError):
            self.c.execute('update sched_named_opening_sources set source=20 where actor=1')
        # A later native birth cannot silently alter the opening attribution.
        self.c.execute("insert into actors values(6,'character','active',1,1)")
        self.assertEqual(background_census_report(self.c)['unregistered'],[6])
        with self.assertRaisesRegex(ValueError,'lack permanent identity registration'):
            verify_background_identity_coverage(self.c)
        from rpg_world.population import reconcile_native_identities
        reconcile_native_identities(self.c)
        self.assertEqual(background_census_report(self.c)['unattributed'],[6])
        with self.assertRaisesRegex(ValueError,'lack opening source attribution'):
            verify_background_identity_coverage(self.c)
        self.c.rollback()
        self.assertEqual(digest(self.c),before)
        self.c.execute('begin immediate')
        self.assertEqual(reserve_opening_background_identities(self.c,assignments={2:20}),result)
        self.c.rollback()


    def test_native_birth_and_death_receipts_are_attributed_once(self):
        from rpg_world.population import (background_census_report,reserve_opening_background_identities,
            reconcile_native_identities,verify_background_identity_coverage)
        c=self.c;before=digest(c)
        c.execute('begin immediate')
        reserve_opening_background_identities(c,assignments={2:20})
        self.assertEqual(val(c,'select last_event from sched_native_life_cursor'),1)
        self.assertEqual(val(c,'select count(*) from sched_native_life_receipts'),0)
        # Model the exact records produced by native register_birth. The
        # child's current location deliberately differs from its birth event.
        c.execute('update world_state set current_day=5 where id=1')
        c.execute("insert into actors values(6,'character','active',3,3)")
        c.execute("insert into actor_life_profiles values(6,null,5,'living')")
        c.execute("insert into life_events values(2,5,'birth',6,4)")
        reconcile_native_identities(c)
        self.assertEqual(tuple(c.execute('select event,actor,kind,source,anchor_location from sched_native_life_receipts').fetchone()),
            (2,6,'birth',10,4))
        report=background_census_report(c)
        self.assertIn(dict(actor=6,source=10,anchor_location=4,basis='birth_event'),report['attributed'])
        self.assertEqual(report['unattributed'],[])
        self.assertEqual((report['sources'][0]['named_birth_events'],report['sources'][0]['provisional_residual']),(1,-1))
        self.assertEqual(report['world_population'],27)
        # Retrying the native event or registry must never allocate another person.
        c.execute("insert into life_events values(3,5,'birth',6,4)")
        reconcile_native_identities(c);reconcile_native_identities(c)
        self.assertEqual(val(c,'select count(*) from sched_native_life_receipts'),1)
        self.assertEqual(val(c,'select last_event from sched_native_life_cursor'),3)
        c.execute("update actors set status='deceased' where id=6")
        c.execute("update actor_life_profiles set life_status='deceased' where actor_id=6")
        c.execute("insert into life_events values(4,5,'death',6,3)")
        reconcile_native_identities(c)
        self.assertEqual(tuple(c.execute("select event,actor,kind,source,anchor_location from sched_native_life_receipts where kind='death'").fetchone()),
            (4,6,'death',10,3))
        report=background_census_report(c)
        self.assertEqual((report['sources'][0]['named_birth_events'],report['sources'][0]['named_death_events']), (1,1))
        self.assertEqual([s['provisional_residual'] for s in verify_background_identity_coverage(c)],[0,0,0])
        # Native expected counts are deliberately not mistaken for extra births
        # or deaths after the individually recorded lifecycle events.
        c.execute('insert into background_population_yearly_balances values(10,365,2.5,1.25)')
        c.execute('insert into background_population_movements values(1,10,20,1.5)')
        c.execute("update excess_mortality_ledger set population_source_id=10,applied_population_deaths=.75,status='applied' where id=1")
        report=background_census_report(c);s=report['sources'][0]
        self.assertEqual((s['native_expected_annual_births'],s['native_expected_annual_deaths'],
            s['native_aggregate_movement_net'],s['native_applied_excess_deaths']),(2.5,1.25,-1.5,.75))
        self.assertEqual(s['allocated_implicit_births'],0)
        self.assertEqual(report['world_population'],27)
        # A birth without a native source is still an actual permanent person.
        c.execute("insert into actors values(7,'character','active',1,1)")
        c.execute("insert into actor_life_profiles values(7,null,5,'living')")
        c.execute("insert into life_events values(5,5,'birth',7,5)")
        reconcile_native_identities(c)
        report=background_census_report(c)
        self.assertEqual(report['unattributed'],[7])
        self.assertEqual(report['unattributed_life_events'],[dict(event=5,actor=7,kind='birth',anchor_location=5)])
        # One malformed native event must roll back the whole receipt batch,
        # preserving its cursor for a corrected retry.
        c.execute("insert into actors values(8,'character','active',1,1),(9,'character','active',1,1)")
        c.execute("insert into actor_life_profiles values(8,null,5,'living'),(9,null,4,'living')")
        c.execute("insert into life_events values(6,5,'birth',8,1),(7,5,'birth',9,1)")
        with self.assertRaisesRegex(ValueError,'contradicts permanent birth date'):
            reconcile_native_identities(c)
        self.assertEqual(val(c,'select last_event from sched_native_life_cursor'),5)
        self.assertEqual(val(c,'select count(*) from sched_native_life_receipts where event>5'),0)
        self.assertEqual(val(c,'select count(*) from sched_native_identities where actor in (8,9)'),0)
        self.assertEqual(background_census_report(c)['unprocessed_life_events'],2)
        c.execute('update actor_life_profiles set birth_day=5 where actor_id=9')
        reconcile_native_identities(c)
        self.assertEqual(val(c,'select count(*) from sched_native_identities where actor in (8,9)'),2)
        self.assertEqual(val(c,'select count(*) from sched_native_life_receipts where event>5'),2)
        self.assertEqual(val(c,'select last_event from sched_native_life_cursor'),7)
        c.rollback()
        self.assertEqual(digest(c),before)


if __name__ == "__main__":
    unittest.main()
