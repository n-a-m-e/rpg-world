"""Synthetic historical profile tests; native specialists are deliberately injected."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace as N
import unittest

from migration.consolidated.meal_execution import family_duty,family_feedback
from migration.consolidated.cross_refresh import social_projection,social_candidates,social_candidate_probe,verify_social_projection,aeon_pending
from migration.consolidated.witness_inference import policy_gate
from rpg_world.state import sha,digest

ROOT=Path(__file__).resolve().parents[1]/'migration/consolidated'
RECOGNIZER='''from types import SimpleNamespace as N
class StoryRecognizer:
 def __init__(self,world):self.people=world.town.residents
 def _excavate_rivalries(self):
  return [N(subjects=(a,b)) for a in self.people for b in self.people if a.id<b.id and a.dislikes(b) and b.dislikes(a)]
 def _excavate_asymmetric_friendships(self):
  return [N(subjects=(a,b)) for a in self.people for b in a.friends if a not in b.friends]
'''
ns={};exec(RECOGNIZER,ns);Recognizer=ns['StoryRecognizer']

class Memory:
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
    create table integration_clock(day,tick);insert into integration_clock values(313,15036);
    create table integration_aevum(actor,day,tick,snapshot,sha256);
    create table integration_aeon(tick,snapshot,sha256);
    create table integration_aeon_rng(state,sha256);
    create table integration_actor_memory(actor_id primary key,memory,sha256);
    create table integration_checkpoint(payload);
    create table integration_projection_registry(key,sha256);
    create table integration_receipts(event_key primary key,day,result);
    """)
    mind=json.dumps({'needs':{'hunger':20,'family_responsibility':80},'recent_actions':[]})
    c.execute('insert into integration_aevum values(645,313,15036,?,?)',(mind,sha(mind)))
    for t,vals in [('integration_aeon',(15036,'{}',sha('{}'))),('integration_aeon_rng',('[1]',sha('[1]')))]:
        c.execute(f'insert into {t} values('+','.join('?' for _ in vals)+')',vals)
    for actor in (645,140):
        old=json.dumps({'saved_at':100,'actor':actor}).encode()
        c.execute('insert into integration_actor_memory values(?,?,?)',(actor,old,sha(old)))
    s={'current_projection':{'action_tick':15036,'plan_status':'ready'},'immutable':{'keep':True}}
    c.execute('insert into integration_checkpoint values(?)',(json.dumps(s),))
    c.execute('insert into integration_projection_registry values(?,?)',('immutable',sha(json.dumps(s['immutable'],sort_keys=True))))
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

def worker(payload):
    assert payload=={'snapshot':{},'rng':[1],'tick':15042}
    return {'snapshot':{'pending':True},'rng':[1],'results':[]}

def perception(mem,*args):mem[args[0]]=list(args[1:])

def relation_fixture(c):
    c.executescript("""
    create table actors(id primary key,current_location_id);
    insert into actors values(1,8),(2,8),(3,8),(4,9),(5,null),(6,null),(7,8);
    create table relationships(actor_a_id,actor_b_id,stance);
    insert into relationships values(2,1,-20),(1,2,-20),(3,1,30),(4,3,30),(5,6,-20),(6,5,-20);
    create table integration_clock(day,tick);insert into integration_clock values(313,15042);
    """)

class HistoricalFamilyPolicy(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close)
        family_fixture(self.c)

    def test_family_and_feedback_chain(self):
        c=self.c; spouse=c.execute('select memory from integration_actor_memory where actor_id=140').fetchone()[0]
        with c:
            c.execute('begin immediate');r=family_duty(c,score,resolve,recent,worker)
        self.assertEqual(r['kin'],[[140,'Spouse']])
        self.assertEqual(r['before']['family_responsibility'],80)
        self.assertEqual(r['after']['family_responsibility'],40)
        self.assertEqual(r['tick_after'],15042)
        for table in ('integration_clock','integration_aevum','integration_aeon'):
            self.assertEqual(c.execute('select tick from '+table).fetchone()[0],15042)
        before=digest(c)
        with c:self.assertIsNone(family_duty(c,score,resolve,recent,worker))
        self.assertEqual(digest(c),before)
        with c:
            c.execute('begin immediate');res=family_feedback(c,perception,Memory,N(POSITIVE='positive'))
        self.assertEqual(set(res['perceptions']),{'645','140'})
        self.assertEqual(res['perceptions']['645']['140'],['Spouse','5','Home','unknown','co-location proxy',313,313])
        saved,h=c.execute('select memory,sha256 from integration_actor_memory where actor_id=645').fetchone()
        self.assertEqual(h,sha(saved));m=json.loads(saved)
        self.assertEqual(m['saved_at'],10900);self.assertEqual(m['last_observed'],10900)
        self.assertEqual(m['observation']['event_signature'],'family:140')
        self.assertEqual(m['observation']['delta_seconds'],10800)
        self.assertEqual(c.execute('select memory from integration_actor_memory where actor_id=140').fetchone()[0],spouse)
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
            work=p/'worker.py';work.write_text(
                'import sys,json\nx=json.load(sys.stdin)\nassert x["tick"]==15042\nprint(json.dumps(dict(snapshot={"pending":True},rng=x["rng"],results=[])))\n')
            source=p/'source.db';dest=p/'world.db';output=p/'result.json'
            with sqlite3.connect(source) as c:family_fixture(c);before=digest(c)
            original=source.read_bytes()
            args=[sys.executable,str(ROOT/'meal_execution.py'),'--profile','family','--source',str(up),
                  '--database',str(dest),'--output',str(output),'--aeon-worker',str(work)]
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
        for mode in ('no kin','wrong choice','unexpected mission','bad registry'):
            with self.subTest(mode=mode):
                before=digest(c)
                with self.assertRaises(AssertionError),c:
                    c.execute('begin immediate')
                    if mode=='no kin':c.execute('delete from kinship_links')
                    if mode=='bad registry':c.execute("update integration_projection_registry set sha256='bad'")
                    family_duty(c,(lambda *a:{'score':10}) if mode=='wrong choice' else score,resolve,recent,
                                (lambda p:dict(results=[1])) if mode=='unexpected mission' else worker)
                self.assertEqual(digest(c),before)

    def test_feedback_requires_completed_action_and_valid_memory(self):
        c=self.c
        with self.assertRaises(KeyError),c:family_feedback(c,perception,Memory,N(POSITIVE='positive'))
        with c:
            c.execute('begin immediate');family_duty(c,score,resolve,recent,worker)
        for sql in ("update actors set current_location_id=8 where id=140","update integration_actor_memory set sha256='bad' where actor_id=645"):
            before=digest(c)
            with self.assertRaises(AssertionError),c:
                c.execute('begin immediate');c.execute(sql);family_feedback(c,perception,Memory,N(POSITIVE='positive'))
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
        self.assertEqual(c.execute('select tick from integration_clock').fetchone()[0],15036)
        # Use the actual downstream candidate's input contract.
        c.execute('drop table integration_aeon');c.commit()
        def assign(payload):
            if 'snapshot' in payload:return payload['snapshot']
            self.assertEqual(payload,dict(tick=15036,actor=142,name='Observer',claim=48))
            return {'missions':{'1':{'is_active':True}}}
        with c: self.assertIn('missions',aeon_pending(c,assign))
        s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
        self.assertEqual(s['current_projection']['aeon_pending']['claim'],48)
        before=digest(c)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate')
            s['current_projection']['followup_inference']['identity_verified']=True
            c.execute('update integration_checkpoint set payload=?',(json.dumps(s),))
            policy_gate(c,lambda *a:self.fail('must not vote with wrong fixture'))
        self.assertEqual(digest(c),before)


class HistoricalSocialProjections(unittest.TestCase):
    def test_projection_direction_and_candidate_gates(self):
        with sqlite3.connect(':memory:') as c:
            relation_fixture(c)
            p=social_projection(c,Recognizer)
            self.assertEqual(p['rivalries'],[(1,2),(5,6)])
            self.assertEqual(p['local_rivalries'],[(1,2)])
            self.assertEqual(p['asymmetric_friendships'],[(3,1),(4,3)])
            self.assertEqual(p['relationship_hash'],sha(json.dumps(c.execute('select * from relationships order by 1,2').fetchall())))
            cases=social_candidates(c,Recognizer)
            self.assertEqual([x['key'] for x in cases],['friendship_conversation:1:3','friendship_conversation:3:1','mediation:1:2','mediation:2:1'])
            self.assertTrue(all(x['tick']==15042 and x['location']==8 and x['source']==p['relationship_hash'] for x in cases))
            for profile in ('social-projection','social-candidates'):
                r=social_candidate_probe(c,Recognizer,profile)
                self.assertTrue(r['invalidation'] and r['rollback'])
                verify_social_projection(c,Recognizer,profile)
            self.assertEqual(social_projection(c,Recognizer),p)
            c.execute('update actors set current_location_id=9 where id=2')
            with self.assertRaises(AssertionError):verify_social_projection(c,Recognizer,'social-candidates')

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
                if profile=='social-candidates':source=p/'social-projection/world.db';before=source.read_bytes()
                r=subprocess.run([sys.executable,str(ROOT/'cross_refresh.py'),'--source-root',str(p),
                                  '--output',str(dest),'--fixture',str(source),'--restore',str(restore),
                                  '--recognizer',str(src),'--profile',profile],capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertIn('fresh process projection verified',r.stdout)
                self.assertEqual(source.read_bytes(),before)
                self.assertTrue(json.loads((dest/'results.json').read_text())['rollback'])
            self.assertEqual(len(marker.read_text().splitlines()),2)

if __name__=='__main__':unittest.main()
