"""Synthetic regressions for the historical council, consent and expedition chains."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
import unittest
from collections import Counter

from migration.consolidated.quest_lifecycle import council_procurement,verify_council
from migration.consolidated.witness_inference import mission_policy
from migration.consolidated.loom_checks import expedition,skill_sweep
from migration.consolidated.trade_preferences import joint_procurement
from rpg_world.state import sha,digest

ROOT=Path(__file__).resolve().parents[1]/'migration/consolidated'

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
        create table integration_clock(day,tick);insert into integration_clock values(301,14450);
        create table integration_aeon(tick,snapshot,sha256);
        create table integration_projection_registry(key,sha256);
        create table integration_receipts(event_key primary key,day,result);
        """)
        payload={'day306_projection':{'followup_inference':{'claim':48,'identity_verified':False}},
                 'current_projection':{},'protected':{'fixed':True}}
        c.execute('update integration_checkpoint set payload=?',(json.dumps(payload),))
        c.execute('insert into integration_projection_registry values(?,?)',('protected',sha(json.dumps(payload['protected'],sort_keys=True))))
        m={'is_active':False,'rewards':{'intel_gathered':True},'target_entity_id':None,'description':'Review claim 48'}
        def set_mission(m):
            raw=json.dumps({'missions':{'1':m}});c.execute('delete from integration_aeon')
            c.execute('insert into integration_aeon values(14450,?,?)',(raw,sha(raw)))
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
        self.assertEqual(c.execute('select tick from integration_clock').fetchone()[0],14450)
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
            def run(*args):
                x=subprocess.run([sys.executable,str(ROOT/'exploration_worker.py'),*args,'--source-root',str(p)],capture_output=True,text=True)
                self.assertEqual(x.returncode,0,x.stderr);return json.loads(x.stdout)
            self.assertEqual(run('spy','5')['actor'],99)
            self.assertEqual(run('spy','1','--spy-profile','council')['actor'],142)
            self.assertEqual(run('vote','142','645','140','yes','yes','no'),'adopted')
            self.assertEqual(run('vote','142','645','140','no','yes','no'),'rejected')


class Memory:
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
                with c:r=expedition(c,actors,p,p,sim,Memory,N(POSITIVE='positive',NEGATIVE='negative'),evaluate,context)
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
                                    Memory,lambda ch,w,a:dict(score=ch['activity_preferences'][a['action_type']]))
                self.assertEqual(r['day'],138)
                self.assertEqual(len(observe),2 if branch=='full' else 0)
                self.assertEqual(r['contracts'],['fulfilled','fulfilled'] if branch=='full' else [])
                self.assertEqual(sum(x[1] for x in r['cash']),60)
                self.assertEqual(sum(x[1] for x in r['stocks']),10)
                self.assertEqual(r['choices'][645],'cooperate' if branch=='full' else 'family')
                c.rollback()

if __name__=='__main__':unittest.main()
