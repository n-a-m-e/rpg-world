import dataclasses
import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
from migration.consolidated.discovery_profiles import (dream,experiment_scores,experiment_check,
    fire,checkpoint,reload_checkpoint,story)
from rpg_world.state import sha,digest


@dataclasses.dataclass
class Belief:
    stance:str='accepts'
    def as_dict(self):return dataclasses.asdict(self)


class Memory:
    def __init__(self):self.value=.5;self.history=[]
    def observe(self,*a,**kw):
        self.history.append((a,kw))
        valence=a[-2] if a else kw['outcome_valence']
        self.value=.8 if valence=='pos' else .2
        return N(predicted_value=self.value)
    def save(self,path,overwrite):Path(path).write_text(json.dumps({'value':self.value}))
    def load(self,path,apply_decay):
        assert not apply_decay
        self.value=json.loads(Path(path).read_text())['value']
    def get_links_for_event(self,key):return [N(predicted_value=self.value)]


class DiscoveryProfilesTest(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close)
        self.c.executescript('''
        create table calendar(day);insert into calendar values(301);
        create table events(id integer primary key,day,kind,data,actor);
        create table opportunity_proposals(id integer primary key,status);
        create table locations(id,notes);
        create table integration_checkpoint(id,day,payload,memory,sha256);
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
        old=b'{"value":0.5}';self.c.execute('insert into integration_checkpoint values(1,301,?,?,?)',(json.dumps({'prior':1}),old,sha(old)));self.c.commit()
        with TemporaryDirectory() as d:
            path=Path(d);before=digest(self.c);self.c.execute('begin immediate')
            r,s=checkpoint(self.c,1.,path,self.g,self.api)
            self.assertTrue(r['success']);self.assertEqual(r['expectation'],.8)
            self.assertEqual(s['prior'],1);self.assertEqual(self.claims[0][0],'experiment:fire:142')
            self.assertEqual(self.c.execute('select * from integration_receipts').fetchone(),('discovery:301',301,'discovery'))
            reload_checkpoint(self.c,r,s,path,self.api)
            self.c.rollback();self.assertEqual(digest(self.c),before)
            self.c.execute("update integration_checkpoint set sha256='bad'")
            with self.assertRaises(AssertionError):checkpoint(self.c,1.,path,self.g,self.api)

    def test_checkpoint_weak_and_failed_roll_do_not_create_claim(self):
        b=b'{"value":0.5}';self.c.execute('insert into integration_checkpoint values(1,301,?,?,?)',(json.dumps({'prior':1}),b,sha(b)));self.c.commit()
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
