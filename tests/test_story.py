"""Routine story verification."""
from tests.scenarios import scenario_command
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
import unittest
from collections import Counter
from tests.scenarios.procurement import council_procurement,verify_council
from tests.scenarios.investigation import mission_policy
from tests.scenarios.expedition import expedition,skill_sweep
from tests.scenarios.procurement import joint_procurement
from rpg_world.state import sha,digest
import random
from contextlib import redirect_stdout
from io import StringIO
from tests.scenarios.social import rivalry,political,cooperation,invitation
from tests.fixtures import Memory
from tests.scenarios.social import causal,character_plan,feedback,manor_projection,stack
from rpg_world.story import recognize_relationships
from tests.scenarios.expedition import resolve, apply, verify
from tests.scenarios.expedition import identity_review
from contextlib import closing
from tests.scenarios.checkpoint import social_refresh,recognize
import contextlib
import io
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from rpg_world import story
from rpg_world.information import NewsScheduler
from rpg_world.state import connect, val

# Council expedition profiles
ROOT=Path(__file__).resolve().parents[1]/'tests/scenarios'

def simulation():
    def event(day,kind,title,data,source_actor_id,visibility):
        assert visibility=='private';return day,kind,title,data,source_actor_id
    return N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],
        advance_connection=lambda c,n:c.execute('update calendar set day=day+?',(n,)),
        SimEvent=event,log_event=lambda c,event:c.execute('insert into events values(?,?,?,?,?)',event).lastrowid)

class Quest:
    def __init__(self,day):self.day=day
    @classmethod
    def load(cls,path):return cls(json.loads(Path(path).read_text())['day'])
    def save(self,path):Path(path).write_text(json.dumps({'day':self.day}))
    def step(self,n):self.day+=n
    def summary(self):return {'state_hash':sha(str(self.day))}
    def contracts(self):
        return [N(id=i,status=s,good=g,qty=3,reward=9) for i,s,g in
                [('a','open','wood'),('b','open','food'),('c','accepted','food'),('d','open','food')]]

class CouncilProfiles(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close)
        self.c.executescript("""
        create table calendar(day);insert into calendar values(301);
        create table actors(id primary key,current_location_id);insert into actors values(142,5),(645,5),(140,5);
        create table commercial_stock(enterprise_id,good_id,quantity);insert into commercial_stock values(20,2,8);
        create table integration_checkpoint(id integer primary key,day,payload,memory,sha256);
        create table events(day,kind,title,data,actor);
        create table proposals(id integer primary key,actor,target,kind,source,title,metadata);
        """)
        self.s={'day':301,'trade_fixture':[20,21,9],'location':5}
        self.c.execute('insert into integration_checkpoint values(1,301,?,?,?)',(json.dumps(self.s),b'{}',sha(b'{}')))
        self.c.commit()
        self.sim=simulation()
        self.op=N(create_proposal=lambda c,a,k,s,t,target_actor_id,metadata:
                  c.execute('insert into proposals(actor,target,kind,source,title,metadata) values(?,?,?,?,?,?)',
                            (a,target_actor_id,k,s,t,json.dumps(metadata))).lastrowid)

    def test_council_uses_intel_and_proposals_not_trade(self):
        c=self.c
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'fixture.quest';Quest(20).save(source)
            initial=source.read_bytes()
            for difficulty,pass_ in [(1,True),(5,False)]:
                with self.subTest(difficulty=difficulty):
                    c.execute('begin immediate');calls=[]
                    def worker(mode,*args):
                        calls.append((mode,args))
                        if mode=='spy':return {'rewards':{'intel_gathered':pass_}}
                        return 'adopted' if args[3]=='yes' else 'rejected'
                    res=council_procurement(c,difficulty,self.sim,self.op,Quest,source,p/f'{difficulty}.quest',worker)
                    self.assertEqual(res['posted'],[1] if pass_ else [])
                    self.assertEqual(res['candidates'],2)
                    self.assertEqual((res['start'],res['end'],res['quest_day'],res['offset']),(301,308,27,281))
                    self.assertEqual(calls,[('spy',(str(difficulty),)),('vote',('142','645','140','yes' if pass_ else 'no','yes','no'))])
                    self.assertEqual(c.execute('select quantity from commercial_stock').fetchone()[0],8)
                    if pass_:
                        md=json.loads(c.execute('select metadata from proposals').fetchone()[0])
                        self.assertEqual(md,dict(external_contract='b',quantity=3,reward=9))
                    verify_council(c,self.sim,res)
                    self.assertEqual(source.read_bytes(),initial)
                    c.rollback()
            self.assertEqual(c.execute('select day from calendar').fetchone()[0],301)

    def test_council_bad_quest_reload_rolls_back(self):
        class BadQuest(Quest):
            def save(self,path):Path(path).write_text(json.dumps({'day':0}))
        c=self.c
        with TemporaryDirectory() as tmp:
            p=Path(tmp);src=p/'src';Quest(20).save(src);before=digest(c)
            with self.assertRaises(AssertionError),c:
                c.execute('begin immediate')
                council_procurement(c,1,self.sim,self.op,BadQuest,src,p/'result',
                                    lambda mode,*a:{'rewards':{'intel_gathered':True}} if mode=='spy' else 'adopted')
            self.assertEqual(digest(c),before)

    def test_completed_mission_evidence_gate(self):
        c=self.c
        c.executescript("""
        create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,14450);
        create table integration_projection_registry(key,sha256);
        create table integration_receipts(event_key primary key,day,result);
        """)
        payload={'day306_projection':{'followup_inference':{'claim':48,'identity_verified':False}},
                 'current_projection':{},'protected':{'fixed':True}}
        c.execute('update integration_checkpoint set payload=?',(json.dumps(payload),))
        c.execute('insert into integration_projection_registry values(?,?)',('protected',sha(json.dumps(payload['protected'],sort_keys=True))))
        m={'is_active':False,'rewards':{'intel_gathered':True},'target_entity_id':None,'description':'Review claim 48'}
        def set_mission(m):
            from tests.fixtures import seed_espionage
            seed_espionage(c,14450,{'missions':{'1':m}},[7])
        set_mission(m);c.commit()
        def infer(w,actor,tick):
            self.assertEqual(tick,14450)
            self.assertEqual(w.player_known_facts,{'report','mission','unknown'})
            self.assertEqual(w.inference_rules['sanction'].premises,{'identified'})
            return [N(fact_id='review')]
        def vote(ids,votes):
            self.assertEqual(ids,[142,645,140]);self.assertEqual(votes,['no','no','yes']);return 'rejected'
        def apply(v=vote,inf=infer):
            return mission_policy(c,self.sim,lambda:N(player_id='viewer'),N,N,N(infer_events=inf),v)
        before=digest(c)
        for changed in ({'is_active':True},{'target_entity_id':140},{'description':'wrong claim'},{'rewards':{'intel_gathered':False}}):
            with self.subTest(changed=changed):
                with self.assertRaises(AssertionError),c:
                    c.execute('begin immediate');set_mission(dict(m,**changed));apply()
                self.assertEqual(digest(c),before)
        for v,inf in [(lambda *a:'adopted',infer),(vote,lambda *a:[N(fact_id='sanction')])]:
            with self.assertRaises(AssertionError),c:
                c.execute('begin immediate');apply(v,inf)
            self.assertEqual(digest(c),before)
        with c:
            c.execute('begin immediate');res=apply()
        self.assertFalse(res['sanction_applied']);self.assertEqual(res['claim'],48)
        self.assertEqual(c.execute('select event_key from integration_receipts').fetchone()[0],'mission-policy:1')
        self.assertEqual(c.execute('select tick from explore_clock').fetchone()[0],14450)
        self.assertEqual(c.execute('select count(*) from proposals').fetchone()[0],0)

    def test_isolated_worker_actual_cli_modes(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            for folder in ['aeon-fixed/engine','aeon-fixed/engine/espionage','aeon-fixed/engine/utils',
                           'Eth-fixed/src/ethosutra','Eth-fixed/src/ethosutra/institutions']:
                d=p/folder;d.mkdir(parents=True,exist_ok=True);(d/'__init__.py').touch()
            (p/'aeon-fixed/engine/utils/rng.py').write_text('def RNG(seed):assert seed==7;return seed\n')
            (p/'aeon-fixed/engine/espionage/system.py').write_text("""
from types import SimpleNamespace as N
MissionType=N(GATHER_INTEL='intel')
class EspionageSystem:
 def __init__(self,rng):assert rng==7
 def recruit_spy(self,actor,name,**kw):
  assert kw==dict(stealth=8,deception=8,perception=8)
  self.actor=actor;self.name=name;return N(spy_id=actor)
 def assign_mission(self,a,k,**kw):
  assert k=='intel' and kw['target_entity_id']==140 and kw['duration_days']==7
  return N(to_dict=lambda:dict(actor=a,name=self.name,difficulty=kw['difficulty'],rewards={'intel_gathered':True}))
 def update(self,days,seconds):assert (days,seconds)==(7,604800)
""")
            (p/'Eth-fixed/src/ethosutra/institutions/grammar.py').write_text("""
def tally(world,institution,proposal):
 assert list(world.agents)==institution.members and all(x.alive for x in world.agents.values())
 assert institution.rules=={'decision_rule':'majority'}
 return 'adopted' if list(proposal.votes.values()).count('yes')>=2 else 'rejected'
""")
            (p/'Adventure-fixed').mkdir()
            (p/'Adventure-fixed/items.py').touch()
            (p/'Adventure-fixed/entities.py').write_text("""
from types import SimpleNamespace as N
def get_map_value(self,level):
 assert self.world_size==100
 return level*2
def create_map(self,room,cartography_lvl):
 assert room.name=='Manor'
 return type('Map',(),dict(gx=room.gx,gy=room.gy,value=self.get_map_value(cartography_lvl)))()
""")
            (p/'voidnodes-fixed/engine').mkdir(parents=True)
            (p/'voidnodes-fixed/engine/__init__.py').touch()
            (p/'voidnodes-fixed/engine/social.py').write_text("""
def _load_encounters():
 return {'ignored':{'type':'dialogue'},'mediation':{'type':'challenge','steps':['speak']}}
def create_encounter_state(key,encounter,partner,partner_name):
 assert (key,partner,partner_name)==('mediation','140','Reeve')
 return {'step_results':[]}
def resolve_challenge_step(game,state,action):
 assert action=='attempt'
 char=game.current_character()
 assert char.name=='Investigator'
 state['step_results'].append(char.get_skill('diplomacy'))
def get_challenge_resolution(state):
 return 'success'
""")
            def run(*args):
                x=subprocess.run([*scenario_command('exploration_worker'),*args,'--source-root',str(p)],capture_output=True,text=True)
                self.assertEqual(x.returncode,0,x.stderr);return json.loads(x.stdout)
            self.assertEqual(run('spy','5')['actor'],99)
            self.assertEqual(run('spy','1','--spy-actor','142','--spy-name','Aven')['actor'],142)
            self.assertEqual(run('vote','142','645','140','yes','yes','no'),'adopted')
            self.assertEqual(run('vote','142','645','140','no','yes','no'),'rejected')
            self.assertEqual(run('map','5'),dict(recorded=[20,30],correct=True,value=10))
            self.assertEqual(run('social','6'),dict(encounter='mediation',steps=[6],resolution='success'))



class ExpeditionMemory:
    def load(self,path,apply_decay):
        assert not apply_decay
        self.data=json.loads(Path(path).read_text())
    def get_links_for_event(self,key):return [N(predicted_value=self.data[key])]
    def observe(self,**kw):
        self.data[kw['event_signature']]=.9 if kw['outcome_valence']=='positive' else .1
        self.data['outcome']=kw['outcome_signature'];return N(predicted_value=self.data[kw['event_signature']])
    def save(self,path,overwrite):Path(path).write_text(json.dumps(self.data))

class ExpeditionProfiles(unittest.TestCase):
    def test_role_checks_and_team_only_learning(self):
        with TemporaryDirectory() as tmp,sqlite3.connect(':memory:') as c:
            p=Path(tmp)
            c.executescript('create table calendar(day);insert into calendar values(138);')
            for actor,partner in [(140,645),(645,140)]:
                (p/f'full-{actor}.json').write_text(json.dumps({f'cooperate:{partner}':.6}))
            sim=simulation();calls=[]
            def context(state,actor,seed):return actor,seed,sorted(state['entities'])
            def evaluate(state,rule,ctx):
                actor,seed,entities=ctx;bonus=int(rule['roll']['equation'].split('+')[1])
                self.assertEqual(rule['dc']['value'],15);self.assertEqual(seed,5)
                calls.append((actor,bonus,entities));return dict(roll=10+bonus,degree='success' if bonus else 'failure')
            for actors,success in [([140,645],True),([140],False),([645],False)]:
                with c:r=expedition(c,actors,p,p,sim,ExpeditionMemory,N(POSITIVE='positive',NEGATIVE='negative'),evaluate,context)
                self.assertEqual(r['success'],success)
                self.assertEqual(set(r['memory']),set(actors) if len(actors)==2 else set())
                self.assertEqual(r['checks']['navigation']['actor'],140 if 140 in actors else 645)
                self.assertEqual(r['checks']['guard']['actor'],645 if 645 in actors else 140)
            self.assertEqual(calls[:2],[('140',8,['140','645']),('645',8,['140','645'])])
            self.assertEqual(sim.current_day(c),159)
            self.assertEqual(json.loads((p/'team-140.json').read_text())['cooperate:645'],.9)
            self.assertEqual(json.loads((p/'team-645.json').read_text())['cooperate:140'],.9)

    def test_full_2000_trial_sweep_exact_common_seeds(self):
        calls=[]
        def value(actor,seed,bonus):
            return ((seed*17+int(actor))%20+1+bonus)>=15
        def context(state,actor,seed):
            self.assertEqual(set(state['entities']),{'140','645'});return actor,seed
        def evaluate(state,rule,ctx):
            actor,seed=ctx;bonus=int(rule['roll']['equation'].split('+')[1]);calls.append((actor,seed,bonus))
            return {'degree':'success' if value(actor,seed,bonus) else 'failure'}
        out=skill_sweep(evaluate,context)
        expected=Counter();patterns=Counter()
        for i in range(2000):
            a,b=2*i,2*i+1
            vals=(value('140',a,8) and value('645',b,8),
                  value('140',a,8) and value('140',b,0),
                  value('645',a,0) and value('645',b,8))
            patterns[str(vals)]+=1
            for k,v in zip(('team','navigator','guard'),vals):expected[k]+=v
        self.assertEqual(out,dict(trials=2000,success=dict(expected),patterns=dict(patterns)))
        self.assertLessEqual(len(calls),12000);self.assertEqual(sum(out['patterns'].values()),2000)

    def test_joint_procurement_requires_both_choices_and_conserves(self):
        with TemporaryDirectory() as tmp,sqlite3.connect(':memory:') as c:
            p=Path(tmp);sim=simulation()
            c.executescript("""
            create table calendar(day);insert into calendar values(131);
            create table civilian_enterprises(id integer primary key,cash);
            create table commercial_stock(id integer primary key,enterprise_id,location_id,good_id,quantity);
            insert into commercial_stock values(1,99,5,2,1);
            create table merchant_trade_contracts(id integer primary key,buyer,quantity,status);
            """)
            def enterprise(c,*a,**kw):return c.execute('insert into civilian_enterprises(cash) values(?)',(kw['cash'],)).lastrowid
            def stock(c,a,loc,g,q,d):return c.execute('insert into commercial_stock(enterprise_id,location_id,good_id,quantity) values(?,?,?,?)',(a,loc,g,q)).lastrowid
            def offer(c,supplier,stock,qty,price):self.assertEqual((qty,price),(10,6));return supplier
            observe=[]
            def obs(c,ent,actor,offer):observe.append((ent,actor,offer))
            def create(c,buyer,offer,qty):return c.execute("insert into merchant_trade_contracts(buyer,quantity,status) values(?,?,'created')",(buyer,qty)).lastrowid
            def dispatch(c,cid):
                buyer,qty=c.execute('select buyer,quantity from merchant_trade_contracts where id=?',(cid,)).fetchone()
                c.execute('update civilian_enterprises set cash=cash-? where id=?',(qty*6,buyer))
                c.execute('update civilian_enterprises set cash=cash+? where id=1',(qty*6,))
                c.execute('update commercial_stock set quantity=quantity-? where enterprise_id=1',(qty,))
                stock(c,buyer,5,2,qty,131)
                c.execute("update merchant_trade_contracts set status='fulfilled' where id=?",(cid,))
            merchant=N(create_trade_offer=offer,observe_trade_offer=obs,create_trade_contract=create,dispatch_trade_contract=dispatch)
            for branch,values in [('full',[.8,.8]),('partial',[.8,.2])]:
                c.execute('begin immediate');observe.clear()
                for actor,partner,v in zip([140,645],[645,140],values):
                    (p/f'{branch}-{actor}.json').write_text(json.dumps({f'cooperate:{partner}':v}))
                r=joint_procurement(c,branch,p,sim,merchant,N(create_enterprise=enterprise),N(_stock_upsert=stock),
                                    ExpeditionMemory,lambda ch,w,a:dict(score=ch['activity_preferences'][a['action_type']]))
                self.assertEqual(r['day'],138)
                self.assertEqual(len(observe),2 if branch=='full' else 0)
                self.assertEqual(r['contracts'],['fulfilled','fulfilled'] if branch=='full' else [])
                self.assertEqual(sum(x[1] for x in r['cash']),60)
                self.assertEqual(sum(x[1] for x in r['stocks']),10)
                self.assertEqual(r['choices'][645],'cooperate' if branch=='full' else 'family')
                c.rollback()

# Drama followups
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

# Drama profiles
class DramaProfilesTest(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.executescript("""
          create table actors(id,current_location_id,name default 'Character',actor_type default 'character',status default 'active');insert into actors(id,current_location_id) values(99,10),(1,9),(2,9),(3,8);
          create table locations(id);insert into locations values(10),(11),(12);
          create table travel_plans(id,status);
          create table calendar(day);insert into calendar values(100);
          create table events(id integer primary key,day,kind,data);
          create table relationships(id integer primary key,actor_a_id,actor_b_id,stance,trust default 0,resentment default 0,updated_day default 0);
          insert into relationships(actor_a_id,actor_b_id,stance) values(1,2,-11),(2,1,-20),(1,3,21),(2,3,20);
          update relationships set trust=-20 where actor_a_id=1 and actor_b_id=2;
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

    def test_native_relationship_projection_uses_trust_thresholds_and_direction(self):
        class Recognizer:
            def __init__(inner,w):
                inner.p={x.id:x for x in w.town.residents}
                self.assertEqual([x.id for x in inner.p[1].friends],[3])
                self.assertEqual([x.id for x in inner.p[2].friends],[3])
                self.assertTrue(inner.p[1].dislikes(inner.p[2]))
                self.assertFalse(inner.p[3].dislikes(inner.p[1]))
            def _excavate_rivalries(inner):
                return [N(subjects=(inner.p[2],inner.p[1])),N(subjects=(inner.p[1],inner.p[2]))]
            def _excavate_asymmetric_friendships(inner):
                return [N(subjects=(inner.p[3],inner.p[1]))]
        patterns,_=recognize_relationships(self.c,Recognizer)
        self.assertEqual(patterns,{self.keys[0]:[(1,2)],self.keys[1]:[(3,1)]})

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

# Historical loom checks
class LoomChecks(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:'); self.addCleanup(self.c.close)
        self.c.executescript('''create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,148);
        create table actors(id,current_location_id); insert into actors values(142,9);
        create table integration_loom_checks(key text primary key,payload text);
        create table integration_objective_decisions(tick,actor,payload); insert into integration_objective_decisions values(148,142,'{"selected":1}');
        create table integration_map_objectives(map_id,actor,payload); insert into integration_map_objectives values(1,142,'{"status":"pending","claim":2,"coordinates":[1,2]}');
        create table actor_beliefs(actor_id,claim_id,stance); insert into actor_beliefs values(142,2,'accepts');''')
    def run_check(self,c,*args):
        return resolve(c,*args,lambda s,a,ctx: {'roll':ctx[1], 'degree':'success'},lambda s,actor,seed:(actor,seed))
    def test_determinism(self):
        x=self.run_check(self.c,142,'a',3,12)
        self.assertEqual(x,self.run_check(self.c,142,'a',3,12)); self.assertEqual(x['request']['location'],9)
        with self.assertRaises(ValueError): self.run_check(self.c,999,'a',3,12)
    def test_rollback_and_duplicate(self):
        h=digest(self.c); x=apply(self.c,self.run_check); self.c.rollback(); self.assertEqual(h,digest(self.c))
        self.assertEqual(x,apply(self.c,self.run_check)); self.c.commit(); h=digest(self.c)
        self.assertEqual(x,apply(self.c,self.run_check)); self.assertEqual(h,digest(self.c))
        self.c.execute("update actor_beliefs set stance='rejects'")
        with self.assertRaises(AssertionError): apply(self.c,self.run_check)
    def test_service_verify(self):
        import json
        x=self.run_check(self.c,142,'a',3,12); self.c.execute('insert into integration_loom_checks values(?,?)',('a',json.dumps(x)))
        self.assertEqual([x],verify(self.c,self.run_check)); self.c.execute('update explore_clock set tick=149')
        with self.assertRaises(AssertionError): verify(self.c,self.run_check)

# Identity review
class IdentityReview(unittest.TestCase):
    def test_branches(self):
        for confidence,degree,expected in [(0,'success',False),(.8,'failure',False),(.8,'success',True)]:
            with self.subTest(confidence=confidence,degree=degree), sqlite3.connect(':memory:') as c:
                c.executescript('create table actors(id,current_location_id); insert into actors values(142,5),(645,5); create table integration_checkpoint(id,day,payload,memory,sha256); create table integration_receipts(key primary key,day,result);')
                c.execute('insert into integration_checkpoint values(1,7,?,?,?)',(json.dumps({'location':5}),b'm',sha(b'm'))); c.commit()
                calls=[]
                belief=N(ensure_claim=lambda *a: calls.append('claim') or 1,add_claim_evidence=lambda *a,**k:2,observe_claim=lambda *a:N(as_dict=lambda:{'stance':'accepts'}))
                sim=N(current_day=lambda c:7,SimEvent=lambda *a,**k:None,log_event=lambda *a:3)
                def evaluate(state,check,context):
                    self.assertEqual((state['worldSeed'],context,check['roll']['equation']),(0,5,'1d20+8')); return {'degree':degree,'roll':15}
                before=digest(c); c.execute('begin immediate')
                result,s,h=identity_review(c,{'reports':[{'identity_confidence':confidence}]},1,sim,belief,evaluate,lambda s,a,seed:seed)
                self.assertEqual(bool(calls),expected); self.assertFalse(result['cause_proven']); self.assertEqual(h,sha(b'm')); self.assertEqual(json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]),s)
                c.rollback(); self.assertEqual(digest(c),before)

# Social refresh
class Recognizer:
 def __init__(self,world): self.people=world.town.residents
 def _excavate_rivalries(self):
  return [N(subjects=(a,b)) for a in self.people for b in self.people if a.dislikes(b)]

class SocialRefreshTests(unittest.TestCase):
 def test_projection_and_rollback(self):
  with closing(sqlite3.connect(':memory:')) as c:
   c.executescript('create table relationships(id integer primary key,actor_a_id,actor_b_id,stance,trust default 0,resentment default 0,updated_day default 0); insert into relationships(actor_a_id,actor_b_id,stance) values(1,2,-20),(2,1,-20),(140,645,30); create table actors(id,current_location_id,name default "Character",actor_type default "character",status default "active"); insert into actors(id,current_location_id) values(1,9),(2,9); create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,15034); create table integration_checkpoint(payload); insert into integration_checkpoint values(\'{}\'); create table integration_projection_registry(key,sha256);')
   ns={'StoryRecognizer':Recognizer}; self.assertEqual(recognize(c,ns),[(1,2)])
   result=social_refresh(c,ns); self.assertEqual(result['local_rivalries'],[(1,2)])
   self.assertEqual(json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])['social_refresh_313']['day'],313)
   c.rollback(); self.assertEqual(c.execute('select payload from integration_checkpoint').fetchone()[0],'{}')
   c.execute('update relationships set stance=-30 where actor_a_id=140 and actor_b_id=645'); c.execute('insert into actors(id,current_location_id) values(140,9),(645,9)')
   with self.assertRaises(AssertionError): social_refresh(c,ns)

# Story
class StoryMigrationTest(unittest.TestCase):
    def test_story_packet_delays_extra_cues_and_preserves_supply_narration(self):
        # Exercise canonical packet assembly and cue delivery, not an upstream narrator.
        cues = [{'interaction': i, 'text': f'Observed reply {i}'} for i in (1, 2, 3)]
        news = [{'claim': i, 'text': f'Report {i}'} for i in (4, 5)]
        for cls in (story.StoryScheduler, NewsScheduler):
            with self.subTest(layer=cls.__name__), sqlite3.connect(':memory:') as c:
                c.row_factory = sqlite3.Row
                c.executescript(story.SCHEMA)
                c.executescript("""
                    create table locations(id integer,name text);
                    insert into locations values(1,'Stillwater');
                    create table news_deliveries(actor integer,claim integer,action text,
                        primary key(actor,claim));
                """)
                scheduler = cls.__new__(cls)
                scheduler.clock = lambda c: 480
                scheduler.scene = lambda c, a: {
                    'actor': a, 'location': 1, 'mood': {'pad': [0, 0, 0]},
                    'visible_story_cues': cues,
                    **({'visible_work_reports': news} if cls is NewsScheduler else {})}
                scheduler.turns = SimpleNamespace(
                    build_narration_envelope=lambda _, __, result, post: {
                        'summary': result['summary'], 'post': post},
                    TemplateNarratorProvider=lambda: SimpleNamespace(
                        narrate=lambda envelope: envelope['summary']))
                expected_news = ([[], news[:1], news[1:], []] if cls is NewsScheduler
                                 else [[], [], [], []])
                actions = ('aid:collect', 'market:delivery', 'meal', 'work:deliver:C-0001')
                new_cues = (cues[:2], cues[2:], [], [])
                summaries = (
                    'A ration of existing grain was received from the local employer. No meal has been eaten yet.',
                    'A local seller delivered paid grain to the hungry character; it has not yet been eaten.',
                    'A meal was prepared and eaten.',
                    'The completed work was delivered and the funded wages were paid.',
                )
                for i, selected in enumerate(actions):
                    action = f'test:{i}'
                    result = scheduler.packet(c, action, 1, {
                        'selected': selected, 'outcome': {'status': 'completed'}})
                    self.assertEqual(result['new_cues'], new_cues[i])
                    self.assertEqual(result['news_cues'], expected_news[i])
                    self.assertEqual(result['narration'], summaries[i])
                    packet = json.loads(val(c, 'select packet from story_packets where action=?', (action,)))
                    available = new_cues[i] + expected_news[i]
                    post = packet['narration_envelope']['post']
                    self.assertEqual(post['story_evidence'], available)
                    self.assertEqual(post['attention_cues'], [
                        {'cue_type': 'reminder', 'text': v['text']} for v in available])
                    self.assertLessEqual(len(available), 2)
                self.assertEqual(val(c, 'select count(*) from story_deliveries'), 3)
                self.assertEqual(val(c, 'select count(*) from news_deliveries'),
                                 2 if cls is NewsScheduler else 0)

    def test_cues_require_participation_received_evidence_and_accepted_belief(self):
        scheduler = story.StoryScheduler.__new__(story.StoryScheduler)
        scheduler.clock = lambda c: 480
        with sqlite3.connect(':memory:') as c:
            c.row_factory = sqlite3.Row
            c.executescript("""
                create table story_contacts(interaction integer, actor integer,
                    target integer, claim integer, evidence integer, reply_tick integer);
                create table interactions(id integer, status text);
                create table information_claims(id integer, proposition_text text);
                create table actor_evidence_access(actor_id integer, evidence_id integer,
                    received_day integer);
                create table actor_beliefs(actor_id integer, claim_id integer,
                    confidence real, stance text);
                insert into story_contacts values(7,1,2,8,9,478);
                insert into interactions values(7,'accepted');
                insert into information_claims values(8,'The recipient accepted.');
                insert into actor_evidence_access values(1,9,10),(2,9,11),(3,9,10);
                insert into actor_beliefs values(1,8,1,'accepts'),(2,8,1,'accepts'),
                    (3,8,1,'accepts');
            """)
            before = digest(c)
            self.assertEqual(scheduler.visible_cues(c, 1), [
                {'interaction': 7, 'claim': 8, 'evidence': 9, 'type': 'observed_reply',
                 'confidence': 1, 'text': 'The recipient accepted.'}])
            self.assertEqual(scheduler.visible_cues(c, 2), [])  # Not received yet.
            self.assertEqual(scheduler.visible_cues(c, 3), [])  # Not a participant.
            self.assertEqual(digest(c), before)
            c.execute('update actor_evidence_access set received_day=10 where actor_id=2')
            self.assertEqual(len(scheduler.visible_cues(c, 2)), 1)
            c.execute("update actor_beliefs set stance='rejects' where actor_id=2")
            self.assertEqual(scheduler.visible_cues(c, 2), [])
            c.execute('delete from actor_evidence_access where actor_id=1')
            self.assertEqual(scheduler.visible_cues(c, 1), [])

    def test_pattern_lifecycle_retains_identity_and_is_idempotent(self):
        scheduler = story.StoryScheduler.__new__(story.StoryScheduler)
        tick = 480
        scheduler.clock = lambda c: tick
        key = 'mutual_animosity:1:2'
        pattern = {'kind': 'mutual_animosity', 'subjects': [1, 2],
                   'basis': {'relationships': [{'id': 7}]}}
        scheduler.patterns = lambda c: {key: pattern}
        with sqlite3.connect(':memory:') as c:
            c.row_factory = sqlite3.Row
            c.executescript(story.SCHEMA)
            self.assertEqual(scheduler.refresh_patterns(c), {'recognized': 1})
            before = digest(c)
            self.assertEqual(scheduler.refresh_patterns(c), {})
            self.assertEqual(digest(c), before)
            tick += 1
            pattern['basis']['relationships'][0]['trust'] = -20
            self.assertEqual(scheduler.refresh_patterns(c), {'updated': 1})
            tick += 1
            scheduler.patterns = lambda c: {}
            self.assertEqual(scheduler.refresh_patterns(c), {'resolved': 1})
            self.assertEqual(val(c, 'select status from story_patterns'), 'resolved')
            tick += 1
            scheduler.patterns = lambda c: {key: pattern}
            self.assertEqual(scheduler.refresh_patterns(c), {'reopened': 1})
            self.assertEqual(tuple(c.execute(
                'select id,status,first_tick,changed_tick from story_patterns').fetchone()),
                (key, 'active', 480, 483))
            self.assertEqual(val(c, 'select count(*) from story_pattern_changes'), 4)

    def test_story_cli_refuses_later_layers_before_loading_engines(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'campaign.db'
            with sqlite3.connect(path) as c:
                c.execute('create table supply_config(id integer)')
            prefix = ['--sources', directory, '--db', str(path)]
            for layer in ('supply', 'news'):
                if layer == 'news':
                    with sqlite3.connect(path) as c:
                        c.execute('create table news_config(id integer)')
                with connect(path) as c:
                    before = digest(c)
                for command in (['run', '--prefix', 'probe'], ['step', 'probe'],
                                ['view', '--actor', '1'], ['verify']):
                    with self.subTest(layer=layer, command=command[0]), \
                         patch.object(story, 'StoryScheduler') as scheduler, \
                         contextlib.redirect_stderr(io.StringIO()) as err:
                        with self.assertRaises(SystemExit) as stopped:
                            story.main(prefix + command)
                        self.assertEqual(stopped.exception.code, 2)
                        self.assertIn(f'--layer {layer}', err.getvalue())
                        scheduler.assert_not_called()
                        with connect(path) as c:
                            self.assertEqual(digest(c), before)

if __name__ == "__main__":
    unittest.main()
