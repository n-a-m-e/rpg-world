import json
from pathlib import Path
import random
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
import unittest
from contextlib import redirect_stdout
from io import StringIO

from migration.consolidated.drama_profiles import rivalry,political,cooperation,invitation
from rpg_world.state import digest
from tests.test_discovery_profiles import Memory


class DramaFollowupsTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(random.setstate,random.getstate())
        self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row;self.addCleanup(self.c.close)
        self.c.executescript("""
        create table calendar(day);insert into calendar values(350);
        create table events(id integer primary key,kind,data,actor);
        insert into events values(1,'mediation','{}',99),(2,'manor_policy','{}',99),(4,'manor_followup','{}',99);
        create table opportunity_proposals(id integer primary key,status,target);
        create table interactions(id integer primary key,status,actor);
        """)
        self.effects=[];self.work=[];self.claims=[];self.evidence=[];self.obs=[];self.spreads=[];self.pairs={(437,486),(1,2)};self.resolve=True;self.terms=[]
        def advance(c,n):c.execute('update calendar set day=day+?',(n,))
        def log(c,event):
            args,kw=event;self.assertEqual(kw['visibility'],'private')
            return c.execute('insert into events(kind,data,actor) values(?,?,?)',(args[1],args[3],kw['source_actor_id'])).lastrowid
        self.sim=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],advance_connection=advance,SimEvent=lambda *a,**kw:(a,kw),log_event=log)
        def effect(c,a,b,day,**kw):
            self.effects.append((a,b,day,kw))
            if (a,b)==(486,437):self.pairs.discard((437,486))
        self.rel=N(record_relationship_effect=effect)
        def score(ch,world,action):
            val=ch['activity_preferences']['socialize']+(ch['needs']['connection']-50) if action['action_type']=='socialize' else ch['needs']['family_responsibility']
            return {'score':val}
        self.score=score
        def worker(mode,skill):
            self.work.append((mode,skill));return {'resolution':['full_success' if self.resolve else 'partial','fixture']}
        self.worker=worker
        def claim(c,key,summary,**kw):
            self.claims.append((key,summary,kw));return 1
        def evidence(c,cid,**kw):
            self.evidence.append((cid,kw));return len(self.evidence)
        def observe(c,actor,cid,eid):self.obs.append((actor,cid,eid));return 'belief'
        self.belief=N(ensure_claim=claim,add_claim_evidence=evidence,observe_claim=observe)
        class Rumor:
            def __init__(inner,content,actor,pos,confidence_level,rumor_id):inner.content=content;inner.confidence_level=confidence_level
            def spread(inner,sender,recipient,mutation_chance):
                self.spreads.append((sender,recipient,mutation_chance));return inner
            def decay(inner,n):inner.confidence_level-=.1*n
        self.Rumor=Rumor
        self.v=N(POSITIVE='pos',NEGATIVE='neg')

    def memory(self,value):
        n=Memory();n.value=value;return n

    def test_rivalry_choice_and_mutual_effect(self):
        for val,success,choice,resolved in [(0.2,True,'family',[]),(0.8,False,'mediate',[]),(0.8,True,'mediate',[(437,486)])]:
            with self.subTest(val=val,success=success):
                self.pairs={(437,486),(1,2)};self.resolve=success;self.work.clear();self.effects.clear()
                self.c.execute('begin immediate')
                ri=rivalry(self.c,self.memory(val),self.sim,self.rel,lambda c:set(self.pairs),self.worker,self.score)
                self.assertEqual(ri['choice'],choice);self.assertEqual(ri['resolved'],resolved)
                self.assertEqual(self.work,[('social',4)] if choice=='mediate' else [])
                self.assertEqual(len(self.effects),2 if resolved else 0)
                if resolved:
                    self.assertEqual([(x[0],x[1]) for x in self.effects],[(437,486),(486,437)])
                    self.assertEqual(self.effects[0][3]['summary'],'fixture')
                self.c.rollback()
        self.pairs={(1,2)}
        with self.assertRaises(AssertionError):
            rivalry(self.c,self.memory(.8),self.sim,self.rel,lambda c:set(self.pairs),self.worker,self.score)

    def test_political_report_tracks_prior_actual_event_and_decays(self):
        for action in ('CONCEDE','NO_ACTION'):
            with self.subTest(action=action):
                self.c.execute('begin immediate');self.claims.clear();self.evidence.clear();self.spreads.clear();self.obs.clear()
                prior={'events':[{'id':1},{'id':2,'data':{'action':action}},{'id':4}]}
                r=political(self.c,'experienced',prior,self.memory(.8),self.sim,self.belief,self.Rumor,self.score)
                self.assertEqual(r['policy'],action);self.assertEqual(r['day'],353)
                self.assertEqual(len(r['sweep']),31);self.assertEqual(r['sweep'][0]['need'],40);self.assertEqual(r['sweep'][-1]['need'],70)
                self.assertEqual(self.claims[0][2],{'authoritative_event_id':2})
                self.assertEqual(self.claims[0][1],'The lord granted a rent concession' if action=='CONCEDE' else 'The lord made no concession')
                self.assertEqual(self.spreads, [('99','140',0),('140','142',0),('142','143',0)])
                self.assertEqual([round(e[1]['reliability'],2) for e in self.evidence],[.8,.7,.6])
                self.assertEqual([e[0] for e in self.obs],[140,142,143])
                ids=[e['id'] for e in r['events']];self.assertEqual([e['parent'] for e in r['events']],[4]+ids[:-1])
                self.c.rollback()
        with self.assertRaises(AssertionError):
            political(self.c,'experienced',{'events':[{'id':999}]},self.memory(.8),self.sim,self.belief,self.Rumor,self.score)

    def test_cooperation_success_only_changes_relationships(self):
        for label,success in [('full',True),('partial',False)]:
            with self.subTest(label=label), TemporaryDirectory() as d:
                p=Path(d);self.effects.clear();self.c.execute('begin immediate')
                r=cooperation(self.c,label,{'resolution':['full_success' if success else 'partial']},p,self.sim,self.rel,Memory,self.v,self.score)
                self.assertEqual(r['day'],357)
                self.assertEqual([x['actor'] for x in r['decisions']],[140,645])
                self.assertEqual([x['value'] for x in r['decisions']],[.8 if success else .2]*2)
                self.assertEqual([x['choice'] for x in r['decisions']],['cooperate' if success else 'family']*2)
                self.assertEqual(len(self.effects),2 if success else 0)
                self.assertEqual(len(list(p.glob('*.json'))),2)
                self.c.rollback()

    def test_invitation_competing_family_need_and_inviter_memory(self):
        def proposal(c,a,kind,category,summary,target_actor_id,metadata):
            self.assertEqual((a,target_actor_id,metadata['reward_share']),(140,645,.5))
            return c.execute("insert into opportunity_proposals(status,target) values('draft',?)",(target_actor_id,)).lastrowid
        def term(c,pid,key,value):self.terms.append((key,value))
        def present(c,pid):
            c.execute("update opportunity_proposals set status='presented' where id=?",(pid,))
            return c.execute("insert into interactions(status,actor) values('pending',645)").lastrowid
        def respond(c,iid,actor,choice,day):
            self.assertEqual((actor,day),(645,350))
            c.execute('update interactions set status=? where id=?',('accepted' if choice=='accept' else 'rejected',iid));return choice
        opp=N(create_proposal=proposal,add_term=term,present_proposal=present)
        with TemporaryDirectory() as d, redirect_stdout(StringIO()):
            p=Path(d);self.memory(.8).save(p/'team-645.json',True);self.memory(.5).save(p/'team-140.json',True)
            old=(p/'team-140.json').read_bytes()
            for family,expected in [(20,'accept'),(90,'reject')]:
                with self.subTest(family=family):
                    before=digest(self.c);self.c.execute('begin immediate')
                    result=invitation(self.c,family,p,p,self.sim,opp,respond,Memory,self.v,self.score)
                    self.assertEqual(result['choice'],expected)
                    self.assertEqual(result['interaction']['status'],'accepted' if expected=='accept' else 'rejected')
                    self.assertEqual(result['memory'],.8 if expected=='accept' else .2)
                    self.assertEqual(result['day'],351)
                    self.assertEqual((p/'team-140.json').read_bytes(),old)
                    self.assertEqual(self.terms[-1],('supply_commitment',{'quantity':5,'good':'food'}))
                    self.c.rollback();self.assertEqual(digest(self.c),before)
