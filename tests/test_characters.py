"""Routine characters verification."""
from tests.scenarios import scenario_command
import unittest
from unittest.mock import Mock
from rpg_world.characters import observe_historical_search
from rpg_world.characters import observe_historical_social_response
from types import SimpleNamespace
from rpg_world.characters import historical_social_scores
import time
from rpg_world.characters import learning_clock
from rpg_world.characters import preparation_scores
import sqlite3
from rpg_world.characters import persist_memory
from rpg_world.state import sha
import tempfile
from pathlib import Path
from rpg_world.characters import restore_memory
from rpg_world.characters import score_named_actions
import json
from tests.scenarios.social import learn
from rpg_world.state import digest
from rpg_world.characters import historical_procurement_scores
from rpg_world.characters import weighted_expectation
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
from tests.scenarios.meal_execution import family_duty,family_feedback
from tests.scenarios.checkpoint import social_projection,social_candidates,social_candidate_probe,social_profile_state,aeon_pending
from tests.scenarios.investigation import policy_gate

# Historical search
class HistoricalSearchTests(unittest.TestCase):
    def test_source_and_outcome(self):
        v=Mock()
        for source,found in [(99,True),(198,False)]:
            m=Mock()
            m.observe.return_value.predicted_value=.73
            self.assertEqual(observe_historical_search(m,source,found,v),.73)
            m.observe.assert_called_once_with(event_type='social',event_signature=f'lead:{source}',outcome_type='result',outcome_signature='search_found',outcome_valence=v.POSITIVE if found else v.NEGATIVE,delta_seconds=1.)

    def test_failure_propagates(self):
        m=Mock()
        m.observe.side_effect=RuntimeError('failed')
        with self.assertRaisesRegex(RuntimeError,'failed'):
            observe_historical_search(m,99,True,Mock())

# Historical social response
class SocialResponseTests(unittest.TestCase):
    def test_recipient_and_status(self):
        v = Mock()
        for status in ('accepted', 'rejected', 'declined', 'refused'):
            with self.subTest(status=status):
                m = Mock()
                observe_historical_social_response(m,v,status,42)
                m.observe.assert_called_once_with('action','socialize:42','result','response',v.POSITIVE if status=='accepted' else v.NEGATIVE,1.)

    def test_global(self):
        m,v=Mock(),Mock()
        observe_historical_social_response(m,v,'accepted',42,recipient=False)
        m.observe.assert_called_once_with('action','socialize','result','response',v.POSITIVE,1.)

    def test_unresolved(self):
        m=Mock()
        with self.assertRaises(ValueError):
            observe_historical_social_response(m,Mock(),'pending',42)
        m.observe.assert_not_called()

# Historical social scores
class SocialScores(unittest.TestCase):
    def run_scores(self, recipient=True, learned=True, include=True, utilities=(1,1,2)):
        keys=[]; calls=[]
        def links(key):
            keys.append(key)
            return [SimpleNamespace(predicted_value=.8)] if key.endswith(':2') else []
        def score(ch,world,action):
            calls.append((dict(ch['activity_preferences']),world,action))
            return {'score':1}
        opts=[dict(candidate_key=k,action_kind=kind,target_actor_id=t,utility_hint=u) for k,kind,t,u in zip('zab',('hold_position','social_request','socialize'),(None,2,3),utilities)]
        result=historical_social_scores(score,lambda:{'day':3,'hour':10},opts,dict(stamina_capacity=80,functional_capacity=90),SimpleNamespace(get_links_for_event=links),recipient=recipient,learned=learned,include_expectation=include)
        return result,keys,calls
    def test_recipient(self):
        (rows,choice),keys,calls=self.run_scores()
        self.assertEqual(keys,['socialize:None','socialize:2','socialize:3'])
        self.assertEqual(choice['key'],'b')
        self.assertEqual(rows[1]['recipient_expectation'],.8)
        self.assertEqual(calls[1][0],{'socialize':80})
        self.assertEqual(calls[1][2]['satisfies'],{'safety':40,'connection':20})
        self.assertIsNot(calls[0][1],calls[1][1])
    def test_neutral_and_ties(self):
        (rows,choice),keys,calls=self.run_scores(False,False,False,(1,1,1))
        self.assertEqual(choice['key'],'z')
        self.assertEqual(keys,['socialize']*3)
        self.assertTrue(all('recipient_expectation' not in r for r in rows))
        self.assertTrue(all(c[0]=={'socialize':50} for c in calls))

# Learning clock
class LearningClockTests(unittest.TestCase):
    def test_coherent_clock(self):
        with learning_clock(123.5):
            self.assertEqual(time.time(), 123.5)
            self.assertEqual(time.time_ns(), 123500000000)

    def test_both_and_exception_cleanup(self):
        original = time.time, time.time_ns
        with self.assertRaisesRegex(ValueError, 'failure'):
            with learning_clock(123.5):
                self.assertEqual(time.time(), 123.5)
                self.assertEqual(time.time_ns(), 123500000000)
                raise ValueError('failure')
        self.assertEqual((time.time, time.time_ns), original)

    def test_nested_clocks(self):
        with learning_clock(42):
            with learning_clock(0):
                self.assertEqual(time.time(), 0)
                self.assertEqual(time.time_ns(), 0)
            self.assertEqual(time.time(), 42)
            self.assertEqual(time.time_ns(),42000000000)

# Meal scores
class MealScoresTest(unittest.TestCase):
    def test_historical_profiles(self):
        for profile in ('306','307','308','feedback','scarcity','purchase-close'):
            with self.subTest(profile=profile):
                calls=[]
                def score(character, clock, action):
                    calls.append((character,clock,action))
                    return {'score': 2 if action['name']=='prepare' else 1}
                hour=0 if profile in ('306','feedback') else .5
                names=('prepare','alternative') if profile=='feedback' else ('prepare',)
                result=preparation_scores(score,{'actor':645},307,hour,names=names)
                self.assertEqual(result,{'prepare':2,'alternative':1} if profile=='feedback' else {'prepare':2})
                for character,clock,action in calls:
                    self.assertEqual(character,{'actor':645})
                    self.assertEqual(clock,{'day':307,'hour':0 if profile in ('306','feedback') else .5})
                    self.assertEqual(action['satisfies'],{'hunger':23})
                    self.assertEqual(action['name'],action['action_type'])

# Memory persist
class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.executescript('create table explore_memory(actor integer primary key,memory blob,sha256 text);')
    def test_runtime_upsert_and_rollback(self):
        c=self.c
        self.assertEqual(persist_memory(c,1,b'a'),sha(b'a'))
        persist_memory(c,2,b'b'); c.commit()
        persist_memory(c,1,b'c')
        self.assertEqual(c.execute('select memory from explore_memory order by actor').fetchall(),[(b'c',),(b'b',)])
        c.rollback()
        self.assertEqual(c.execute('select memory from explore_memory where actor=1').fetchone(),(b'a',))
    def test_canonical_memory_has_one_row_per_actor(self):
        c=self.c
        self.assertEqual(persist_memory(c,1,b'a'),sha(b'a'))
        persist_memory(c,1,b'b')
        persist_memory(c,2,b'c')
        self.assertEqual(c.execute('select * from explore_memory order by actor').fetchall(),
                         [(1,b'b',sha(b'b')),(2,b'c',sha(b'c'))])
    def test_invalid_mode(self):
        before=list(self.c.iterdump())
        with self.assertRaises(TypeError):
            persist_memory(self.c,1,b'a',mode='replace')
        self.assertEqual(list(self.c.iterdump()),before)

# Memory restore
class RestoreMemory:
    def load(self, path, *, apply_decay):
        self.blob = Path(path).read_bytes()
        self.decay = apply_decay

class RestoreTests(unittest.TestCase):
    def test_restore(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'memory.json'
            blob = b'{"saved_at":123}'
            n = restore_memory(RestoreMemory, (blob, sha(blob)), p)
            self.assertEqual(n.blob, blob)
            self.assertFalse(n.decay)
    def test_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'memory.json'
            with self.assertRaises(AssertionError):
                restore_memory(RestoreMemory, (b'bad', sha(b'good')), p)
            self.assertFalse(p.exists())
    def test_empty(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'memory.json'
            self.assertIsInstance(restore_memory(RestoreMemory, None, p), RestoreMemory)
            self.assertFalse(p.exists())

# Named action scores
class NamedActionScores(unittest.TestCase):
    def test_order_ties_and_fresh_context(self):
        actions=[{'name':'first'},{'name':'second'}]
        character={}; calls=[]
        def score(c,w,a):
            self.assertIs(c,character)
            self.assertEqual(w,{'day':4})
            w['day']=5
            calls.append(a)
            return {'score':2}
        result=score_named_actions(score,character,lambda:{'day':4},actions)
        self.assertEqual(calls,actions)
        self.assertEqual(max(result,key=result.get),'first')
    def test_empty_and_duplicate_names(self):
        self.assertEqual(score_named_actions(None,None,None,[]),{})
        self.assertEqual(score_named_actions(lambda c,w,a:{'score':a['v']},None,dict,[{'name':'x','v':1},{'name':'x','v':2}]),{'x':2})
    def test_failure_propagates(self):
        with self.assertRaises(KeyError):
            score_named_actions(lambda c,w,a:{},None,dict,[{'name':'x'}])

# Outcome learning
class OutcomeMemory:
    def __init__(self): self.link=SimpleNamespace(predicted_value=.7,last_observed=0)
    def load(self,path,apply_decay): self.link.predicted_value=json.loads(Path(path).read_bytes())['value']
    def observe(self,**kw): return self.link
    def get_links_for_event(self,key): return [self.link]
    def save(self,path,overwrite): Path(path).write_text(json.dumps(dict(saved_at=time.time(),value=self.link.predicted_value)))
class TestLearning(unittest.TestCase):
    def test_profiles(self):
        for profile,key in [('exploration','access-roundtrip:47'),('purchase','scarcity-purchase:47')]:
            with self.subTest(profile=profile):
                c=sqlite3.connect(':memory:'); self.addCleanup(c.close)
                c.executescript('create table integration_receipts(event_key,day,result);create table integration_checkpoint(payload text not null);create table explore_memory(actor primary key,memory,sha256);create table integration_learning(receipt primary key,actor,source_tick,expectation,memory_hash);create table civilian_enterprises(id,owner_actor_id);insert into civilian_enterprises values(113,1);')
                c.execute('insert into integration_receipts values(?,?,?)',(key,1,profile)); c.execute('insert into integration_checkpoint values(?)',(json.dumps(dict(access_roundtrip=dict(tick_before=47,tick_after=48,path=[1],return_path=[2],actor=1,site=3),scarcity_purchase=dict(tick=48))),))
                if profile=='purchase':
                    b=b'{"saved_at":100,"value":0.7}'; c.execute('insert into explore_memory values(?,?,?)',(1,b,sha(b)))
                c.commit(); before=digest(c); val=SimpleNamespace(POSITIVE=1)
                self.assertTrue(learn(c,key,profile,OutcomeMemory,val)); trial=digest(c); c.rollback(); self.assertEqual(digest(c),before)
                self.assertTrue(learn(c,key,profile,OutcomeMemory,val)); self.assertEqual(digest(c),trial); self.assertFalse(learn(c,key,profile,OutcomeMemory,val))
                with self.assertRaises(ValueError): learn(c,'missing',profile,OutcomeMemory,val)
                self.assertEqual(digest(c),trial)

# Procurement scores
class ProcurementScores(unittest.TestCase):
    def test_exact_inputs_and_order(self):
        calls=[]
        def score(character, world, action):
            calls.append((character,world,action))
            return {'score': 7 if action['name']=='contract' else 3}
        self.assertEqual(historical_procurement_scores(score,42),{'contract':7,'family':3})
        self.assertEqual([x[2] for x in calls],[{'name':'contract','action_type':'train','satisfies':{'hunger':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}])
        for character,world,_ in calls:
            self.assertEqual(world,{'day':42,'hour':10})
            self.assertEqual(character,{'needs':{'hunger':80,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':57,'family_duty':50},'recent_actions':[]})
    def test_family_wins_rejected(self):
        with self.assertRaises(AssertionError):
            historical_procurement_scores(lambda c,w,a:{'score':int(a['name']=='family')},1)
    def test_tie_preserves_order(self):
        self.assertEqual(historical_procurement_scores(lambda c,w,a:{'score':0},1),{'contract':0,'family':0})

# Weighted expectation
class WeightedExpectationTests(unittest.TestCase):
    def test_direct_results_have_double_weight(self):
        links=[SimpleNamespace(observation_count=2,outcome_type='result',predicted_value=1),SimpleNamespace(observation_count=4,outcome_type='report',predicted_value=0)]
        def lookup(signature):
            self.assertEqual(signature,'mediator:99')
            return links
        self.assertEqual(weighted_expectation(SimpleNamespace(get_links_for_event=lookup),'mediator:99'),.5)

    def test_empty_and_zero_weight(self):
        for links in ([],[SimpleNamespace(observation_count=0,outcome_type='report',predicted_value=1)]):
            self.assertEqual(weighted_expectation(SimpleNamespace(get_links_for_event=lambda _:links),'partner:1'),.5)

    def test_unequal_counts(self):
        links=[SimpleNamespace(observation_count=3,outcome_type='result',predicted_value=.8),SimpleNamespace(observation_count=1,outcome_type='report',predicted_value=.1)]
        self.assertAlmostEqual(weighted_expectation(SimpleNamespace(get_links_for_event=lambda _:links),'partner:2'),4.9/7)

# Family policy candidates
ROOT=Path(__file__).resolve().parents[1]/'tests/scenarios'
RECOGNIZER='''from types import SimpleNamespace as N
class StoryRecognizer:
 def __init__(self,world):self.people=world.town.residents
 def _excavate_rivalries(self):
  return [N(subjects=(a,b)) for a in self.people for b in self.people if a.id<b.id and a.dislikes(b) and b.dislikes(a)]
 def _excavate_asymmetric_friendships(self):
  return [N(subjects=(a,b)) for a in self.people for b in a.friends if a not in b.friends]
'''
ns={};exec(RECOGNIZER,ns);Recognizer=ns['StoryRecognizer']

class FamilyMemory:
    def __init__(self):self.link=N(predicted_value=.7,last_observed=0)
    def load(self,path,apply_decay):
        assert not apply_decay
        self.state=json.loads(Path(path).read_text())
    def get_links_for_event(self,event):
        assert event=='family:140'
        return [self.link]
    def observe(self,**kw):
        self.state.update(observation=kw,observation_time=time.time())
        return self.link
    def save(self,path,overwrite):
        assert overwrite
        self.state.update(saved_at=time.time(),last_observed=self.link.last_observed)
        Path(path).write_text(json.dumps(self.state))

def family_fixture(c):
    c.executescript("""
    create table actors(id primary key,name,current_location_id);
    insert into actors values(645,'Sable',5),(140,'Spouse',5),(142,'Observer',8),(44,'Remote',8);
    create table locations(id primary key,name);insert into locations values(5,'Home'),(8,'Town');
    create table kinship_links(actor_a_id,actor_b_id,ended_day);
    insert into kinship_links values(645,140,null),(645,140,null),(645,44,null),(645,142,300);
    create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,15036);
    create table explore_minds(actor integer primary key,payload text not null);
    create table explore_memory(actor primary key,memory,sha256);
    create table integration_checkpoint(payload text not null);
    create table integration_receipts(event_key primary key,day,result);
    """)
    mind=json.dumps({'needs':{'hunger':20,'family_responsibility':80},'recent_actions':[]})
    c.execute('insert into explore_minds values(645,?)',(mind,))
    from tests.fixtures import seed_espionage
    seed_espionage(c,15036,{'missions':{}},[1])
    for actor in (645,140):
        old=json.dumps({'saved_at':100,'actor':actor}).encode()
        c.execute('insert into explore_memory values(?,?,?)',(actor,old,sha(old)))
    s={'current_projection':{'action_tick':15036,'plan_status':'ready'}}
    c.execute('insert into integration_checkpoint values(?)',(json.dumps(s),))
    c.commit()

def score(ch,world,action):
    assert world=={'day':313,'hour':6.0}
    assert ch['name']=='Sable'
    return {'score':ch['needs'][next(iter(action['satisfies']))]}

def resolve(world,ch,action):
    assert action['action_data']=={'satisfies':{'family_responsibility':40}}
    ch['needs']['family_responsibility']-=40
    world['hour']+=3
    return {'duration_hours':3,'result':'completed'}

def recent(ch,world,action,duration):
    ch['recent_actions'].append([world,action,duration])

def worker(mode,payload):
    assert mode=='espionage_progress' and payload=={'snapshot':{'missions':{}},'rng':[1],'tick':15042,'seed':7}
    return {'snapshot':{'missions':{}},'rng':[1],'results':[]}

def perception(mem,*args):mem[args[0]]=list(args[1:])

def relation_fixture(c):
    c.executescript("""
    create table actors(id primary key,current_location_id,name default 'Character',actor_type default 'character',status default 'active');
    insert into actors(id,current_location_id) values(1,8),(2,8),(3,8),(4,9),(5,null),(6,null),(7,8);
    create table relationships(id integer primary key,actor_a_id,actor_b_id,stance,trust default 0,resentment default 0,updated_day default 0);
    insert into relationships(actor_a_id,actor_b_id,stance) values(2,1,-20),(1,2,-20),(3,1,30),(4,3,30),(5,6,-20),(6,5,-20);
    create table explore_clock(id integer primary key check(id=1),tick integer not null);insert into explore_clock values(1,15042);
    """)

class HistoricalFamilyPolicy(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close)
        family_fixture(self.c)

    def test_family_and_feedback_chain(self):
        c=self.c; spouse=c.execute('select memory from explore_memory where actor=140').fetchone()[0]
        with c:
            c.execute('begin immediate');r=family_duty(c,score,resolve,recent,worker)
        self.assertEqual(r['kin'],[[140,'Spouse']])
        self.assertEqual(r['before']['family_responsibility'],80)
        self.assertEqual(r['after']['family_responsibility'],40)
        self.assertEqual(r['tick_after'],15042)
        for table in ('explore_clock','espionage_state'):
            self.assertEqual(c.execute('select tick from '+table).fetchone()[0],15042)
        self.assertEqual(json.loads(c.execute('select payload from explore_minds where actor=645').fetchone()[0])['needs']['family_responsibility'],40)
        before=digest(c)
        with c:self.assertIsNone(family_duty(c,score,resolve,recent,worker))
        self.assertEqual(digest(c),before)
        with c:
            c.execute('begin immediate');res=family_feedback(c,perception,FamilyMemory,N(POSITIVE='positive'))
        self.assertEqual(set(res['perceptions']),{'645','140'})
        self.assertEqual(res['perceptions']['645']['140'],['Spouse','5','Home','unknown','co-location proxy',313,313])
        saved,h=c.execute('select memory,sha256 from explore_memory where actor=645').fetchone()
        self.assertEqual(h,sha(saved));m=json.loads(saved)
        self.assertEqual(m['saved_at'],10900);self.assertEqual(m['last_observed'],10900)
        self.assertEqual(m['observation']['event_signature'],'family:140')
        self.assertEqual(m['observation']['delta_seconds'],10800)
        self.assertEqual(c.execute('select memory from explore_memory where actor=140').fetchone()[0],spouse)
        self.assertEqual(c.execute('select count(*) from integration_receipts').fetchone()[0],2)
        s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
        self.assertEqual(s['current_projection']['plan_status'],'invalidated')
        self.assertEqual(s['family_social_feedback'],res)

    def test_cli_family_crash_recovery_and_duplicate(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);up=p/'upstream'
            for name in ('aevum','aevum/character','aevum/axiom'):
                path=up/name;path.mkdir(parents=True,exist_ok=True);(path/'__init__.py').touch()
            (up/'aevum/character/decision.py').write_text(
                'def score_self_directed_action(ch,w,a):return {"score":ch["needs"][next(iter(a["satisfies"]))]}\n'
                'def record_recent_action(ch,w,a,d):ch["recent_actions"].append([w,a,d])\n')
            (up/'aevum/axiom/resolution.py').write_text(
                'def resolve_self_directed_action(w,ch,a):\n ch["needs"]["family_responsibility"]-=40\n w["hour"]+=3\n return {"duration_hours":3,"result":"completed"}\n')
            from tests.fixtures import synthetic_espionage_source
            synthetic_espionage_source(p)
            source=p/'source.db';dest=p/'world.db';output=p/'result.json'
            with sqlite3.connect(source) as c:family_fixture(c);before=digest(c)
            original=source.read_bytes()
            args=[sys.executable,str(ROOT/'meal_execution.py'),'--profile','family','--source',str(up),
                  '--database',str(dest),'--output',str(output),'--source-root',str(p)]
            crash=subprocess.run(args+['--initialize-from',str(source),'--crash'],capture_output=True,text=True)
            self.assertEqual(crash.returncode,81,crash.stderr)
            self.assertFalse(output.exists())
            with sqlite3.connect(dest) as c:self.assertEqual(digest(c),before)
            replay=subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(replay.returncode,0,replay.stderr)
            self.assertEqual(json.loads(output.read_text())['tick_after'],15042)
            with sqlite3.connect(dest) as c:after=digest(c)
            output.unlink()
            duplicate=subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(duplicate.returncode,0,duplicate.stderr)
            self.assertIn('duplicate no-op',duplicate.stdout)
            with sqlite3.connect(dest) as c:self.assertEqual(digest(c),after)
            self.assertFalse(output.exists())
            self.assertEqual(source.read_bytes(),original)

    def test_family_rejections_rollback(self):
        c=self.c
        for mode in ('no kin','wrong choice','unexpected mission','bad mission checksum'):
            with self.subTest(mode=mode):
                before=digest(c)
                with self.assertRaises(AssertionError),c:
                    c.execute('begin immediate')
                    if mode=='no kin':c.execute('delete from kinship_links')
                    if mode=='bad mission checksum':c.execute("update espionage_state set sha256='bad'")
                    family_duty(c,(lambda *a:{'score':10}) if mode=='wrong choice' else score,resolve,recent,
                                (lambda mode,p:dict(results=[1])) if mode=='unexpected mission' else worker)
                self.assertEqual(digest(c),before)

    def test_feedback_requires_completed_action_and_valid_memory(self):
        c=self.c
        with self.assertRaises(KeyError),c:family_feedback(c,perception,FamilyMemory,N(POSITIVE='positive'))
        with c:
            c.execute('begin immediate');family_duty(c,score,resolve,recent,worker)
        for sql in ("update actors set current_location_id=8 where id=140","update explore_memory set sha256='bad' where actor=645"):
            before=digest(c)
            with self.assertRaises(AssertionError),c:
                c.execute('begin immediate');c.execute(sql);family_feedback(c,perception,FamilyMemory,N(POSITIVE='positive'))
            self.assertEqual(digest(c),before)

    def test_policy_gate_feeds_pending_mission_without_sanction(self):
        c=self.c
        s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
        s['current_projection']['followup_inference']={'identity_verified':False,'claim':48}
        c.execute('update integration_checkpoint set payload=?',(json.dumps(s),));c.commit()
        def vote(ids,votes):
            self.assertEqual(ids,[142,645,140]);self.assertEqual(votes,['no','no','yes']);return 'rejected'
        before=digest(c)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');policy_gate(c,lambda *a:'adopted')
        self.assertEqual(digest(c),before)
        with c:
            c.execute('begin immediate');r=policy_gate(c,vote)
        self.assertFalse(r['sanction_applied']);self.assertEqual(r['claim'],48)
        self.assertEqual(c.execute('select count(*) from integration_receipts').fetchone()[0],1)
        self.assertEqual(c.execute('select tick from explore_clock').fetchone()[0],15036)
        # Use the actual downstream candidate's input contract.
        c.execute('drop table espionage_state');c.commit()
        def assign(mode,payload):
            self.assertEqual(mode,'espionage_progress')
            if 'snapshot' in payload:return dict(snapshot=payload['snapshot'],rng=payload['rng'],results=[])
            self.assertEqual(payload,dict(tick=15036,seed=7,assignment=dict(actor=142,name='Observer',claim=48,duration=7)))
            return dict(snapshot={'missions':{'1':{'is_active':True}}},rng=[7],results=[])
        with c:
            c.execute('begin immediate')
            self.assertIn('missions',aeon_pending(c,assign))
        s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
        self.assertEqual(s['current_projection']['aeon_pending']['claim'],48)
        before=digest(c)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate')
            s['current_projection']['followup_inference']['identity_verified']=True
            c.execute('update integration_checkpoint set payload=?',(json.dumps(s),))
            policy_gate(c,lambda *a:self.fail('must not vote with wrong fixture'))
        self.assertEqual(digest(c),before)


class CurrentSocialProjections(unittest.TestCase):
    def test_projection_direction_and_candidate_gates(self):
        with sqlite3.connect(':memory:') as c:
            relation_fixture(c)
            p=social_projection(c,Recognizer)
            self.assertEqual(p['rivalries'],[(1,2),(5,6)])
            self.assertEqual(p['local_rivalries'],[(1,2)])
            self.assertEqual(p['asymmetric_friendships'],[(3,1),(4,3)])
            from rpg_world.characters import relationship_people
            from rpg_world.state import dump
            people,edges=relationship_people(c)
            self.assertEqual(p['relationship_hash'],sha(dump(list(edges.values()))))
            c.execute('savepoint trust_edge')
            c.execute('update relationships set trust=-20 where actor_a_id=3 and actor_b_id=1')
            self.assertNotIn((3,1),social_projection(c,Recognizer)['asymmetric_friendships'])
            c.execute('rollback to trust_edge');c.execute('release trust_edge')
            cases=social_candidates(c,Recognizer)
            self.assertEqual([x['key'] for x in cases],['friendship_conversation:1:3','friendship_conversation:3:1','mediation:1:2','mediation:2:1'])
            self.assertTrue(all(x['tick']==15042 and x['location']==8 and x['source']==p['relationship_hash'] for x in cases))
            before=digest(c)
            for profile in ('social-projection','social-candidates'):
                r=social_candidate_probe(c,Recognizer,profile)
                self.assertTrue(r['invalidation'] and r['rollback'])
                self.assertEqual(r['projection'],social_profile_state(c,Recognizer,profile))
                self.assertEqual(digest(c),before)
            self.assertEqual(social_projection(c,Recognizer),p)
            from tests.scenarios.expedition import social_preview_actor
            self.assertEqual(social_preview_actor(c,Recognizer),1)
            c.execute('update actors set current_location_id=9 where id=2')
            self.assertNotEqual(social_profile_state(c,Recognizer,'social-candidates'),cases)
            with self.assertRaisesRegex(ValueError,'No current local mediation candidate'): social_preview_actor(c,Recognizer)
            c.rollback()
            self.assertEqual(social_preview_actor(c,Recognizer),1)
            self.assertEqual(digest(c),before)

    def test_actual_cli_fresh_process_and_source_unchanged(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'source.db'
            with sqlite3.connect(source) as c:relation_fixture(c)
            before=source.read_bytes()
            src=p/'recognizer.py';src.write_text(RECOGNIZER)
            marker=p/'restore.log'
            restore=p/'restore.py';restore.write_text('from pathlib import Path\nimport sys\nwith Path('+repr(str(marker))+').open("a") as f:f.write(sys.argv[1]+"\\n")\n')
            for profile in ('social-projection','social-candidates'):
                dest=p/profile
                r=subprocess.run([*scenario_command('cross_refresh'),'--source-root',str(p),
                                  '--output',str(dest),'--fixture',str(source),'--restore',str(restore),
                                  '--recognizer',str(src),'--profile',profile],capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertIn('fresh process projection verified',r.stdout)
                self.assertEqual(source.read_bytes(),before)
                self.assertTrue(json.loads((dest/'results.json').read_text())['rollback'])
                with sqlite3.connect(source) as a, sqlite3.connect(dest/'world.db') as b:
                    self.assertEqual(digest(a),digest(b))
            self.assertEqual(len(marker.read_text().splitlines()),2)

if __name__ == "__main__":
    unittest.main()
