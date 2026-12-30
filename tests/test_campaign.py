"""Routine campaign verification."""
from rpg_world.characters import actor_memory_record, persist_memory
import json,sqlite3,unittest
from contextlib import closing
from tests.scenarios.checkpoint import aeon_pending,aeon_rng_probe
from rpg_world.state import sha
from rpg_world.information import advance_espionage, read_espionage_state
from tests.fixtures import seed_espionage
from tests.scenarios.checkpoint import aeon_sync
import os
import sys
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch
from tests.scenarios.social import campaign,scaling,select_actor_ids,FIXED_ACTORS
from rpg_world.characters import historical_social_scores
from tests.fixtures import Quest
from rpg_world.state import advance_subday_clock, exploration_time, digest
import time
from tests.scenarios.checkpoint import unified_clock
from tests.scenarios.checkpoint import unified_refresh

# Aeon lifecycle
class Lifecycle(unittest.TestCase):
 def test_lifecycle(self):
  with closing(sqlite3.connect(':memory:')) as c:
   c.executescript('create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,10);create table actors(id,name);insert into actors values(142,"A");create table integration_checkpoint(payload text not null);create table integration_receipts(event_key primary key,day,result);')
   c.execute('insert into integration_checkpoint values(?)',(json.dumps({'current_projection':{'policy_evidence_gate':{'native_tally':'rejected','identity_verified':False,'claim':'x'}}}),));c.commit()
   snapshot={'missions':{'1':{'ends_tick':36000,'is_active':True}}}
   def worker(mode,x):
    self.assertEqual(mode,'espionage_progress')
    if 'assignment' in x:
     self.assertEqual(x['assignment'],dict(actor=142,name='A',claim='x',duration=7))
     return dict(snapshot=snapshot,rng=[1],results=[])
    s=json.loads(json.dumps(x['snapshot']));rng=x.get('rng',[1]);results=[]
    if x['tick']>=20 and s['missions']['1']['is_active']:
     s['missions']['1']['is_active']=False;results=['resolved'];rng=[2]
    return dict(snapshot=s,rng=rng,results=results)
   with c:
    c.execute('begin immediate')
    self.assertEqual(aeon_pending(c,worker),snapshot)
   with c: self.assertIsNone(aeon_pending(c,worker))
   self.assertEqual(read_espionage_state(c),(10,snapshot,[1]))
   before=list(c.iterdump());r=aeon_rng_probe(c,worker);self.assertTrue(r['actual_mission_active']);self.assertEqual(before,list(c.iterdump()))
   c.execute("update espionage_state set sha256='bad'")
   with self.assertRaises(AssertionError):aeon_rng_probe(c,worker)

# Aeon sync
class AeonSyncTest(unittest.TestCase):
 def fixture(self,c):
  c.executescript('create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,9);')
  seed_espionage(c,9,{'missions':{'1':{'is_active':True}}},[1,2])
  advance_subday_clock(c,1,expected_tick=9);c.commit()
 def worker(self,mode,x):
  self.assertEqual(mode,'espionage_progress');self.assertEqual(x['tick'],10);return dict(x,results=[])
 def test_sync_and_guard(self):
  with closing(sqlite3.connect(':memory:')) as c:
   self.fixture(c);c.execute('begin immediate');r=aeon_sync(c,self.worker)
   self.assertTrue(r['mission_active']);self.assertEqual(r['day'],0)
   self.assertEqual(c.execute('select tick from espionage_state').fetchone()[0],10)
   with self.assertRaises(ValueError):advance_espionage(c,self.worker,11,7)
   c.rollback();self.assertEqual(c.execute('select tick from espionage_state').fetchone()[0],9)
 def test_reject_corruption_and_mutation(self):
  with closing(sqlite3.connect(':memory:')) as c:
   self.fixture(c)
   for worker in (lambda mode,x:dict(x,results=[1]),lambda mode,x:dict(x,results=[],rng=[]),lambda mode,x:dict(x,results=[],snapshot={} )):
    c.execute('begin immediate')
    before=digest(c)
    with self.assertRaises(AssertionError):aeon_sync(c,worker)
    self.assertEqual(digest(c),before);c.rollback()
   c.execute("update espionage_state set sha256='bad'")
   with self.assertRaises(AssertionError):aeon_sync(c,self.worker)
   self.assertEqual(c.execute('select tick from espionage_state').fetchone()[0],9)

# Campaign profiles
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
        from tests.scenarios import social as scale_npcs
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
                scale_npcs.scale_npcs_main()
            self.assertEqual(source.read_bytes(),source_before)
            self.assertEqual(os.environ.get('CAERNESS_DB_PATH'),previous)
            self.assertEqual(random.getstate(),rng)
            self.assertEqual(len(list(output.glob('final-*.json'))),100)
            report=json.loads((output/'results.json').read_text())
            self.assertEqual(report['end']-report['start'],90)
            with closing(sqlite3.connect(output/'campaign.db')) as c:
                self.assertEqual(c.execute('select day from calendar').fetchone()[0],report['end'])
                self.assertEqual(c.execute('select count(*) from claims').fetchone()[0],len(self.evidence))

# Clock guard
class ClockGuardTest(unittest.TestCase):
 def test_guard(self):
  with sqlite3.connect(':memory:') as c:
   c.executescript('create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,14690);')
   c.execute('begin immediate')
   before=digest(c)
   for elapsed,expected in [(-1,14690),(46,14690),(1,14689),(True,14690)]:
    with self.assertRaises(ValueError):advance_subday_clock(c,elapsed,expected_tick=expected)
    self.assertEqual(digest(c),before)
   self.assertEqual(advance_subday_clock(c,1,expected_tick=14690),14691)
   self.assertEqual(exploration_time(c),(306,14691))
   c.rollback();self.assertEqual(digest(c),before)

# Unified clock
class UnifiedClockTest(unittest.TestCase):
 def test_clock_and_rollback(self):
  with closing(sqlite3.connect(':memory:')) as c:
   c.executescript('''create table calendar(day);insert into calendar values(3);create table integration_checkpoint(payload text not null); create table explore_memory(actor integer primary key,memory blob not null,sha256 text not null);create table civilian_enterprises(id,cash);insert into civilian_enterprises values(1,20),(2,30);create table commercial_stock(enterprise_id,good_id,quantity);insert into commercial_stock values(1,2,4),(2,2,5);create table actors(id,current_location_id);insert into actors values(142,7),(645,8);''')
   blob=b'{"saved_at": 100}';payload={'trade_fixture':[1,2,0],'memory':{'645':{'seen_day':2}},'day':3}
   c.execute('insert into integration_checkpoint values(?)',(json.dumps(payload),));persist_memory(c,142,blob);c.commit()
   sim=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],advance_connection=lambda c,n:c.execute('update calendar set day=day+?',(n,)))
   def load(path,apply_decay):
    self.assertFalse(apply_decay);self.assertEqual(Path(path).read_bytes(),blob)
   def save(path,overwrite):
    self.assertTrue(overwrite);self.assertEqual(time.time_ns(),86500*10**9);Path(path).write_text(json.dumps({'saved_at':time.time()}))
   args=(sim,N(build_health_packet=lambda c,a:{'functional_capacity':90}),lambda:N(load=load,save=save))
   result=unified_clock(c,*args);self.assertEqual(result['projection']['day'],4);self.assertEqual(result['projection']['observation_day'],2);self.assertEqual(result['projection']['memory_time'],86500)
   day=sim.current_day(c);b,h=actor_memory_record(c,142);self.assertEqual((day,h),(4,sha(b)));self.assertEqual(h,result['memory_hash'])
   c.rollback();self.assertEqual(sim.current_day(c),3);self.assertEqual(actor_memory_record(c,142)[0],blob)
   c.execute("update explore_memory set sha256='bad' where actor=142")
   with self.assertRaises(AssertionError):unified_clock(c,*args)
   self.assertEqual(sim.current_day(c),3)

# Unified refresh
class UnifiedRefreshTest(unittest.TestCase):
 def test_projection_and_corruption(self):
  with closing(sqlite3.connect(':memory:')) as c:
   c.executescript('''create table integration_checkpoint(payload text not null); create table explore_memory(actor integer primary key,memory blob not null,sha256 text not null);create table civilian_enterprises(id,cash);insert into civilian_enterprises values(1,20),(2,30);create table commercial_stock(enterprise_id,good_id,quantity);insert into commercial_stock values(1,2,4),(2,2,5);create table actors(id,current_location_id);insert into actors values(142,7),(645,7);''')
   blob=b'{}'; payload={'trade_fixture':[1,2,0],'memory':{'645':{'seen_day':2}}}
   c.execute('insert into integration_checkpoint values(?)',(json.dumps(payload),));persist_memory(c,142,blob)
   persist_memory(c,645,blob)
   loaded=[]
   def load(path,apply_decay):
    self.assertFalse(apply_decay);loaded.append(Path(path).read_bytes())
   args=(N(current_day=lambda c:3),N(build_health_packet=lambda c,a:{'functional_capacity':90}),lambda:N(load=load),lambda:N(choose=lambda v:{'selected':{'steps':['buy']}}),lambda *a:a,lambda a:{'condition':{},'preferences':{},'competencies':{'recipes':[]},'routine':{}},lambda *a:a)
   a=unified_refresh(c,*args);b=unified_refresh(c,*args)
   self.assertEqual(a,b);self.assertEqual(a['balances'],[20,30,4,5]);self.assertEqual(a['restored_actors'],[142,645]);self.assertEqual(a['knowledge_seen_day'],2);self.assertEqual(loaded,[blob]*4)
   raw=c.execute('select payload from integration_checkpoint').fetchone()[0];self.assertEqual(json.loads(raw)['current_projection'],a)
   c.execute("update explore_memory set sha256='bad'")
   with self.assertRaises(AssertionError):unified_refresh(c,*args)
   self.assertEqual(c.execute('select payload from integration_checkpoint').fetchone()[0],raw)

if __name__ == "__main__":
    unittest.main()
