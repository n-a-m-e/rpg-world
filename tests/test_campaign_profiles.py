"""Synthetic full-length and scaling orchestration checks."""
import json
import os
import sys
from pathlib import Path
import random
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
import unittest
from contextlib import redirect_stdout,closing
from io import StringIO
from unittest.mock import patch

from migration.consolidated.scale_npcs import campaign,scaling,select_actor_ids,FIXED_ACTORS
from rpg_world.characters import historical_social_scores
from tests.test_economic_feedback import Quest


class CampaignMemory:
    def __init__(self):self.links={};self.history=[]
    def get_links_for_event(self,key):
        return [N(predicted_value=self.links[key])] if key in self.links else []
    def observe(self,*a):
        self.history.append(list(a));self.links[a[1]]=.8 if a[4]=='pos' else .2
        return N(predicted_value=self.links[a[1]])
    def save(self,path,overwrite=False):Path(path).write_text(json.dumps({'links':self.links,'history':self.history}))
    def load(self,path,apply_decay):
        assert not apply_decay
        data=json.loads(Path(path).read_text());self.links=data['links'];self.history=data['history']


class CampaignQuest(Quest):
    def save(self,path):
        Path(path).write_text(json.dumps({k:getattr(self,k) for k in ('day','cash','food','status','shocks')}|{'arrival':getattr(self,'arrival',None)}))


class CampaignProfilesTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(random.setstate,random.getstate())
        c=self.c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row;self.addCleanup(c.close)
        c.executescript("""
        create table actors(id integer primary key,actor_type,status);
        create table calendar(day);insert into calendar values(301);
        create table model_requests(id integer primary key,input_json);
        create table interactions(id integer primary key,proposer_actor_id,recipient_actor_id,status);
        insert into interactions values(1,99,142,'accepted');
        create table claims(id integer primary key,key,content);
        """)
        for i in list(FIXED_ACTORS)+list(range(1000,1100)):
            c.execute('insert into actors values(?,?,?)',(i,'character','active'))
        c.execute("insert into actors values(30,'character','dead')")
        c.execute("insert into actors values(31,'group','active')")
        c.commit()
        self.proposals=[];self.perceptions=[];self.evidence=[];self.obs=[];self.config=[];self.loaded=[];self.fail_quest=False;self.expire=False
        target={99:140,140:142,142:139}
        def create(c,actor,phase,provider):
            self.assertEqual((phase,provider),('ACTIVE','chatgpt'))
            options=[] if actor==147 else [
                dict(candidate_key='a',action_kind='hold_position',target_actor_id=None,utility_hint=1),
                dict(candidate_key='z',action_kind='social_request',target_actor_id=target.get(actor,99),utility_hint=1)]
            return {'request_id':c.execute('insert into model_requests(input_json) values(?)',(json.dumps({'candidate_options':options,'actor':actor}),)).lastrowid}
        def inject(c,rid,response):
            r=json.loads(response);assert r['request_id']==rid
            self.proposals.append((rid,r['proposal']))
        def apply(c,rid):
            p=self.proposals[-1][1];data=json.loads(c.execute('select input_json from model_requests where id=?',(rid,)).fetchone()[0])
            actor=data['actor']
            if p['candidate_key']=='z':
                c.execute("insert into interactions(proposer_actor_id,recipient_actor_id,status) values(?,?,'pending')",(actor,target.get(actor,99)))
            return {'candidate':p['candidate_key']}
        mg=N(set_model_config=lambda c,**kw:self.config.append(kw),create_decision_request=create,import_response=inject,apply_model_request=apply)
        def advance(c,n):
            c.execute('update calendar set day=day+?',(n,))
            c.execute("update interactions set status=case when proposer_actor_id=142 then 'rejected' else 'accepted' end where status='pending'")
        simulation=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],advance_connection=advance)
        def note(mem,actor,*args):
            self.perceptions.append((actor,args));mem[actor]='seen'
        class Rumor:
            def __init__(inner,content,actor,pos,confidence_level,rumor_id):
                inner.content=content;inner.confidence_level=confidence_level;inner.rumor_id=rumor_id
            def spread(inner,sender,recipient,mutation_chance):
                self.assertEqual(mutation_chance,.2)
                return Rumor(inner.content,recipient,(0,0),inner.confidence_level,inner.rumor_id)
            def decay(inner,n):inner.confidence_level-=.1*n
        def claim(c,key,content):return c.execute('insert into claims(key,content) values(?,?)',(key,content)).lastrowid
        def evidence(c,cid,**kw):
            self.evidence.append((cid,kw));return cid
        def observe(c,target,cid,eid):self.obs.append((target,cid,eid))
        def load(path):
            self.loaded.append(path.name);q=CampaignQuest(self)
            for k,v in json.loads(path.read_text()).items():setattr(q,k,v)
            return q
        self.api=N(mg=mg,health=N(build_health_packet=lambda c,a:{'stamina_capacity':80,'functional_capacity':90}),
                   score_self_directed_action=lambda ch,w,a:{'score':1},NAc=CampaignMemory,Valence=N(POSITIVE='pos',NEGATIVE='neg'),
                   simulation=simulation,note_perception=note,Rumor=Rumor,belief=N(ensure_claim=claim,add_claim_evidence=evidence,observe_claim=observe),
                   Simulation=N(load=load))

    def test_capacity_selection_tie_and_empty_policy(self):
        ids=select_actor_ids(self.c,True)
        self.assertEqual(len(ids),100);self.assertEqual(ids[:10],list(FIXED_ACTORS));self.assertEqual(ids[-1],1089)
        self.assertNotIn(30,ids);self.assertNotIn(31,ids)
        h={'stamina_capacity':100,'functional_capacity':100};memory=CampaignMemory()
        opts=[dict(candidate_key=k,action_kind='hold_position',target_actor_id=None,utility_hint=1) for k in ('a','z')]
        args=dict(recipient=True,learned=True,include_expectation=False)
        f=lambda:{'day':1,'hour':10}
        self.assertEqual(historical_social_scores(self.api.score_self_directed_action,f,opts,h,memory,**args)[1]['key'],'a')
        self.assertEqual(historical_social_scores(self.api.score_self_directed_action,f,opts,h,memory,**args,lexical_ties=True)[1]['key'],'z')
        self.assertEqual(historical_social_scores(self.api.score_self_directed_action,f,[],h,memory,**args,allow_empty=True),([],None))
        with self.assertRaises(ValueError):historical_social_scores(self.api.score_self_directed_action,f,[],h,memory,**args)

    def test_full_campaign_social_feedback_rumors_and_replay(self):
        with TemporaryDirectory() as d, redirect_stdout(StringIO()):
            p=Path(d);q=CampaignQuest(self)
            r,mem=campaign(self.c,self.api,p,q)
            self.assertEqual((r['start'],r['end'],r['actors']),(301,391,100))
            self.assertEqual(len(r['daily']),90)
            self.assertEqual(r['decisions'],99*13);self.assertEqual(r['daily'][-1]['resolved'],99*13)
            self.assertTrue(all(x[1]['candidate_key']=='z' for x in self.proposals))
            self.assertEqual(len(self.proposals),r['decisions'])
            self.assertEqual(r['daily'][-1]['delivered'],4)
            self.assertEqual(self.loaded,['mid.quest'])
            self.assertEqual(len(list(p.glob('mid-*.json'))),100)
            self.assertEqual(len(mem),100)
            self.assertEqual(len(mem[99].history),14)  # 13 social + one expedition
            self.assertEqual(len(mem[142].history),13);self.assertTrue(all(x[4]=='neg' for x in mem[142].history))
            self.assertEqual(mem[147].history,[])
            # Only tracked new interactions, not older already accepted interaction id 1.
            self.assertEqual(mem[99].links['socialize:140'],.8);self.assertNotIn('socialize:142',mem[99].links)
            rumor_events=[e for e in r['events'] if e[1]=='rumor']
            self.assertTrue(any(e[2:4]==[99,140] for e in rumor_events))
            self.assertTrue(any(e[2:4]==[140,142] for e in rumor_events))
            self.assertTrue(all(e[2]!=142 for e in rumor_events))
            self.assertEqual(len(rumor_events),len(self.evidence))
            self.assertTrue(all(kw['evidence_kind']=='report' for _,kw in self.evidence))
            self.assertEqual(json.loads((p/'final.quest').read_text())['shocks'],
                             [['site_output',.4,25,'crop loss 14','farms'],['site_output',.4,25,'crop loss 49','farms']])
            self.assertEqual(r['fk'],0)

    def test_expired_campaign_contract_preserves_no_expedition_learning(self):
        self.expire=True
        with TemporaryDirectory() as d, redirect_stdout(StringIO()):
            r,mem=campaign(self.c,self.api,Path(d),CampaignQuest(self),days=4)
            self.assertTrue(any(e[1]=='expired' for e in r['events']))
            self.assertEqual(r['daily'][-1]['delivered'],0)
            self.assertNotIn('expedition',mem[99].links)

    def test_scaling_preserves_first_option_and_neutral_branch(self):
        with TemporaryDirectory() as d, redirect_stdout(StringIO()):
            p=Path(d)
            rows=scaling(self.c,self.api,p,[99,140],3,'neutral')
            decisions=[x for x in rows if 'choice' in x]
            self.assertEqual(len(decisions),6)
            self.assertTrue(all(x['choice']['key']=='a' for x in decisions))
            self.assertEqual(rows[-1],dict(branch='neutral',integrity='ok',foreign_keys=0))
            self.assertEqual(self.api.simulation.current_day(self.c),322)
            self.assertEqual(len(list(p.glob('neutral-*.json'))),2)


    def test_campaign_cli_safe_copy_and_final_memories(self):
        from migration.consolidated import scale_npcs
        with TemporaryDirectory() as d, redirect_stdout(StringIO()):
            root=Path(d);source=root/'source.db';output=root/'out'
            with closing(sqlite3.connect(source)) as c:self.c.backup(c)
            source_before=source.read_bytes();previous=os.environ.get('CAERNESS_DB_PATH');rng=random.getstate()
            def connect():
                c=sqlite3.connect(os.environ['CAERNESS_DB_PATH']);c.row_factory=sqlite3.Row;return c
            self.api.db=N(connect=connect)
            self.api.Simulation.from_scenario=lambda path:CampaignQuest(self)
            argv=['scale_npcs.py','--profile','campaign','--source',d,'--database',str(source),'--scenario',str(root/'baseline.toml'),'--output',str(output)]
            with patch.object(scale_npcs,'load_api',return_value=self.api),patch.object(sys,'argv',argv),patch.object(sys,'path',sys.path.copy()):
                scale_npcs.main()
            self.assertEqual(source.read_bytes(),source_before)
            self.assertEqual(os.environ.get('CAERNESS_DB_PATH'),previous)
            self.assertEqual(random.getstate(),rng)
            self.assertEqual(len(list(output.glob('final-*.json'))),100)
            report=json.loads((output/'results.json').read_text())
            self.assertEqual(report['end']-report['start'],90)
            with closing(sqlite3.connect(output/'campaign.db')) as c:
                self.assertEqual(c.execute('select day from calendar').fetchone()[0],report['end'])
                self.assertEqual(c.execute('select count(*) from claims').fetchone()[0],len(self.evidence))
