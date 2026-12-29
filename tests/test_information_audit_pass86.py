"""Regression evidence for shared information and mission adapters; no native qualification."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as N

from rpg_world import environment, information
from rpg_world.state import connect, digest, dump, val
from rpg_world.upstream import run_worker
from tests import test_news


class InformationAudit(unittest.TestCase):
    def test_stale_or_forged_testimony_is_rejected_before_publication(self):
        c,s=test_news.NewsMigrationTest.fixture(self)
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

    def test_investigation_first_and_routine_first_tie_policies(self):
        with connect(':memory:') as c:
            c.executescript("create table actor_beliefs(actor_id,claim_id,stance);insert into actor_beliefs values(1,2,'accepts'),(1,3,'rejects'),(4,2,'accepts')")
            rows=[dict(map=k,actor=a,claim=claim,status=status) for k,a,claim,status in
                  [('a',1,2,'pending'),('b',1,3,'pending'),('c',4,2,'pending'),('d',1,2,'confirmed'),('e',1,7,'pending')]]
            seen=[]
            r=N(clock=lambda c:99,score_action=lambda ch,w,a:seen.append((w,a['name'])) or 1)
            before=digest(c)
            d=information.objective_decision(r,c,1,{},rows)
            self.assertEqual(list(d['scores']),['family','meal','rest','verify:a'])
            self.assertEqual(d['selected'],'family')
            seen.clear()
            d=information.objective_decision(r,c,1,{},rows,objective_first=True)
            self.assertEqual(seen,[({'day':2,'hour':1.5},name) for name in ['verify:a','rest','meal','family']])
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
            c.executescript(environment.SCHEMA+"create table actors(id,current_location_id); insert into actors values(1,5);create table actor_beliefs(actor_id,claim_id,stance);insert into actor_beliefs values(1,9,'accepts')")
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
            c.executescript('create table actors(id,current_location_id);insert into actors values(1,5),(2,5),(3,6),(4,null)')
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
        self.assertEqual(information.witness_inference(api,'report',100),['followup'])
        self.assertEqual(information.witness_inference(api,'report',100,identity_verified=True),[])
        self.assertEqual(information.anonymous_report_inference(api,'report',100,identity_verified=True,historical_unused_culprit_rule=True),[])
        with connect(':memory:') as c:
            c.executescript('create table actors(id,current_location_id);insert into actors values(1,5),(2,6);create table locations(id,name);insert into locations values(5,"home")')
            memory={}
            with self.assertRaises(AssertionError):information.note_anonymous_observation(c,lambda *a:self.fail('remote perception'),memory,1,2,5,100,2,{'suspect_eid':None,'identity_confidence':0})
            self.assertEqual(memory,{})

    def test_shared_anonymous_assignment_across_worker_modes(self):
        # Isolated synthetic engine supports the exact worker request/response shapes.
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'aeon-test'/'engine';(p/'espionage').mkdir(parents=True);(p/'utils').mkdir()
            (p/'utils'/'rng.py').write_text("""class RNG:
 def __init__(self,seed):self.state=[seed]
 def set_state(self,x):self.state=list(x)
 def get_state(self):return self.state
""")
            (p/'espionage'/'system.py').write_text("""from types import SimpleNamespace as N
class MissionType:GATHER_INTEL='gather'
class EspionageSystem:
 def __init__(self,rng):self.rng=rng;self.missions={}
 @classmethod
 def from_dict(cls,x):
  s=cls(N());s.missions=x['missions'];return s
 def to_dict(self):return {'missions':self.missions}
 def recruit_spy(self,actor,name,current_tick):return N(spy_id=actor)
 def assign_mission(self,spy,kind,**kw):
  assert kind=='gather' and kw['target_location'] is None
  self.missions['1']={**kw,'target_entity_id':None,'is_active':True};return N()
 def update(self,elapsed,t):
  assert elapsed==0
  for m in self.missions.values():
   if m['is_active'] and t>=m['current_tick']+m['duration_days']*86400:
    m['is_active']=False
    self.rng.state.append(1);return [1]
  return []
""")
            assignment=dict(actor=1,name='Observer',claim=48)
            pending=run_worker(d,'espionage_pending_benchmark',dict(tick=100,**assignment))
            native=run_worker(d,'espionage_progress',dict(tick=100,seed=7,assignment=dict(assignment,duration=7)))
            self.assertEqual(pending,native['snapshot']);self.assertEqual(native['results'],[])
            self.assertEqual(pending['missions']['1']['description'],'Investigate anonymous report 48')
            self.assertEqual(run_worker(d,'espionage_pending_benchmark',dict(tick=100,snapshot=pending)),pending)
            result=run_worker(d,'espionage_progress',dict(tick=436,seed=7,snapshot=pending,rng=native['rng']))
            self.assertEqual(result['results'],[1]);self.assertEqual(result['rng'],[7,1])
            repeat=run_worker(d,'espionage_progress',dict(tick=436,seed=7,snapshot=result['snapshot'],rng=result['rng']))
            self.assertEqual(repeat['results'],[]);self.assertEqual(repeat['rng'],[7,1])

    def test_scheduler_verification_reuses_persisted_decision_without_rescoring(self):
        with connect(':memory:') as c:
            c.execute('pragma foreign_keys=off');c.executescript(environment.SCHEMA+"""
                create table actors(id,current_location_id);insert into actors values(2,8);
                create table locations(id,parent_location_id);insert into locations values(5,8);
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
