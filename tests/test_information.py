"""Routine information verification."""
from rpg_world.characters import actor_memory_record, persist_memory
from tests.scenarios import scenario_command
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as N
from rpg_world import environment, information
from rpg_world.state import connect, digest, dump, val
from rpg_world.upstream import run_worker
import sqlite3
from tests.scenarios.knowledge import initial_rumor_action, rumor_scores
from tests.scenarios.investigation import investigation_attempt
from rpg_world.state import sha
import subprocess
import sys
from tempfile import TemporaryDirectory
from tests.scenarios.investigation import search_lead,confront,dispute_followup,unified_search,reload_unified_search
import random
import uuid
from tests.scenarios.knowledge import apply_reports,run_reports,apply_received
from tests.scenarios.knowledge import derive_map_objectives,apply_map_objectives,derive_decision,SCHEMAS,run
from tests.scenarios.investigation import record_native_witness, close_observation
from tests.scenarios.knowledge import derive_knowledge
from copy import deepcopy
from tests.scenarios.investigation import recognized_accounts,witness_chain,injury_mystery
from types import SimpleNamespace
from tests.scenarios.investigation import revisit
from unittest.mock import Mock
from rpg_world.information import NewsScheduler, SCHEMA

# Information audit pass86
class InformationAudit(unittest.TestCase):
    def test_stale_or_forged_testimony_is_rejected_before_publication(self):
        c,s=NewsMigrationTest.fixture(self)
        c.execute("insert into news_contacts(interaction,action,actor,target,invitation_tick) values(11,'news:0',1,2,336)")
        c.execute("insert into interaction_actions values(103,11,'accept',2)")
        c.commit()
        report=s.candidate_report(c,1,2)
        before=digest(c)
        for key,value in [('confidence',1),('reliability',.5),('origin_tick',480),
                          ('proposition_text','A new job exists'),('hop',20),('origin',3),('contract','other')]:
            with self.subTest(key=key), self.assertRaises(AssertionError):
                s.transmit(c,1,2,dict(report,**{key:value}),11,103)
            self.assertEqual(digest(c),before)
        s.info._testimony_reliability.assert_not_called()
        self.assertIsNone(s.transmit(c,1,2,report,11,103))
        self.assertEqual(digest(c),before)
        calls=[]
        def add(c,claim,**kw):
            calls.append(kw)
            c.execute('insert into claim_evidence values(22,?)',(kw['reliability'],))
            return 22
        def observe(c,actor,claim,eid,**kw):
            self.assertEqual((actor,claim,eid),(2,1,22))
            c.execute('insert into actor_evidence_access values(22,2,?)',(kw['received_day'],))
            return N(stance='accepts')
        s.api=N(belief=N(add_claim_evidence=add,observe_claim=observe))
        s.info._testimony_reliability.return_value=.5
        c.execute('begin immediate')
        self.assertEqual(s.transmit(c,1,2,report,11,103),22)
        self.assertEqual((calls[0]['metadata']['parent_evidence'],calls[0]['metadata']['hop_count']),(21,1))
        self.assertEqual(val(c,'select evidence from news_access where holder=2'),22)
        c.rollback();self.assertEqual(digest(c),before)

    def test_recipient_evidence_pipeline_preserves_native_arguments(self):
        calls=[]
        belief=N(add_claim_evidence=lambda c,claim,**kw:calls.append(('add',claim,kw)) or 17,
                 observe_claim=lambda c,actor,claim,eid,**kw:calls.append(('observe',actor,claim,eid,kw)) or 'belief')
        r=N(api=N(belief=belief))
        evidence=dict(evidence_kind='provenance_testimony',summary='report',reliability=.5,source_actor_id=8,metadata={'hop':2})
        observe={'received_day':4,'access_kind':'local_testimony','weight':.6}
        self.assertEqual(information.EvidenceOperations.publish_evidence(r,None,3,evidence,9,observe),(17,'belief'))
        self.assertEqual(calls,[('add',3,evidence),('observe',9,3,17,observe)])
        self.assertEqual(information.observe_testimony(None,belief,4,7,evidence_kind='testimony',summary='claim',reliability=.6),(17,'belief'))
        self.assertEqual(calls[-1],('observe',7,4,17,{}))

    def test_direct_reply_uses_native_observation_for_participants(self):
        calls=[]
        s=information.EvidenceOperations()
        s.api=N(belief=N(ensure_claim=lambda c,key,statement,**kw:calls.append(('claim',key,statement,kw)) or 3,
                         add_claim_evidence=lambda c,claim,**kw:calls.append(('evidence',claim,kw)) or 17,
                         observe_claim=lambda c,actor,claim,eid,**kw:calls.append(('observe',actor,claim,eid,kw)) or N(stance='accepts')))
        self.assertEqual(s.record_reply(None,12,'A direct reply',8,[8,9],20,'accepted',4),(3,17))
        self.assertEqual(calls[0][1:3],('story:reply:12','A direct reply'))
        self.assertEqual(calls[1][2]['metadata'],{'interaction':12,'outcome':'accepted','not_private_attitude':True})
        self.assertEqual(calls[1][2]['source_id'],20)
        self.assertEqual(calls[2:],[('observe',actor,3,17,dict(received_day=4,access_kind='direct_reply',weight=1,reason='direct interaction reply')) for actor in (8,9)])

    def test_current_routine_tie_policy_and_higher_verification_score(self):
        with connect(':memory:') as c:
            c.executescript("create table actor_beliefs(actor_id,claim_id,stance);insert into actor_beliefs values(1,2,'accepts'),(1,3,'rejects'),(4,2,'accepts')")
            rows=[dict(map=k,actor=a,claim=claim,status=status) for k,a,claim,status in
                  [('a',1,2,'pending'),('b',1,3,'pending'),('c',4,2,'pending'),('d',1,2,'confirmed'),('e',1,7,'pending')]]
            seen=[]
            r=N(clock=lambda c:99,score_action=lambda ch,w,a:seen.append((w,a['name'])) or 1)
            before=digest(c)
            d=information.objective_decision(r,c,1,{},rows)
            self.assertEqual(list(d['scores']),['family','meal','rest','verify:a'])
            self.assertEqual(d['selected'],'verify:a')
            r.score_action=lambda ch,w,a:2 if a['name']=='family' else 1
            self.assertEqual(information.objective_decision(r,c,1,{},rows)['selected'],'family')
            seen.clear()
            r.score_action=lambda ch,w,a:seen.append((w,a['name'])) or (2 if a['name']=='verify:a' else 1)
            d=information.objective_decision(r,c,1,{},rows)
            self.assertEqual(seen,[({'day':2,'hour':1.5},name) for name in ['family','meal','rest','verify:a']])
            self.assertEqual(d['selected'],'verify:a')
            self.assertEqual(digest(c),before)

    def test_map_objective_uses_owned_received_map_and_current_belief(self):
        with connect(':memory:') as c:
            c.execute('pragma foreign_keys=off')
            c.executescript(environment.SCHEMA+"create table actor_beliefs(actor_id,claim_id,stance)")
            c.execute('pragma foreign_keys=off')
            c.execute("insert into explore_maps values('original','run',1,5,2,'firsthand','[50,50]',100,null)")
            c.execute("insert into explore_reports values('report','run','original',1,2,9,?)",(dump({'content':'reported coordinate','coords':[1,2]}),))
            c.execute("insert into actor_beliefs values(2,9,'accepts')")
            api=N(build_demo_world=lambda:N(player_id=1),Fact=N,FactInferenceRule=N,
                  MysteryGraph=N(infer_events=lambda *a:[N(fact_id='verify')]))
            r=N(clock=lambda c:100,api=api,map=lambda run,actor,room,xy,skill,kind:('copy',xy))
            self.assertEqual(information.reconstruct_received_map(r,c,'run',2,'report'),('copy',[1,2]))
            self.assertEqual(information.map_verification_objective(r,c,'run',2,'copy')[1]['coords'],[1,2])
            c.execute("update explore_maps set room=3 where id='copy'")
            with self.assertRaises(ValueError):information.map_verification_objective(r,c,'run',2,'copy')
            c.execute("update explore_maps set room=2 where id='copy'")
            c.execute('delete from actor_beliefs')
            self.assertIsNone(information.map_verification_objective(r,c,'run',2,'copy'))
            with self.assertRaises(ValueError):information.reconstruct_received_map(r,c,'run',2,'report')
            c.execute("insert into actor_beliefs values(2,9,'accepts')")
            c.execute("update explore_reports set source=77")
            with self.assertRaises(ValueError):information.reconstruct_received_map(r,c,'run',2,'report')

    def test_physical_verification_rejects_stale_remote_or_rejected_evidence(self):
        with connect(':memory:') as c:
            c.execute('pragma foreign_keys=off')
            c.executescript(environment.SCHEMA+"create table actors(id integer primary key,current_location_id); insert into actors values(1,5);create table actor_beliefs(actor_id,claim_id,stance);insert into actor_beliefs values(1,9,'accepts')")
            c.execute('pragma foreign_keys=off')
            objective=dict(site=5,room=2,coords=[1,2],claim=9)
            c.execute("insert into explore_objectives values('verify','original','copy',1,9,'pending',?)",(dump(objective),))
            c.execute("insert into explore_visits values('retry',1,5,2,'verification',99,?)",(dump({'coords':[3,4]}),))
            c.commit()
            calls=[]
            r=N(clock=lambda c:100,publish_evidence=lambda *a:calls.append(a) or (17,'belief'))
            for changes in ([],["update explore_visits set tick=100","update actors set current_location_id=8"],
                            ["update explore_visits set tick=100","update actor_beliefs set stance='rejects'"],
                            ["update explore_visits set tick=100","update explore_objectives set claim=10"]):
                c.execute('begin immediate')
                for sql in changes:c.execute(sql)
                before=digest(c)
                with self.assertRaises(ValueError):information.verify_map_with_evidence(r,c,'retry',1,'verify')
                self.assertEqual(digest(c),before)
                c.rollback()
            self.assertEqual(calls,[])
            original=digest(c)
            c.execute('begin immediate');c.execute('update explore_visits set tick=100')
            self.assertEqual(information.verify_map_with_evidence(r,c,'retry',1,'verify'),(17,'belief',[3,4],False))
            self.assertEqual(calls[0][2]['polarity'],'contradicts')
            self.assertEqual(val(c,"select status from explore_objectives"),'contradicted')
            c.rollback();self.assertEqual(digest(c),original)

    def test_room_perception_uses_shared_split_without_leaking_unvisited_objects(self):
        layout={'rooms':[dict(x=0,y=0,w=2,h=2),dict(x=2,y=0,w=2,h=2)]}
        with connect(':memory:') as c:
            c.execute('pragma foreign_keys=off');c.executescript(environment.SCHEMA)
            c.execute("insert into explore_objects values(5,'a',0,0,0,'table'),(5,'b',1,2,0,'chest')")
            calls=[]
            def split(ids,room,locs,table):
                calls.append((room,dict(locs)))
                return [o for o in ids if locs[o]==room],[]
            loop=environment.Loop.__new__(environment.Loop);loop.api=N(split=split);loop.clock=lambda c:100
            seen=loop.perceive(c,'visit',1,5,layout,[(0,0),(1,1)],'firsthand')
            self.assertEqual(seen,{0:{'coords':[0,0],'objects':[{'id':'a','kind':'table'}]}})
            self.assertEqual(environment.known_objects(c,1,5),[{'id':'a','kind':'table','room':0,'tick':100}])
            self.assertEqual(calls,[('0',{'a':'0','b':'1'})])
            self.assertEqual(environment.visible_path_objects(split,{'0':layout['rooms'][0],'1':layout['rooms'][1]},
                {'a':'0','b':'1'},[(1,1)]),{'rooms':['0'],'objects':['a']})

    def test_search_replan_keeps_historical_local_urgency_and_never_queries_remote_subject(self):
        from rpg_world.characters import social_character
        with connect(':memory:') as c:
            c.executescript('create table actors(id integer primary key,current_location_id);insert into actors values(1,5),(2,5),(3,6),(4,null)')
            calls=[]
            def score(ch,w,act):
                calls.append((ch.copy(),dict(w),act))
                return ch['needs'].get('connection',0)+ch['activity_preferences']['socialize']
            adapter=N(score_action=score)
            result=information.search_replan(adapter,c,1,social_character(57,50,.2),lambda:{'day':4,'hour':10},.2,[4,3,99,2,1,2],return_target=8,
                                             ask_character=social_character(65,None,.5))
            self.assertEqual([(x['choice'],x['target'],x['score']) for x in result['candidates']],[('return',8,77),('stop',None,107),('ask_local',2,115)])
            self.assertEqual(result['selected']['target'],2)
            self.assertEqual(calls[-1][0]['needs'],{'connection':65})
            self.assertNotIn('family_duty',calls[-1][0]['activity_preferences'])
            self.assertEqual(information.search_replan(adapter,c,99,social_character(57,50,.2),{},.2,[2])['selected']['choice'],'stop')

    def test_anonymous_report_does_not_infer_responsibility_even_if_identity_verified(self):
        def infer(w,a,t):
            return [N(fact_id=r.conclusion) for r in w.inference_rules.values() if r.premises<=w.player_known_facts]
        api=N(build_demo_world=lambda:N(player_id=1),Fact=N,FactInferenceRule=N,MysteryGraph=N(infer_events=infer))
        self.assertEqual(information.anonymous_report_inference(api,'report',100),['followup'])
        self.assertEqual(information.anonymous_report_inference(api,'report',100,identity_verified=True),[])
        self.assertEqual(information.anonymous_report_inference(api,'report',100,identity_verified=True),[])
        with connect(':memory:') as c:
            c.executescript('create table actors(id integer primary key,current_location_id);insert into actors values(1,5),(2,6);create table locations(id integer primary key,name);insert into locations values(5,"home")')
            memory={}
            with self.assertRaises(AssertionError):information.note_anonymous_observation(c,lambda *a:self.fail('remote perception'),memory,1,2,5,100,2,{'suspect_eid':None,'identity_confidence':0})
            self.assertEqual(memory,{})

    def test_native_anonymous_assignment_restore_and_resolution(self):
        # Isolated synthetic engine supports the exact worker request/response shapes.
        with tempfile.TemporaryDirectory() as d:
            from tests.fixtures import synthetic_espionage_source
            synthetic_espionage_source(d)
            worker=lambda mode,payload:run_worker(d,mode,payload)
            gate=dict(native_tally='rejected',identity_verified=False,claim=48)
            with connect(':memory:') as c:
                c.execute('begin immediate')
                before=digest(c)
                for invalid in (dict(gate,native_tally='adopted'),dict(gate,identity_verified=True),dict(gate,claim=49)):
                    with self.assertRaises(AssertionError):
                        information.assign_pending_investigation(c,worker,tick=100,actor=1,name='Observer',claim=48,gate=invalid,duration=7)
                    self.assertEqual(digest(c),before)
                with self.assertRaisesRegex(ValueError,'Missing espionage checkpoint'):
                    information.synchronize_pending_mission(c,worker,100)
                self.assertEqual(digest(c),before)
                native=information.assign_pending_investigation(c,worker,tick=100,actor=1,name='Observer',claim=48,gate=gate,duration=7)
                pending=native['snapshot'];rng=native['rng']
                self.assertEqual(native['results'],[])
                self.assertEqual(pending['missions']['1']['description'],'Investigate anonymous report 48')
                self.assertIsNone(pending['missions']['1']['target_entity_id'])
                self.assertEqual(information.read_espionage_state(c,expected_tick=100),(100,pending,rng))
                c.commit();before=digest(c)
                c.execute('begin immediate')
                self.assertEqual(information.synchronize_pending_mission(c,worker,100),native)
                self.assertEqual(information.advance_espionage(c,worker,435,7)['results'],[])
                result=information.advance_espionage(c,worker,436,7)
                self.assertEqual(result['results'],[1]);self.assertEqual(result['rng'],[7,1])
                repeat=information.advance_espionage(c,worker,436,7)
                self.assertEqual(repeat['results'],[]);self.assertEqual(repeat['rng'],[7,1])
                c.rollback();self.assertEqual(digest(c),before)
                self.assertEqual(information.read_espionage_state(c),(100,pending,rng))

    def test_scheduler_verification_reuses_persisted_decision_without_rescoring(self):
        with connect(':memory:') as c:
            c.execute('pragma foreign_keys=off');c.executescript(environment.SCHEMA+"""
                create table actors(id integer primary key,current_location_id);insert into actors values(2,8);
                create table locations(id integer primary key,parent_location_id);insert into locations values(5,8);
                create table actor_beliefs(actor_id,claim_id,stance);insert into actor_beliefs values(2,9,'accepts');
            """)
            c.execute("insert into explore_objectives values('verify','original','copy',2,9,'pending',?)",
                      (dump(dict(site=5,room=2,coords=[1,2],claim=9,report='report')),))
            c.execute("insert into explore_reports values('report','original','map',1,2,9,?)",(dump(dict(confidence=.6)),))
            c.execute("insert into explore_sites values(5,'hash','{}','{}')")
            loop=environment.Loop.__new__(environment.Loop)
            loop.layout=lambda *a:{}
            loop.memory=lambda *a:.5
            loop.score_action=lambda *a:self.fail('persisted decision must not be rescored')
            loop.api=N(travel=lambda *a:None)
            loop._scheduled_decision=dict(actor=2,selected='verify',scores={'verify':5,'rest':1})
            stages=[]
            result=loop.verify_objective(c,'retry',1,2,5,'verify',12,False,False,
                lambda label,payload:stages.append((label,payload)),lambda status,**kw:dict(status=status,**kw))
            self.assertEqual(result,{'status':'no_known_route','objective':'verify'})
            self.assertEqual(stages[0],('Aevum: activity selection',dict(selected='verify',scores={'verify':5,'rest':1})))

    def test_optional_mission_checkpoint_does_not_reverse_or_replace_corrupt_state(self):
        with connect(':memory:') as c:
            calls=[]
            def worker(mode,request):
                calls.append((mode,request))
                return dict(snapshot={'missions':{}},rng=[request['seed']],results=[])
            c.execute('begin immediate')
            before=digest(c)
            for tick in (-1,1.5,True):
                with self.assertRaises(ValueError):information.advance_espionage(c,worker,tick,7)
                self.assertEqual(digest(c),before)
            result=information.advance_espionage(c,worker,100,7)
            self.assertEqual(result['rng'],[7]);c.commit()
            original=digest(c)
            c.execute('begin immediate')
            with self.assertRaises(ValueError):information.advance_espionage(c,worker,99,7)
            self.assertEqual(digest(c),original);c.rollback()
            c.execute('begin immediate');c.execute("update espionage_state set sha256='bad'")
            before=digest(c)
            with self.assertRaises(AssertionError):information.advance_espionage(c,worker,101,7)
            self.assertEqual(digest(c),before);self.assertEqual(len(calls),1);c.rollback()
            c.execute('begin immediate')
            information.advance_espionage(c,worker,101,7)
            self.assertEqual(calls[-1][1]['rng'],[7]);c.rollback()
            self.assertEqual(digest(c),original)

# Initial rumor action
class InitialRumorActionTest(unittest.TestCase):
    def test_branches_and_first_option_ties(self):
        for value,expected in ((.8,'a'),(.2,'z'),(.5,'a')):
            with self.subTest(value=value):
                c=sqlite3.connect(':memory:'); self.addCleanup(c.close)
                c.row_factory=sqlite3.Row
                c.executescript('''create table calendar(day);insert into calendar values(306);
                  create table model_requests(id,input_json);
                  create table interactions(id integer primary key,proposer_actor_id,recipient_actor_id,status);
                  insert into interactions values(1,140,99,'accepted');''')
                opts=[{'candidate_key':'a','target_actor_id':99,'utility_hint':2},
                      {'candidate_key':'z','target_actor_id':142,'utility_hint':2},
                      {'candidate_key':'rest','target_actor_id':None,'utility_hint':1}]
                proposals=[]; signatures=[]
                def create(c,actor,phase,provider):
                    self.assertEqual((actor,phase,provider),(140,'ACTIVE','chatgpt'))
                    c.execute('insert into model_requests values(1,?)',(json.dumps({'candidate_options':opts}),))
                    return {'request_id':1}
                def import_response(c,rid,response):
                    self.assertEqual(rid,1); proposals.append(json.loads(response))
                def apply(c,rid):
                    chosen=proposals[-1]['proposal']['candidate_key']
                    c.execute('insert into interactions values(2,140,?,?)',(99 if chosen=='a' else 142,'accepted'))
                    c.execute("insert into interactions values(3,645,140,'accepted')")
                    return {'applied':True}
                def advance(c,n):
                    self.assertEqual(n,7); c.execute('update calendar set day=day+?',(n,))
                def links(sig):
                    signatures.append(sig); return [N(predicted_value=value)]
                def score(char,world,action):
                    self.assertEqual(world,{'day':306,'hour':10})
                    self.assertEqual(char['needs'],{'connection':57,'fatigue':30})
                    self.assertEqual(action['satisfies'],{'fatigue':40} if action['name']=='rest' else {'connection':40})
                    return {'score':0 if action['name']=='rest' else char['activity_preferences']['socialize']}
                sim=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],advance_connection=advance)
                mg=N(create_decision_request=create,import_response=import_response,apply_model_request=apply)
                result=initial_rumor_action(c,sim,mg,N(get_links_for_event=links),score)
                self.assertEqual(signatures,['mediator:99'])
                self.assertEqual(result['choice']['key'],expected)
                self.assertEqual(proposals[-1]['proposal'],{'candidate_key':expected,'rationale':'Aevum score using saved report memory'})
                self.assertEqual((result['day_start'],result['day_end']),(306,313))
                self.assertEqual([i['id'] for i in result['interactions']],[2])
                self.assertEqual((result['integrity'],result['fk']),('ok',0))
                self.assertEqual(result['scores'][1]['score'],50)
                self.assertTrue(result['result']['applied'])

    def test_shared_scores_preserve_feedback_tie_policy(self):
        opts=[{'candidate_key':'a','target_actor_id':99,'utility_hint':2},
              {'candidate_key':'z','target_actor_id':142,'utility_hint':2}]
        scores=rumor_scores(None,N(current_day=lambda c:1),opts,lambda _:0.5,lambda *a:{'score':10})
        self.assertEqual(max(scores,key=lambda x:(x['score'],x['utility']))['key'],'a')
        self.assertEqual(max((x['score'],x['utility'],x['key']) for x in scores)[2],'z')

    def test_transmission_correction_and_local_memory(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from tests.scenarios.knowledge import initial_rumor_branch
        for label in ('correction','no_correction'):
            with self.subTest(label=label), TemporaryDirectory() as root:
                c=sqlite3.connect(':memory:'); self.addCleanup(c.close)
                evidence=[]; learned=[]; logs=[]; relations={}; transmissions=[]
                class Rumor:
                    def __init__(self,content,actor,position,confidence_level):
                        self.content=content; self.confidence_level=confidence_level
                    def spread(self,sender,recipient,mutation_chance):
                        transmissions.append((sender,recipient,mutation_chance))
                        return self
                    def decay(self,n): self.confidence_level-=.1*n
                class Memory:
                    def observe(self,**kw):
                        self.value=1 if kw['outcome_valence']=='pos' else 0
                        learned.append(kw)
                    def get_links_for_event(self,event):
                        return [N(predicted_value=self.value)]
                    def save(self,path,overwrite):
                        Path(path).write_text(json.dumps({'value':self.value}))
                def add(c,cid,**kw):
                    evidence.append(kw); return len(evidence)
                def observe(c,actor,cid,eid):
                    stance='rejects' if evidence[eid-1].get('polarity')=='contradicts' else 'accepts'
                    return N(as_dict=lambda:{'stance':stance})
                def log(c,event):
                    logs.append(event); return len(logs)
                def effect(c,actor,target,day,**kw):
                    relations[actor]=kw['trust_delta']
                belief=N(ensure_claim=lambda *a:1,add_claim_evidence=add,observe_claim=observe)
                sim=N(current_day=lambda c:306,SimEvent=lambda *a,**kw:(a,kw),log_event=log)
                rel=N(relationship_view=lambda c,a,b:relations.get(a,0),record_relationship_effect=effect)
                result=initial_rumor_branch(c,label,Path(root),sim,belief,rel,Rumor,Memory,N(POSITIVE='pos',NEGATIVE='neg'))
                self.assertEqual(transmissions,[('437','140',0),('140','142',0),('142','143',0)])
                self.assertEqual(len(evidence),5 if label=='correction' else 3)
                self.assertEqual([round(x['reliability'],2) for x in evidence[:3]],[.8,.7,.6])
                self.assertEqual(result['memories'],{140:1 if label=='correction' else 0,142:0,143:0})
                self.assertEqual(relations,{140:4 if label=='correction' else -4,142:-4,143:-4})
                self.assertEqual([x[1]['visibility'] for x in logs],['private']*3)
                self.assertEqual(len(list(Path(root).glob('*.json'))),3)
                self.assertEqual(len(learned),3)

# Investigation attempt
class InvestigationAttemptTest(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.executescript('''
        create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,14690);
        create table explore_minds(actor integer primary key,payload text not null); insert into explore_minds values(142,'{}');
        create table actors(id integer primary key,current_location_id); insert into actors values(142,12);
        create table commercial_stock(enterprise_id,good_id,quantity); insert into commercial_stock values(1,2,8);
        create table integration_checkpoint(payload text not null);
        create table integration_receipts(event_key primary key,day,result);
        ''')
        self.payload={'current_projection':{'witness_inference':{'inferred':['followup'],'identity_verified':False,'anonymous_key':'unknown:142:14690','claim':93}}}
        self.c.execute('insert into integration_checkpoint values(?)',(json.dumps(self.payload),))
        self.c.commit()
        self.steps=['observe']; self.expanded={'elapsed':2,'trajectory':['observed']}; self.views=[]

    def args(self):
        def choose(v,horizon):
            self.assertEqual(horizon,1)
            return {'selected':{'steps':self.steps}}
        def view(*args):
            self.views.append(args)
            return args
        def expand(v,state,step,horizon):
            self.assertEqual((state,step,horizon),('initial','observe',1))
            return self.expanded,'blocked'
        return (lambda:N(choose=choose),view,expand,lambda v:'initial',lambda s:s,
                lambda a:{'routine':{},'condition':{'hunger':1},'preferences':{},'competencies':{'recipes':[]}})

    def test_observation_persists_unresolved_and_rolls_back(self):
        before=digest(self.c)
        self.c.execute('begin immediate')
        x=investigation_attempt(self.c,*self.args())
        self.assertEqual((x['source_claim'],x['end_tick'],x['identity_verified']),(93,14692,False))
        self.assertEqual(x['trajectory'],['observed'])
        self.assertEqual(self.views[0][3]['position']['value'],'12')
        self.assertEqual(self.views[0][3]['anonymous_report']['value'],'unknown:142:14690')
        self.assertEqual(self.c.execute('select tick from explore_clock').fetchone(),(14692,))
        self.assertEqual(self.c.execute('select payload from explore_minds where actor=142').fetchone(),('{}',))
        self.assertEqual(self.c.execute('select * from integration_receipts').fetchone(),('investigate:142:14690',306,'observe'))
        s=json.loads(self.c.execute('select payload from integration_checkpoint').fetchone()[0])
        self.assertEqual(s['current_projection']['witness_inference'],self.payload['current_projection']['witness_inference'])
        self.assertEqual(s['current_projection']['investigation_attempt'],x)
        self.assertEqual(s['current_projection']['plan_status'],'invalidated')
        self.assertEqual(self.c.execute('select quantity from commercial_stock').fetchone(),(8,))
        self.c.rollback()
        self.assertEqual(digest(self.c),before)

    def test_rejects_invalid_plan_and_missing_evidence(self):
        for mutation in ('plan','expand','identity','duration','receipt'):
            with self.subTest(mutation=mutation):
                self.steps=['observe']; self.expanded={'elapsed':2,'trajectory':[]}
                self.c.execute('begin immediate')
                if mutation=='plan': self.steps=['travel']
                if mutation=='expand': self.expanded=None
                if mutation=='identity':
                    self.payload['current_projection']['witness_inference']['identity_verified']=True
                    self.c.execute('update integration_checkpoint set payload=?',(json.dumps(self.payload),))
                    self.payload['current_projection']['witness_inference']['identity_verified']=False
                if mutation=='duration': self.expanded['elapsed']=0
                if mutation=='receipt': self.c.execute("insert into integration_receipts values('investigate:142:14690',306,'observe')")
                with self.assertRaises((AssertionError,ValueError,sqlite3.IntegrityError)):
                    investigation_attempt(self.c,*self.args())
                self.c.rollback()
                self.assertEqual(self.c.execute('select tick from explore_clock').fetchone(),(14690,))
                self.assertEqual(self.c.execute('select count(*) from integration_receipts').fetchone(),(0,))

# Investigation recovery profiles
ROOT=Path(__file__).resolve().parents[1]/'tests/scenarios'
VAL=N(POSITIVE='positive',NEGATIVE='negative')

class Memory:
    def __init__(self):
        self.links={'lead:198':.8,'lead:199':.2}
    def get_links_for_event(self,k):
        return [N(predicted_value=self.links[k])] if k in self.links else []
    def observe(self,**kw):
        self.links[kw['event_signature']]=.9 if kw['outcome_valence']=='positive' else .1
        return N(predicted_value=self.links[kw['event_signature']])
    def save(self,path,overwrite):Path(path).write_text(json.dumps(self.links))
    def load(self,path,apply_decay):assert not apply_decay;self.links=json.loads(Path(path).read_text())

class SearchRumor:
    def __init__(self,content,source,pos,confidence_level):
        self.content=content;self.source=source;self.confidence_level=confidence_level
    def spread(self,source,target,mutation_chance):
        assert source==self.source and target=='142' and mutation_chance==0
        return self
    def decay(self,n):self.confidence_level-=n*.1

def perceive(mem,key,name,where,*args):
    mem[key]={'where':where,'name':name}
    return 'perceived'

def score(ch,w,a):
    return dict(score=ch['activity_preferences'][a['action_type']])

class InvestigationProfiles(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close)
        self.c.executescript("""
        create table actors(id primary key,current_location_id);
        insert into actors values(142,12),(645,5),(198,12),(199,12),(99,12);
        create table locations(id primary key,name);insert into locations values(12,'Home'),(5,'Isles'),(51,'Elsewhere');
        create table calendar(day);insert into calendar values(250);
        create table travel(actor,location);
        create table events(id integer primary key,day,kind,title,data,actor);
        create table relationships(actor_a_id,actor_b_id,stance,trust);insert into relationships values(142,199,0,0);
        create table health_conditions(id,actor_id,onset_day,severity);insert into health_conditions values(77,645,230,20);
        create table claims(id integer primary key,key,text);
        create table testimony(id integer primary key,claim,kind,summary,reliability,source);
        """)
        self.stance='accepts'
        def start(c,kind,actor,lead,metadata):
            assert kind=='actor';c.execute('insert into travel values(?,?)',(actor,lead));return lead
        def advance(c,n):
            c.execute('update calendar set day=day+?',(n,))
            c.execute('update actors set current_location_id=(select location from travel where actor=actors.id) where id in(select actor from travel)')
            c.execute('delete from travel')
        def log(c,event):
            d,k,title,data,actor=event
            return c.execute('insert into events(day,kind,title,data,actor) values(?,?,?,?,?)',(d,k,title,data,actor)).lastrowid
        def event(d,k,title,data,source_actor_id,visibility):
            assert visibility=='private';return d,k,title,data,source_actor_id
        self.sim=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],advance_connection=advance,log_event=log,SimEvent=event)
        self.eco=N(start_travel=start)
        def claim(c,key,text):return c.execute('insert into claims(key,text) values(?,?)',(key,text)).lastrowid
        def evidence(c,cid,*,evidence_kind,summary,reliability,source_actor_id=None):
            return c.execute('insert into testimony(claim,kind,summary,reliability,source) values(?,?,?,?,?)',(cid,evidence_kind,summary,reliability,source_actor_id)).lastrowid
        self.belief=N(ensure_claim=claim,add_claim_evidence=evidence,observe_claim=lambda *a:N(as_dict=lambda:{'stance':self.stance}))
        def effect(c,a,b,day,**kw):
            self.assertEqual((a,b),(142,199))
            self.assertEqual(kw['source_kind'],'mediation')
            c.execute('update relationships set stance=stance+?,trust=trust+? where actor_a_id=? and actor_b_id=?',(kw['stance_delta'],kw['trust_delta'],a,b))
        self.rel=N(record_relationship_effect=effect)

    def test_search_only_uses_local_presence_and_authored_leads(self):
        c=self.c
        for branch,stance,found,plan in [('accurate','accepts',True,5),('misleading','accepts',False,51),('none','accepts',False,None),('accurate','rejects',False,None)]:
            with self.subTest(branch=branch,stance=stance):
                self.stance=stance;c.execute('begin immediate')
                statements=[];c.set_trace_callback(statements.append)
                try:
                    r=search_lead(c,branch,{'645':{'where':'12'}},self.sim,self.eco,self.belief,SearchRumor,perceive)
                    reads=[q.lower() for q in statements if 'select' in q.lower() and 'id=645' in q]
                    self.assertTrue(reads)
                    self.assertTrue(all('select 1 from actors' in q and 'current_location_id=' in q for q in reads),reads)
                    self.assertEqual(r['plan'],plan);self.assertEqual(r['found'],found)
                    self.assertEqual(r['trace'][-1]['day'],269)
                    self.assertEqual(r['memory']['645']['where'],'5' if found else '12')
                    self.assertEqual(c.execute('select count(*) from testimony').fetchone()[0],int(branch!='none'))
                finally:
                    c.set_trace_callback(None)
                    c.rollback()
        c.execute('update actors set current_location_id=12 where id=645')
        r=search_lead(c,'accurate',{'645':{'where':'12'}},self.sim,self.eco,self.belief,SearchRumor,perceive)
        self.assertTrue(r['found']);self.assertIsNone(r['plan']);self.assertEqual(len(r['trace']),2)

    def test_dispute_returns_then_updates_only_on_resolution(self):
        c=self.c
        for skill,full in [(1,False),(4,True)]:
            c.execute('begin immediate');c.execute('update actors set current_location_id=51 where id=142')
            n=Memory()
            r=confront(c,skill,n,self.sim,self.eco,self.rel,lambda x:{'resolution':['full_success' if full else 'partial','x']},VAL)
            self.assertEqual(r['relationship'],[8,5] if full else [-8,-5])
            self.assertEqual(r['expectation'],.9 if full else .1)
            r2=dispute_followup(c,n,self.sim,score)
            self.assertEqual(r2['choice'],'reconcile' if full else 'family')
            self.assertEqual(r2['day'],251)
            self.assertEqual(r2['values']['lead:199'],.2)
            c.rollback()

    def test_checkpoint_search_and_reload_strict_evidence(self):
        with TemporaryDirectory() as tmp:
            c=self.c;p=Path(tmp);n=Memory()
            def infer(w,actor,tick):
                self.assertEqual(tick,1)
                self.assertEqual(w.player_known_facts,{'record','presence'})
                self.assertEqual(set(w.facts),{'record','presence','confirmed'})
                self.assertEqual(w.inference_rules['verify'].conclusion,'confirmed')
                return [N(fact_id='confirmed')]
            args=(self.sim,self.eco,self.belief,SearchRumor,perceive,score,VAL,lambda:N(player_id='p'),N,N,N(infer_events=infer),p/'memory.json')
            with c:
                c.execute('begin immediate')
                start=unified_search(c,n,{'645':{'where':'12'}},*args)
            r=reload_unified_search(c,start,self.sim,Memory,p/'restored.json')
            self.assertEqual((r['start'],r['end']),(250,251))
            s=r['checkpoint'];self.assertEqual(s['source'],198)
            self.assertEqual(s['memory']['645']['where'],'5')
            self.assertEqual(s['inferred'],['confirmed'])
            self.assertEqual([x['kind'] for x in s['trace']],['source_selection','lead_received','search_result','medical_inference'])
            self.assertEqual(p.joinpath('memory.json').read_bytes(),p.joinpath('restored.json').read_bytes())
            self.assertEqual(c.execute("select text from claims where key='injury:645:documented'").fetchone()[0],'Injury documented; responsibility unresolved')
            c.execute("update explore_memory set sha256='bad' where actor=142")
            with self.assertRaises(AssertionError):reload_unified_search(c,start,self.sim,Memory,p/'restored.json')

    def test_checkpoint_rejects_false_lead_and_rolls_back(self):
        with TemporaryDirectory() as tmp:
            n=Memory();n.links={'lead:198':.2,'lead:199':.8}
            c=self.c;before=digest(c)
            with self.assertRaises(AssertionError),c:
                c.execute('begin immediate')
                unified_search(c,n,{'645':{'where':'12'}},self.sim,self.eco,self.belief,SearchRumor,perceive,score,VAL,
                    lambda:self.fail('no medical inference before encounter'),N,N,None,Path(tmp)/'memory.json')
            self.assertEqual(digest(c),before)

class AtomicProfiles(unittest.TestCase):
    def test_actor_state_process_crashes_and_duplicate(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'source.db'
            with sqlite3.connect(source) as c:
                c.executescript('''
                create table actors(id integer primary key,current_location_id);insert into actors values(142,5);
                create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,14112);
                create table explore_minds(actor integer primary key,payload text not null);insert into explore_minds values(142,'{"needs":{"hunger":50}}');
                create table explore_memory(actor integer primary key,memory blob not null,sha256 text not null);
                ''')
                from rpg_world.runtime import SCHEMA
                c.executescript(SCHEMA)
                persist_memory(c,142,b'{}')
            original=source.read_bytes()
            dest=p/'out'
            r=subprocess.run([*scenario_command('verify_recovery'),'actor-atomic','--base',str(source),'--output',str(dest)],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            d=json.loads((dest/'results.json').read_text())
            self.assertEqual([x['exit'] for x in d['cases'][:3]],[71,72,0])
            self.assertEqual(d['cases'][0]['state'],d['baseline'])
            self.assertEqual(d['cases'][1]['state'],d['baseline'])
            self.assertEqual(d['cases'][2]['state'],d['cases'][3]['state'])
            with sqlite3.connect(dest/'world.db') as c:
                self.assertEqual(json.loads(actor_memory_record(c,142)[0]),{'meal:142':'prepared'})
                self.assertEqual(json.loads(c.execute('select payload from explore_minds').fetchone()[0])['needs']['hunger'],49)
            self.assertEqual(source.read_bytes(),original)

    def test_native_trade_real_process_crashes_with_synthetic_upstream(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'source.db'
            with sqlite3.connect(source) as c:
                c.executescript("""
                create table actors(id integer primary key,current_location_id);insert into actors values(142,5),(645,5);
                create table calendar(day);insert into calendar values(294);
                create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,14112);
                create table explore_memory(actor integer primary key,memory blob not null,sha256 text not null);
                create table market_goods(id integer primary key);insert into market_goods values(2);
                create table civilian_enterprises(id integer primary key,cash,owner_actor_id references actors(id),location_id);
                create table commercial_stock(id integer primary key,enterprise_id references civilian_enterprises(id),good_id references market_goods(id),quantity);
                create table merchant_trade_offers(id integer primary key,seller_enterprise_id references civilian_enterprises(id),stock_id references commercial_stock(id),quantity,unit_price);
                create table merchant_trade_contracts(id integer primary key,offer_id references merchant_trade_offers(id),buyer references civilian_enterprises(id),quantity,status);
                """)
                from rpg_world.runtime import SCHEMA
                c.executescript(SCHEMA)
                persist_memory(c,142,b'{}')
            original=source.read_bytes();up=p/'up'
            for name in ('engine','maxim','maxim/decisions'):
                x=up/name;x.mkdir(parents=True,exist_ok=True);(x/'__init__.py').touch()
            (up/'engine/db.py').write_text('import sqlite3,os\ndef connect():\n c=sqlite3.connect(os.environ["CAERNESS_DB_PATH"]);c.execute("pragma foreign_keys=on");return c\n')
            (up/'engine/simulation.py').write_text('def current_day(c):return c.execute("select day from calendar").fetchone()[0]\n')
            (up/'engine/civilian.py').write_text('def create_enterprise(c,*a,**kw):return c.execute("insert into civilian_enterprises(cash,owner_actor_id,location_id) values(?,?,?)",(kw["cash"],kw["owner_actor_id"],kw["location_id"])).lastrowid\n')
            (up/'engine/agriculture.py').write_text('def _stock_upsert(c,seller,loc,good,qty,day):return c.execute("insert into commercial_stock(enterprise_id,good_id,quantity) values(?,?,?)",(seller,good,qty)).lastrowid\n')
            (up/'engine/merchant.py').write_text("""
def create_trade_offer(c,seller,stock,qty,price):
 return c.execute('insert into merchant_trade_offers(seller_enterprise_id,stock_id,quantity,unit_price) values(?,?,?,?)',(seller,stock,qty,price)).lastrowid
def create_trade_contract(c,buyer,offer,qty):
 return c.execute('insert into merchant_trade_contracts(offer_id,buyer,quantity,status) values(?,?,?,?)',(offer,buyer,qty,'pending')).lastrowid
def dispatch_trade_contract(c,cid):
 offer,buyer,qty=c.execute('select offer_id,buyer,quantity from merchant_trade_contracts where id=?',(cid,)).fetchone()
 seller,stock,price=c.execute('select seller_enterprise_id,stock_id,unit_price from merchant_trade_offers where id=?',(offer,)).fetchone()
 c.execute('update civilian_enterprises set cash=cash+? where id=?',(qty*price,seller))
 c.execute('update civilian_enterprises set cash=cash-? where id=?',(qty*price,buyer))
 c.execute('update commercial_stock set quantity=quantity-? where id=?',(qty,stock))
 c.execute('insert into commercial_stock(enterprise_id,good_id,quantity) values(?,2,?)',(buyer,qty))
 c.execute("update merchant_trade_contracts set status='fulfilled' where id=?",(cid,))
""")
            (up/'maxim/decisions/nac.py').write_text("""
import json
from pathlib import Path
from types import SimpleNamespace as N
Valence=N(POSITIVE='positive')
class NAc:
 def load(self,p,apply_decay):self.m=json.loads(Path(p).read_text())
 def observe(self,**kw):
  assert kw['event_signature']=='purchase:1' and kw['event_type']=='trade' and kw['outcome_signature']=='fulfilled'
  import time
  assert time.time()==294*86400
  self.m[kw['event_signature']]=.57
  return N(predicted_value=.57)
 def save(self,p,overwrite):Path(p).write_text(json.dumps(self.m))
 def get_links_for_event(self,k):return [N(predicted_value=self.m[k])]
""")
            dest=p/'out'
            r=subprocess.run([*scenario_command('verify_recovery'),'native-atomic','--source',str(up),'--base',str(source),'--output',str(dest)],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            d=json.loads((dest/'results.json').read_text())
            self.assertEqual([x['exit'] for x in d['cases'][:3]],[71,72,0])
            self.assertEqual(d['cases'][0]['state'],d['baseline'])
            self.assertEqual(d['cases'][1]['state'],d['baseline'])
            self.assertEqual(d['cases'][2]['state']['cash'],[4,12])
            self.assertEqual(d['cases'][2]['state']['stock'],[18,2])
            self.assertEqual(d['cases'][2]['state'],d['cases'][3]['state'])
            self.assertTrue(d['reload'])
            with sqlite3.connect(dest/'world.db') as c:
                self.assertEqual(c.execute('select actor,tick_before from sched_actions').fetchall(),[(142,14112)])
                self.assertEqual(c.execute('select status from merchant_trade_contracts').fetchall(),[('fulfilled',)])
                self.assertEqual(c.execute('select actor,signature,prediction,memory_hash from sched_learning').fetchall(),
                                 [(142,'purchase:1',.57,actor_memory_record(c,142)[1])])
                self.assertEqual(json.loads(actor_memory_record(c,142)[0]),{'purchase:1':.57})
                self.assertFalse(c.execute("select name from sqlite_master where name like 'integration_%'").fetchall())
            self.assertEqual(source.read_bytes(),original)

# Map witness registry profiles
ROOT=Path(__file__).resolve().parents[1]/'tests/scenarios'
class Rumor:
    def __init__(self,content,sender,xy,rumor_id,confidence_level,timestamp_created):
        self.content=content;self.sender=sender;self.xy=xy;self.id=rumor_id;self.confidence_level=confidence_level
        self.timestamp_created=timestamp_created
    def spread(self,sender,recipient,mutation_chance):
        assert sender==self.sender and mutation_chance==0
        return N(content=self.content,confidence_level=.8,heard_by={sender,recipient},spread_count=1,id=uuid.uuid4())

def maps_fixture(c):
    c.executescript("""
    create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,15042);
    create table actors(id integer primary key,current_location_id);insert into actors values(142,5),(645,5),(140,5);
    create table integration_interior_maps(id text primary key,actor,payload);
    create table integration_object_knowledge(actor_id,object_id);insert into integration_object_knowledge values(142,'chair');
    create table claims(id integer primary key,key unique,content);
    create table evidence(id integer primary key,claim,kind,summary,reliability,source);
    create table actor_beliefs(actor_id,claim_id,stance,confidence,primary key(actor_id,claim_id));
    create table explore_minds(actor integer primary key,payload text not null);
    """)
    for i,xy in [('a',[3,4]),('b',[99,98])]:
        c.execute('insert into integration_interior_maps values(?,142,?)',(i,json.dumps(dict(room='134:'+str(1 if i=='a' else 2),recorded=xy))))
    c.execute('insert into explore_minds values(645,?)',('{}',))
    c.commit()

def belief_api():
    def ensure(c,key,content):
        old=c.execute('select id from claims where key=?',(key,)).fetchone()
        if old:return old[0]
        cid=908+c.execute('select count(*) from claims').fetchone()[0]
        c.execute('insert into claims values(?,?,?)',(cid,key,content));return cid
    def add(c,cid,*,evidence_kind,summary,reliability,source_actor_id):
        return c.execute('insert into evidence(claim,kind,summary,reliability,source) values(?,?,?,?,?)',
                          (cid,evidence_kind,summary,reliability,source_actor_id)).lastrowid
    def observe(c,actor,cid,eid):
        c.execute("insert into actor_beliefs values(?,?,'accepts',.8)",(actor,cid))
        return N(as_dict=lambda:{'stance':'accepts','confidence':.8})
    return N(ensure_claim=ensure,add_claim_evidence=add,observe_claim=observe)

def objective_api():
    def infer(w,actor,tick):
        assert tick==15042 and w.player_known_facts=={'report','secondhand'}
        assert w.inference_rules['verify'].premises=={'report','secondhand'}
        return [N(fact_id='verify')]
    return N(build_demo_world=lambda:N(player_id='p'),Fact=N,FactInferenceRule=N,MysteryGraph=N(infer_events=infer))

class MapChain(unittest.TestCase):
    def setUp(self):
        self.addCleanup(random.setstate,random.getstate())
        self.ns={'get_map_value':lambda obj,skill:skill,'create_map':lambda obj,room,creator,cartography_lvl:
                 N(id=uuid.uuid4().hex,gx=room.gx,gy=room.gy,value=obj.get_map_value(cartography_lvl))}

    def test_reports_received_objectives_and_decision_share_state(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);f=p/'world.db'
            with sqlite3.connect(f) as c:maps_fixture(c)
            reports=run_reports(f,belief_api(),Rumor)
            self.assertEqual(len(reports),2)
            self.assertTrue(all(not x['direct_observation'] and x['confidence']==.8 for x in reports))
            self.assertEqual(reports[0]['id'],sha('a:142:645')[:32])
            with sqlite3.connect(f) as c:
                c.execute('create table integration_received_maps(id text primary key,actor,report,payload)')
                received=apply_received(c,self.ns)
                self.assertEqual(len(received),2)
                self.assertEqual({tuple(json.loads(x[3])['recorded']) for x in received},{(3,4),(99,98)})
                self.assertTrue(all(not json.loads(x[3])['direct_observation'] for x in received))
                c.execute(SCHEMAS['objectives'])
                objectives=apply_map_objectives(c,objective_api())
                self.assertEqual(len(objectives),2)
                self.assertTrue(all(json.loads(x[2])['status']=='pending' for x in objectives))
                score=lambda ch,w,a:dict(score=100 if a['action_type']=='train' else 0)
                d=derive_decision(c,score)
                self.assertIn(d['selected'],{x[0] for x in objectives})
                self.assertFalse(c.execute('select * from integration_object_knowledge where actor_id=645').fetchall())
                c.commit();before=digest(c)
                self.assertEqual(apply_reports(c,belief_api(),Rumor),reports)
                self.assertEqual(apply_map_objectives(c,objective_api()),objectives)
                self.assertEqual(digest(c),before);c.commit()
                c.execute('begin immediate')
                c.execute("update actor_beliefs set stance='rejects' where claim_id=908")
                self.assertEqual(len(derive_map_objectives(c,objective_api())),1)
                self.assertEqual(len(derive_decision(c,score)['scores']),4)
                c.rollback();self.assertEqual(digest(c),before)

    def test_report_requires_colocation_and_objectives_require_indirect_knowledge(self):
        with sqlite3.connect(':memory:') as c:
            maps_fixture(c)
            c.execute('create table integration_map_reports(id text primary key,map_id,sender,recipient,payload)')
            c.execute('update actors set current_location_id=12 where id=645')
            with self.assertRaises(AssertionError):apply_reports(c,belief_api(),Rumor)
            c.execute('update actors set current_location_id=null where id in (142,645)')
            with self.assertRaises(AssertionError):apply_reports(c,belief_api(),Rumor)
            c.execute('update actors set current_location_id=5 where id in (142,645)')
            apply_reports(c,belief_api(),Rumor)
            c.execute('create table integration_received_maps(id text primary key,actor,report,payload)')
            apply_received(c,self.ns)
            c.execute("insert into integration_object_knowledge values(645,'chair')")
            with self.assertRaisesRegex(ValueError,'room-specific reconciliation'):derive_map_objectives(c,objective_api())

    def test_reports_actual_fresh_process_and_restore(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'source.db'
            with sqlite3.connect(source) as c:maps_fixture(c)
            original=source.read_bytes()
            (p/'engine').mkdir();(p/'engine/__init__.py').touch()
            import inspect
            (p/'rumor_engine.py').write_text('import uuid\nfrom types import SimpleNamespace as N\n'+inspect.getsource(Rumor))
            (p/'engine/belief.py').write_text('from types import SimpleNamespace as N\n'+inspect.getsource(belief_api)+
                '\n_api=belief_api()\nensure_claim=_api.ensure_claim\nadd_claim_evidence=_api.add_claim_evidence\nobserve_claim=_api.observe_claim\n')
            marker=p/'restore';worker=p/'restore.py'
            worker.write_text('from pathlib import Path\nPath('+repr(str(marker))+').write_text("restored")\n')
            dest=p/'out'
            r=subprocess.run([*scenario_command('cartography'),'reports','--database',str(source),
                 '--caerness-source',str(p),'--rumor-source',str(p),'--output',str(dest),'--restore-worker',str(worker)],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertIn('fresh process duplicate unchanged',r.stdout)
            self.assertEqual(marker.read_text(),'restored');self.assertEqual(original,source.read_bytes())
            with sqlite3.connect(dest/'world.db') as c:
                self.assertEqual(c.execute('select count(*) from integration_map_reports').fetchone()[0],2)
                self.assertEqual(c.execute('select count(*) from claims').fetchone()[0],2)
                self.assertEqual(c.execute('select count(*) from evidence').fetchone()[0],2)

    def test_objective_actual_fresh_process_and_restore(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);src=p/'source.db';dest=p/'out.db'
            with sqlite3.connect(src) as c:
                maps_fixture(c)
                c.execute('create table integration_received_maps(id text primary key,actor,report,payload)')
                for cid in (908,909):
                    c.execute('insert into integration_received_maps values(?,645,?,?)',(str(cid),str(cid),json.dumps(dict(claim=cid,room='134:1',recorded=[1,2]))))
                    c.execute("insert into actor_beliefs values(645,?,'accepts',.8)",(cid,))
            original=src.read_bytes()
            for name in ('emergent_rpg','emergent_rpg/world','emergent_rpg/domain','emergent_rpg/engine'):
                d=p/name;d.mkdir(parents=True,exist_ok=True);(d/'__init__.py').touch()
            (p/'emergent_rpg/world/demo.py').write_text('from types import SimpleNamespace as N\ndef build_demo_world():return N(player_id="p")\n')
            (p/'emergent_rpg/domain/models.py').write_text('from types import SimpleNamespace as N\nFact=N\nFactInferenceRule=N\n')
            (p/'emergent_rpg/engine/mystery.py').write_text('from types import SimpleNamespace as N\nclass MysteryGraph:\n @staticmethod\n def infer_events(w,a,t):assert w.player_known_facts=={"report","secondhand"};return [N(fact_id="verify")]\n')
            marker=p/'restore';worker=p/'restore.py'
            worker.write_text('from pathlib import Path\nPath('+repr(str(marker))+').write_text("restored")\n')
            result=subprocess.run([*scenario_command('objective_knowledge'),'objectives',str(src),str(dest),'--engine-src',str(p),'--restore',str(worker)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(marker.read_text(),'restored');self.assertEqual(src.read_bytes(),original)
            with sqlite3.connect(dest) as c:self.assertEqual(c.execute('select count(*) from integration_map_objectives').fetchone()[0],2)


def witness_fixture(c):
    c.executescript("""
    create table integration_checkpoint(payload text not null);
    create table actors(id primary key,name,current_location_id);insert into actors values(142,'Aven',5),(645,'Sable',5);
    create table civilian_enterprises(id primary key,cash,owner_actor_id,location_id);insert into civilian_enterprises values(113,16,645,5),(114,8,142,5);
    create table commercial_stock(enterprise_id,good_id,quantity);insert into commercial_stock values(113,2,9),(114,2,2);
    create table locations(id primary key,name);insert into locations values(5,'Isles'),(12,'Village');
    """)
    payload={'current_projection':{'investigation':{'645':{'where':'5','seen_day':139}}}}
    c.execute('insert into integration_checkpoint values(?)',(json.dumps(payload),));c.commit()

class NativeWitness(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close);witness_fixture(self.c)

    def test_current_native_stock_facts_refresh_after_change(self):
        from rpg_world.economy import procurement_balances
        c=self.c
        self.assertEqual(procurement_balances(c,[113,114]),
                         {'113':{'coin':16,'food':9},'114':{'coin':8,'food':2}})
        c.execute('update commercial_stock set quantity=100 where enterprise_id=113')
        self.assertEqual(procurement_balances(c,[113])['113']['food'],100)
        c.rollback()
        self.assertEqual(procurement_balances(c,[113])['113']['food'],9)

    def test_remote_perception_preserves_previous_knowledge(self):
        c=self.c
        memory={'645':{'where':'5','seen_day':139}}
        prior=deepcopy(memory)
        c.execute('update actors set current_location_id=12 where id=645');c.commit()
        before=digest(c)
        options=dict(label='Sable',attitude='unknown',evidence='co-location',tick=14689,day=306)
        self.assertIsNone(environment.note_local_actor(c,lambda *a:self.fail('remote perception'),memory,142,645,**options))
        self.assertEqual(memory,prior)
        self.assertEqual(digest(c),before)
        c.execute('update actors set current_location_id=12 where id=142')
        def perceive(mem,key,label,location,location_name,attitude,evidence,tick,day):
            mem[key]={'where':location,'seen_day':day}
            return mem[key]
        self.assertEqual(environment.note_local_actor(c,perceive,memory,142,645,**options),
                         {'where':'12','seen_day':306})
        self.assertEqual(memory['645'],{'where':'12','seen_day':306})

    def witness_setup(self):
        c=self.c
        c.executescript("""
        create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,14689);
        create table explore_minds(actor integer primary key,payload text not null);
        create table integration_receipts(event_key primary key,day,result);
        """)
        ch=json.dumps({'needs':{'hunger':50}})
        c.execute('insert into explore_minds values(142,?)',(ch,))
        c.commit()
        return c

    def native(self,sim,observer,subject):
        self.assertEqual(sim.seed,1947);self.assertEqual((observer,subject),(142,645))
        self.assertEqual(set(sim.ecs.get('identity')),{142,645});self.assertFalse(sim.ecs.get('coordinates'))
        return dict(suspect_eid=None,identity_confidence=0,description={'shape':'unknown'})

    def test_native_account_and_close_observation_keep_identity_unresolved(self):
        c=self.witness_setup()
        def transmit(account,**kw):
            self.assertEqual(kw,dict(channel='rumor',source_eid=142,confidence=1.,propagation_depth=1))
            return {'transmission':{'carried_quality':.4}}
        with c:c.execute('begin immediate');r=record_native_witness(c,self.native,transmit,'identity')
        self.assertFalse(r['identity_claim_permitted'])
        s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
        # Supply earlier inference, then execute the real existing observation-attempt helper.
        s['current_projection']['witness_inference']=dict(inferred=['followup'],identity_verified=False,claim=908,anonymous_key='unknown:142:14689')
        c.execute('update integration_checkpoint set payload=?',(json.dumps(s),));c.commit()
        with c:
            c.execute('begin immediate')
            result=investigation_attempt(c,lambda:N(choose=lambda *a,**k:{'selected':{'steps':['observe']}}),
                lambda *a:a,lambda *a:(dict(elapsed=2,trajectory=['observe']),None),lambda *a:'init',
                lambda a:a,lambda a:{'condition':{},'preferences':{},'competencies':{'recipes':[]},'routine':{}})
        self.assertEqual(result['end_tick'],14691)
        def drift(ch,h):self.assertEqual(h,1);ch['needs']['hunger']+=2
        def perceive(mem,key,*args):mem[key]=list(args)
        with c:c.execute('begin immediate');r=close_observation(c,self.native,'identity',drift,perceive)
        self.assertEqual(r['needs_after']['hunger'],52);self.assertFalse(r['identity_verified'])
        self.assertEqual(r['anonymous_key'],'unknown:142:14691')
        s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
        self.assertEqual(s['current_projection']['investigation']['645'],{'where':'5','seen_day':139})
        self.assertIn('unknown:142:14691',s['current_projection']['investigation'])
        self.assertEqual(c.execute('select tick from explore_clock').fetchone()[0],14691)
        self.assertEqual(c.execute('select count(*) from integration_receipts').fetchone()[0],3)
        self.assertEqual(c.execute('select quantity from commercial_stock order by enterprise_id').fetchall(),[(9,),(2,)])

    def test_wrong_identity_or_location_rejected(self):
        c=self.witness_setup();before=digest(c)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');c.execute('update actors set current_location_id=12 where id=645')
            record_native_witness(c,self.native,lambda *a,**k:{},'identity')
        self.assertEqual(digest(c),before)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate')
            record_native_witness(c,lambda *a:{'suspect_eid':645,'identity_confidence':1},lambda *a,**k:{},'identity')
        self.assertEqual(digest(c),before)

# Objective knowledge
class ObjectiveKnowledgeTests(unittest.TestCase):
    def test_decision(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table explore_minds(actor integer primary key,payload text not null);create table explore_clock(id integer primary key check(id=1),tick integer not null);create table integration_map_objectives(actor,map_id,payload);create table actor_beliefs(actor_id,claim_id,stance);')
            c.execute('insert into explore_minds values(1,?)',('{}',));c.execute('insert into explore_clock values(1,96)');c.execute('insert into integration_map_objectives values(1,?,?)',('map',json.dumps(dict(claim=3,status='pending'))));c.execute("insert into actor_beliefs values(1,3,'accepts')")
            score=lambda ch,w,a:{'score':int(a['name']=='map')}
            self.assertEqual(derive_decision(c,score,actor=1)['selected'],'map');c.execute("update actor_beliefs set stance='rejects'");self.assertNotIn('map',derive_decision(c,score,actor=1)['scores'])
    def test_knowledge(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table integration_checkpoint(payload text not null);create table integration_receipts(event_key,day,result);create table locations(id integer primary key,notes);create table integration_rooms(site_id,room_id,geometry,layout_hash);create table integration_objects(site_id,object_id,room_id,kind,layout_hash);')
            c.execute('insert into integration_checkpoint values(?)',(json.dumps(dict(access_roundtrip=dict(actor=142,tick_before=1,tick_after=2,site=1,path=[[0,0]],return_path=[]))),));c.execute("insert into integration_receipts values('access-roundtrip:1',0,'exploration')");c.execute("insert into locations values(1,'layout')")
            for room,x in [('a',0),('b',2)]:
                c.execute('insert into integration_rooms values(1,?,?,?)',(room,json.dumps(dict(x=x,y=0,w=1,h=1)),sha('layout')));c.execute('insert into integration_objects values(1,?,?,?,?)',(room,room,'item',sha('layout')))
            rows,visited,total=derive_knowledge(c,lambda ids,room,locs,table:([i for i in ids if locs[i]==room],[]));self.assertEqual([r[1] for r in rows],['a']);self.assertEqual(total,2)
            c.execute("update integration_objects set layout_hash='bad'");self.assertRaises(AssertionError,derive_knowledge,c,lambda *a:None)

# Recognized witness profiles
REPOSITORY_ROOT=Path(__file__).resolve().parents[1]

IDENTITY_WORKER="""
from copy import deepcopy
def transmitted_subject_account(account, *,channel,source_eid,confidence,propagation_depth,corruption_kind):
    assert (channel,source_eid,confidence)==('rumor',99,.9)
    assert corruption_kind==('actor_blur' if propagation_depth==4 else '')
    out=deepcopy(account)
    out['identity_confidence']=.9-propagation_depth*.15 if propagation_depth<4 else 0
    if propagation_depth==4:out['suspect_eid']=None
    out['transmission']={'depth':propagation_depth}
    return out
def description_match_score(a,b):
    assert a['hair']['style']=='braid' and b['hair']=={'color':'red'}
    return .25
def subject_account_conflict_read(a,b):
    return {'conflicting':a['suspect_eid']!=b['suspect_eid']}
"""

BELIEF_WORKER="""
import json
from types import SimpleNamespace
def ensure_claim(c,key,text):
    c.execute('insert or ignore into claims(key,text) values(?,?)',(key,text))
    return c.execute('select id from claims where key=?',(key,)).fetchone()[0]
def add_claim_evidence(c,cid,*,evidence_kind,summary,reliability,source_actor_id=None,polarity='supports',metadata=None):
    return c.execute('insert into evidence(claim,kind,summary,reliability,source,polarity,metadata) values(?,?,?,?,?,?,?)',
        (cid,evidence_kind,summary,reliability,source_actor_id,polarity,json.dumps(metadata))).lastrowid
def observe_claim(c,actor,cid,e):
    polarity,reliability=c.execute('select polarity,reliability from evidence where id=?',(e,)).fetchone()
    c.execute('insert into observations values(?,?,?)',(actor,cid,e))
    rows=actor_belief_envelope(c,actor,limit=1000)
    value=next(r for r in rows if r['claim_id']==cid)
    return SimpleNamespace(as_dict=lambda:value)
def actor_belief_envelope(c,actor,limit):
    ids=[r[0] for r in c.execute('select distinct claim from observations where actor=? order by claim limit ?',(actor,limit))]
    out=[]
    for cid in ids:
        es=c.execute('select polarity,reliability from evidence join observations on evidence.id=observations.evidence where actor=? and observations.claim=?',(actor,cid)).fetchall()
        strength=sum(r if p=='supports' else -r for p,r in es)
        out.append(dict(claim_id=cid,stance='accepts' if strength>0 else 'rejects' if strength<0 else 'uncertain',confidence=abs(strength)))
    return out
"""

SIM_WORKER="""
from collections import namedtuple
SimEvent=namedtuple('SimEvent','day kind title data source_actor_id visibility')
def current_day(c):return c.execute('select day from calendar').fetchone()[0]
def log_event(c,e):return c.execute('insert into events(day,kind,title,data,actor,visibility) values(?,?,?,?,?,?)',e).lastrowid
"""

MYSTERY_WORKER="""
from types import SimpleNamespace
class MysteryGraph:
    @staticmethod
    def infer_events(state,actor,tick):
        assert actor=='player' and tick==1
        assert set(state.facts)=={'allegation','record','confirmed'}
        assert state.inference_rules['verify'].premises=={'allegation','record'}
        return [SimpleNamespace(fact_id=rule.conclusion) for rule in state.inference_rules.values() if rule.premises<=state.player_known_facts]
"""


def namespace(source):
    ns={};exec(source,ns);return N(**{k:v for k,v in ns.items() if not k.startswith('__')})


def fixture(c):
    c.executescript("""
        create table actors(id integer primary key,name text);
        insert into actors values(99,'Source'),(140,'Teren'),(142,'Aven'),(143,'R1'),(144,'R2'),(145,'R3'),(146,'R4'),(147,'Conflicting'),(645,'Sable');
        create table calendar(day integer);insert into calendar values(230);
        create table health_conditions(id integer primary key,actor_id integer references actors(id),label text,onset_day integer,severity real);
        insert into health_conditions values(77,645,'Injury',222,20);
        create table claims(id integer primary key,key text unique,text text);
        create table evidence(id integer primary key,claim integer references claims(id),kind text,summary text,reliability real,source integer references actors(id),polarity text,metadata text);
        create table observations(actor integer references actors(id),claim integer references claims(id),evidence integer references evidence(id));
        create table events(id integer primary key,day integer,kind text,title text,data text,actor integer references actors(id),visibility text);
    """)


def evidence():
    ident=namespace(IDENTITY_WORKER)
    return recognized_accounts(ident.transmitted_subject_account,ident.description_match_score,ident.subject_account_conflict_read)


def write(root,name,body):
    p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body)


class RecognizedWitnessTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close)
        self.c.execute('pragma foreign_keys=on');fixture(self.c)
        self.belief=namespace(BELIEF_WORKER)
        self.sim=namespace(SIM_WORKER)
        self.mystery=namespace(MYSTERY_WORKER).MysteryGraph
        self.world=lambda:N(player_id='player')

    def test_native_worker_fixture_and_exact_arguments(self):
        physical=evidence()
        self.assertEqual(physical['conflict'],{'conflicting':True})
        self.assertEqual(physical['similarity'],.25)
        self.assertEqual([r['transmission']['depth'] for r in physical['reports']],[1,2,3,4])
        self.assertEqual([r['suspect_eid'] for r in physical['reports']],[140,140,140,None])
        self.assertEqual(physical['original']['description']['worn_items'][0]['item_id'],'secret-1')
        with tempfile.TemporaryDirectory() as d:
            path=Path(d);write(path,'game/__init__.py','');write(path,'game/identity_evidence.py',IDENTITY_WORKER)
            cmd=[*scenario_command("witness_inference"),'--profile','evidence-worker','--source',d]
            self.assertEqual(json.loads(subprocess.check_output(cmd)),physical)

    def test_witness_chain_no_anonymous_claim_and_conflict_metadata(self):
        physical=evidence();r=witness_chain(self.c,physical,self.belief)
        self.assertEqual(list(r['beliefs']),list(map(str,(99,143,144,145,146,147))))
        self.assertEqual([r['beliefs'][str(a)][0]['confidence'] for a in (143,144,145)],
                         [x['identity_confidence'] for x in physical['reports'][:3]])
        self.assertEqual(r['beliefs']['146'],[])
        self.assertEqual(r['beliefs']['147'][0]['stance'],'uncertain')
        contradictory=self.c.execute("select metadata from evidence where polarity='contradicts'").fetchone()[0]
        self.assertEqual(json.loads(contradictory),physical['conflicting'])
        self.assertEqual(self.c.execute('select count(*) from evidence').fetchone()[0],6)

    def test_false_attribution_and_zero_confidence_roll_back(self):
        original=digest(self.c)
        for mutation in [lambda p:p['reports'][1].update(suspect_eid=142),
                         lambda p:p['reports'][1].update(identity_confidence=0),
                         lambda p:p['reports'].pop()]:
            physical=evidence();mutation(physical)
            with self.assertRaises(AssertionError),self.c:
                self.c.execute('begin immediate');witness_chain(self.c,physical,self.belief)
            self.assertEqual(digest(self.c),original)

    def test_record_documents_only_injury(self):
        physical=evidence()
        for branch in ('testimony_only','medical_record'):
            self.c.execute('begin immediate')
            r=injury_mystery(self.c,branch,physical,self.sim,self.belief,self.world,N,N,self.mystery)
            expect=['confirmed'] if branch=='medical_record' else []
            self.assertEqual(r['inferred'],expect)
            self.assertEqual(r['day'],230)
            self.assertEqual(r['injury'],[77,'Injury',222,20])
            self.assertEqual(r['responsibility']['confidence'],physical['reports'][0]['identity_confidence'])
            kinds=self.c.execute('select claims.key,evidence.kind,evidence.reliability,evidence.metadata from evidence join claims on claims.id=evidence.claim order by evidence.id').fetchall()
            self.assertEqual(kinds[0][:3],('injury:645:140:responsibility','testimony',physical['reports'][0]['identity_confidence']))
            self.assertEqual(json.loads(kinds[0][3]),physical['reports'][0])
            self.assertEqual(len(kinds),1+bool(expect))
            if expect:self.assertEqual(kinds[1][:3],('injury:645:documented','observation',1.0))
            event=self.c.execute('select kind,visibility,data from events').fetchone()
            self.assertEqual(event[:2],('injury_investigation','private'))
            self.assertEqual(json.loads(event[2])['inferred'],expect)
            self.c.rollback()

    def test_invalid_inference_missing_record_or_unknown_subject_rejected(self):
        original=digest(self.c);physical=evidence()
        for branch,fact in [('testimony_only','confirmed'),('medical_record','culprit')]:
            bad=N(infer_events=lambda *args:[N(fact_id=fact)])
            with self.assertRaises(AssertionError),self.c:
                self.c.execute('begin immediate')
                injury_mystery(self.c,branch,physical,self.sim,self.belief,self.world,N,N,bad)
            self.assertEqual(digest(self.c),original)
        for mutate in [lambda:self.c.execute('delete from health_conditions'),
                       lambda:physical['reports'][0].update(suspect_eid=None)]:
            with self.assertRaises(AssertionError),self.c:
                self.c.execute('begin immediate');mutate()
                injury_mystery(self.c,'medical_record',physical,self.sim,self.belief,self.world,N,N,self.mystery)
            self.assertEqual(digest(self.c),original)

    def test_real_profile_processes_and_source_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);caerness=p/'caerness';bakerrrr=p/'bakerrrr';emergent=p/'emergent'
            write(caerness,'engine/__init__.py','')
            write(caerness,'engine/db.py',"""import os,sqlite3
def connect():return sqlite3.connect(os.environ['CAERNESS_DB_PATH'])
""")
            write(caerness,'engine/belief.py',BELIEF_WORKER)
            write(caerness,'engine/simulation.py',SIM_WORKER)
            write(bakerrrr,'game/__init__.py','')
            write(bakerrrr,'game/identity_evidence.py',IDENTITY_WORKER)
            write(bakerrrr,'engine/__init__.py','raise AssertionError("wrong engine selected")')
            write(emergent,'emergent_rpg/world/demo.py','from types import SimpleNamespace as N\ndef build_demo_world():return N(player_id="player")\n')
            write(emergent,'emergent_rpg/domain/models.py','from types import SimpleNamespace as Fact\nFactInferenceRule=Fact\n')
            write(emergent,'emergent_rpg/engine/mystery.py',MYSTERY_WORKER)
            source=p/'source.db'
            with sqlite3.connect(source) as c:fixture(c)
            original=source.read_bytes()
            def run(profile):
                dest=p/profile
                cmd=[*scenario_command("witness_inference"),'--profile',profile,'--source',str(caerness),
                     '--source',str(emergent),'--witness-source',str(bakerrrr),'--database',str(source),'--output',str(dest)]
                r=subprocess.run(cmd,capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertEqual(source.read_bytes(),original)
                return dest,json.loads((dest/'results.json').read_text())
            witness,r=run('witness-chain')
            self.assertEqual(r['beliefs']['146'],[])
            injury,r=run('injury-mystery')
            self.assertEqual(r['testimony_only']['inferred'],[])
            self.assertEqual(r['medical_record']['inferred'],['confirmed'])
            self.assertEqual(r['testimony_only']['responsibility'],r['medical_record']['responsibility'])
            for f,expected in [(witness/'witness.db',6),(injury/'testimony_only.db',1),(injury/'medical_record.db',2)]:
                with sqlite3.connect(f) as c:
                    self.assertEqual(c.execute('select count(*) from evidence').fetchone()[0],expected)
                    self.assertEqual(c.execute('pragma integrity_check').fetchone()[0],'ok')
                    self.assertEqual(c.execute('select day from calendar').fetchone()[0],230)

# Witness revisit
class RevisitTest(unittest.TestCase):
    def test_visit_and_remote(self):
        for branch in ('visit','remote'):
            with self.subTest(branch=branch), sqlite3.connect(':memory:') as c:
                c.executescript('create table actors(id integer primary key,current_location_id); insert into actors values(142,1),(645,2); create table locations(id integer primary key,name); insert into locations values(1,"old"),(2,"new");')
                clock=[140]; events=[]
                def advance(c,n): clock[0]+=n
                def travel(c,kind,actor,target,metadata):
                    c.execute('update actors set current_location_id=? where id=?',(target,actor));return 'plan'
                def note(mem,key,name,location,*args): mem[key]=location;return 'observed'
                def stale(mem,subjects,actual): return mem['645']!=actual('645')
                sim=SimpleNamespace(current_day=lambda c:clock[0],advance_connection=advance,SimEvent=lambda *a,**kw:(a,kw),log_event=lambda c,e:events.append(e) or 1)
                result=revisit(c,1,branch,sim,SimpleNamespace(start_travel=travel),note,stale)
                self.assertEqual(result['end'],159)
                self.assertTrue(result['stale_before'])
                self.assertEqual(result['stale_after'],branch=='remote')
                self.assertEqual(result['memory']['645'],'2' if branch=='visit' else '1')
                self.assertEqual(events[0][1]['visibility'],'private')

# News
class NewsMigrationTest(unittest.TestCase):
    def fixture(self):
        c = sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.row_factory = sqlite3.Row
        c.executescript(SCHEMA + """
            create table actors(id integer primary key,name text,status text,
                actor_type text,current_location_id integer);
            insert into actors values
                (1,'Sender','active','character',51),
                (2,'Recipient','active','character',51),
                (3,'Stranger','active','character',51);
            create table relationships(actor_a_id integer,actor_b_id integer,
                stance integer,trust integer,resentment integer,familiarity integer);
            insert into relationships values
                (1,2,30,40,0,50),(2,1,-20,-20,0,50),(1,3,30,40,0,50);
            create table interactions(id integer primary key,status text);
            insert into interactions values(10,'accepted'),(11,'accepted'),(12,'pending');
            create table interaction_actions(id integer primary key,interaction_id integer,
                action_type text,actor_id integer);
            insert into interaction_actions values(100,11,'accept',1),
                (101,11,'reject',2),(102,12,'accept',2);
            create table story_contacts(interaction integer,actor integer,target integer);
            insert into story_contacts values(10,1,2);
            create table claim_evidence(id integer primary key,reliability real);
            insert into claim_evidence values(21,1.0);
            create table information_claims(id integer primary key,proposition_text text);
            insert into information_claims values(1,'Completed paid work');
            create table actor_evidence_access(evidence_id integer,actor_id integer,received_day integer);
            insert into actor_evidence_access values(21,1,10);
            create table actor_beliefs(actor_id integer,claim_id integer,stance text,
                confidence real,updated_day integer);
            insert into actor_beliefs values(1,1,'accepts',0.9,10);
            insert into news_origins values('C-0001',1,1,'work:0',48,5,21);
            insert into news_access values(1,1,21,1,null,0,480,null);
        """)
        scheduler = NewsScheduler.__new__(NewsScheduler)
        scheduler.clock = lambda db: 480
        scheduler.info = SimpleNamespace(MAX_TESTIMONY_AGE_DAYS=30,
                                         _testimony_reliability=Mock(return_value=0))
        return c, scheduler

    def test_current_access_acceptance_age_and_directed_contact_boundaries(self):
        c, s = self.fixture()
        before = digest(c)
        self.assertEqual([r['claim'] for r in s.known(c, 1)], [1])
        self.assertEqual(s.known(c, 2), [])
        self.assertEqual(s.candidate_report(c, 1, 2)['claim'], 1)
        self.assertEqual(set(s.news_candidates(c, 1)), {2})
        self.assertEqual(digest(c), before)
        # Lack of a grant, future grant, or rejected belief must hide the
        # historical report even though the objective origin still exists.
        for sql in (
            'delete from actor_evidence_access',
            'update actor_evidence_access set received_day=11',
            "update actor_beliefs set stance='rejects'",
        ):
            with self.subTest(sql=sql):
                c.execute('begin immediate')
                c.execute(sql)
                self.assertEqual(s.known(c, 1), [])
                self.assertIsNone(s.candidate_report(c, 1, 2))
                self.assertEqual(s.news_candidates(c, 1), {})
                c.rollback()
                self.assertEqual(digest(c), before)
        c.execute('begin immediate')
        c.execute("insert into news_contacts(interaction,action,actor,target,invitation_tick)"
                  " values(11,'news:0',1,2,337)")
        self.assertEqual(s.news_candidates(c, 1), {})  # 143 ticks since request
        s.clock = lambda db: 481
        self.assertEqual(set(s.news_candidates(c, 1)), {2})  # cooldown has elapsed
        c.execute("update interactions set status='accepted' where id=12")
        c.execute("insert into news_contacts(interaction,action,actor,target,invitation_tick)"
                  " values(12,'news:1',1,2,481)")
        s.clock = lambda db: 625
        self.assertEqual(s.news_candidates(c, 1), {})  # two-contact maximum
        c.rollback()
        self.assertEqual(digest(c), before)
        # Stale history is still known but cannot prompt or be selected
        # for fresh testimony; the age is based on the original event.
        s.clock = lambda db: 32 * 48
        self.assertEqual([r['claim'] for r in s.known(c, 1)], [1])
        self.assertIsNone(s.candidate_report(c, 1, 2))
        self.assertEqual(s.news_candidates(c, 1), {})
        s.clock = lambda db: 480
        # Movement, negative sender relationship, and pending requests
        # each independently block a new local invitation.
        for sql in (
            'update actors set current_location_id=52 where id=2',
            'update relationships set stance=-30 where actor_a_id=1 and actor_b_id=2',
            "insert into news_contacts(interaction,action,actor,target,invitation_tick)"
            " values(12,'news:0',1,2,479)",
        ):
            with self.subTest(sql=sql):
                c.execute('begin immediate')
                c.execute(sql)
                self.assertEqual(s.news_candidates(c, 1), {})
                c.rollback()
                self.assertEqual(digest(c), before)

    def test_transmission_requires_current_sender_access_and_real_recipient_reply(self):
        c, s = self.fixture()
        c.execute("insert into news_contacts(interaction,action,actor,target,invitation_tick)"
                  " values(11,'news:0',1,2,336),(12,'news:1',1,2,479)")
        c.commit()
        report = s.candidate_report(c, 1, 2)
        before = digest(c)
        for interaction, proof, evidence in (
            (11, 100, 21),  # accept action belongs to the proposer
            (11, 101, 21),  # recipient rejected rather than accepted
            (11, 102, 21),  # accept action belongs to a different conversation
            (12, 102, 21),  # actual conversation is still pending
            (11, 100, 99),  # forged evidence absent from sender's own knowledge
        ):
            with self.subTest(interaction=interaction, proof=proof, evidence=evidence):
                with self.assertRaises(AssertionError):
                    s.transmit(c, 1, 2, dict(report, evidence=evidence), interaction, proof)
                self.assertEqual(digest(c), before)
        s.info._testimony_reliability.assert_not_called()
        c.execute('begin immediate')
        c.execute("insert into interaction_actions values(103,11,'accept',2)")
        accepted = digest(c)
        self.assertIsNone(s.transmit(c, 1, 2, report, 11, 103))
        s.info._testimony_reliability.assert_called_once_with(
            0.9, 1.0, {'trust': 0, 'familiarity': 0.5})
        self.assertEqual(digest(c), accepted)
        c.rollback()
        self.assertEqual(digest(c), before)
        c.execute('begin immediate')
        c.execute('insert into news_access values(1,2,22,1,21,1,480,11)')
        already_seen = digest(c)
        self.assertIsNone(s.candidate_report(c, 1, 2))
        self.assertIsNone(s.transmit(c, 1, 2, report, 11, 100))
        self.assertEqual(digest(c), already_seen)
        c.rollback()
        self.assertEqual(digest(c), before)

if __name__ == "__main__":
    unittest.main()
