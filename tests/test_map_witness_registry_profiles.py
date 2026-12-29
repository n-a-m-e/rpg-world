"""Synthetic historical map transmission, observation and registry regressions."""
import json
from pathlib import Path
import random
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
import unittest
import uuid

from migration.consolidated.cartography import apply_reports,run_reports,apply_received
from migration.consolidated.objective_knowledge import derive_map_objectives,apply_map_objectives,derive_decision,SCHEMAS,run
from migration.consolidated.cross_refresh import build_registry,inspect_registry,perception_gate,HISTORICAL_GROUPS
from migration.consolidated.witness_inference import record_native_witness,close_observation,investigation_attempt
from rpg_world.state import sha,digest

ROOT=Path(__file__).resolve().parents[1]/'migration/consolidated'
class Rumor:
    def __init__(self,content,sender,xy,rumor_id,confidence_level,timestamp_created):
        self.content=content;self.sender=sender;self.xy=xy;self.id=rumor_id;self.confidence_level=confidence_level
        self.timestamp_created=timestamp_created
    def spread(self,sender,recipient,mutation_chance):
        assert sender==self.sender and mutation_chance==0
        return N(content=self.content,confidence_level=.8,heard_by={sender,recipient},spread_count=1,id=uuid.uuid4())

def maps_fixture(c):
    c.executescript("""
    create table integration_clock(day,tick);insert into integration_clock values(313,15042);
    create table actors(id integer primary key,current_location_id);insert into actors values(142,5),(645,5),(140,5);
    create table integration_interior_maps(id text primary key,actor,payload);
    create table integration_object_knowledge(actor_id,object_id);insert into integration_object_knowledge values(142,'chair');
    create table claims(id integer primary key,key unique,content);
    create table evidence(id integer primary key,claim,kind,summary,reliability,source);
    create table actor_beliefs(actor_id,claim_id,stance,confidence,primary key(actor_id,claim_id));
    create table integration_aevum(actor,day,tick,snapshot,sha256);
    """)
    for i,xy in [('a',[3,4]),('b',[99,98])]:
        c.execute('insert into integration_interior_maps values(?,142,?)',(i,json.dumps(dict(room='134:'+str(1 if i=='a' else 2),recorded=xy))))
    c.execute('insert into integration_aevum values(645,313,15042,?,?)',('{}',sha('{}')))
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
            r=subprocess.run([sys.executable,str(ROOT/'cartography.py'),'reports','--database',str(source),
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
            result=subprocess.run([sys.executable,str(ROOT/'objective_knowledge.py'),'objectives',str(src),str(dest),'--engine-src',str(p),'--restore',str(worker)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(marker.read_text(),'restored');self.assertEqual(src.read_bytes(),original)
            with sqlite3.connect(dest) as c:self.assertEqual(c.execute('select count(*) from integration_map_objectives').fetchone()[0],2)


def registry_fixture(c):
    c.executescript("""
    create table integration_checkpoint(day,payload);
    create table actors(id primary key,name,current_location_id);insert into actors values(142,'Aven',5),(645,'Sable',5);
    create table civilian_enterprises(id primary key,cash,owner_actor_id,location_id);insert into civilian_enterprises values(113,16,645,5),(114,8,142,5);
    create table commercial_stock(enterprise_id,good_id,quantity);insert into commercial_stock values(113,2,9),(114,2,2);
    create table locations(id primary key,name);insert into locations values(5,'Isles'),(12,'Village');
    """)
    payload={key:{'day':300,'value':key} for keys in HISTORICAL_GROUPS.values() for key in keys}
    payload['inferred']=['confirmed'];payload['memory']={'645':{'where':'5','seen_day':139}}
    payload['politics']={'end':302}
    c.execute('insert into integration_checkpoint values(306,?)',(json.dumps(payload),));c.commit()

class RegistryWitness(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close);registry_fixture(self.c)

    def test_registry_historical_payload_verification_and_current_native_facts(self):
        c=self.c
        historical=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
        with c:c.execute('begin immediate');build_registry(c)
        report=inspect_registry(c);self.assertEqual(report['historical_records'],19)
        self.assertEqual(report['current']['balances']['113']['food'],9)
        self.assertEqual(c.execute("select source_day from integration_projection_registry where key='politics'").fetchone()[0],302)
        self.assertIsNone(c.execute("select source_day from integration_projection_registry where key='inferred'").fetchone()[0])
        current=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
        self.assertEqual({k:v for k,v in current.items() if k!='current_projection'},historical)
        c.execute('update commercial_stock set quantity=100 where enterprise_id=113')
        self.assertEqual(inspect_registry(c)['current']['balances']['113']['food'],9) # snapshot, not refresh
        current['purchase']={'new':'invalid'}
        c.execute('update integration_checkpoint set payload=?',(json.dumps(current),))
        with self.assertRaises(AssertionError):inspect_registry(c)

    def test_remote_perception_preserves_previous_knowledge(self):
        c=self.c
        with c:c.execute('begin immediate');build_registry(c)
        s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
        s['current_projection']['investigation']=s['memory'].copy()
        c.execute('update integration_checkpoint set payload=?',(json.dumps(s),));c.commit()
        before=digest(c)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');perception_gate(c)
        self.assertEqual(digest(c),before)
        c.execute('update actors set current_location_id=12 where id=645');c.commit()
        with c:c.execute('begin immediate');r=perception_gate(c)
        self.assertFalse(r['gate']['direct_observation_allowed'])
        self.assertEqual(r['retained_memory'],{'645':{'where':'5','seen_day':139}})
        self.assertEqual(inspect_registry(c)['historical_records'],19)

    def witness_setup(self):
        c=self.c
        with c:c.execute('begin immediate');build_registry(c)
        c.executescript("""
        create table integration_clock(day,tick);insert into integration_clock values(306,14689);
        create table integration_aevum(actor_id,day,tick,snapshot,sha256);
        create table integration_receipts(event_key primary key,day,result);
        """)
        ch=json.dumps({'needs':{'hunger':50}})
        c.execute('insert into integration_aevum values(142,306,14689,?,?)',(ch,sha(ch)))
        s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
        s['current_projection']['investigation']=s['memory'].copy()
        c.execute('update integration_checkpoint set payload=?',(json.dumps(s),));c.commit()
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
        self.assertEqual(c.execute('select tick from integration_clock').fetchone()[0],14691)
        self.assertEqual(c.execute('select count(*) from integration_receipts').fetchone()[0],3)
        self.assertEqual(inspect_registry(c)['historical_records'],19)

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

if __name__=='__main__':unittest.main()
