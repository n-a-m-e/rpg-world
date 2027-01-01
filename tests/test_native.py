"""Routine native verification."""
import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tests import native
import subprocess
import sys
from tests.scenarios import replay as replay
from tests.scenarios import scheduler_replay_digest
from rpg_world.state import connect,digest,dump,gameplay_digest,integrity,row,val

# Native replay
class NativeReplayTest(unittest.TestCase):
    def assert_verifier_isolated(self, profile, report=None, expected_message=None):
        # Test only wrapper isolation; the explicit native verifier exercises
        # the actual historical campaign, not this artificial fixture.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base, db, result = (root / name for name in
                                ('parent.db', 'continuation.db', 'report.json'))
            for path, tick in ((base, 40), (db, 44)):
                with sqlite3.connect(path) as c:
                    c.execute('create table clock(tick integer)')
                    c.execute('insert into clock values(?)', (tick,))
            before = {p: p.read_bytes() for p in (base, db)}
            if report is None:
                report = {'tests': ['wrapper fixture only'], 'passed': 1}
            if expected_message is None:
                expected_message = 'ALL 1 CHECKS PASSED'

            def mutate_copies(args):
                for source, copy in ((base, args.base), (db, args.db)):
                    self.assertNotEqual(source, Path(copy))
                    with sqlite3.connect(copy) as c:
                        c.execute('update clock set tick=tick+1')
                return report

            with patch.object(native, 'check_' + profile,
                              side_effect=mutate_copies) as checks, \
                 contextlib.redirect_stdout(io.StringIO()) as stdout:
                native.main(profile, ['--sources', directory, '--base', str(base),
                                    '--db', str(db), '--results', str(result)])
            checks.assert_called_once()
            self.assertEqual(stdout.getvalue().strip(), expected_message)
            self.assertEqual(json.loads(result.read_text()), report)
            self.assertEqual(result.read_text(), json.dumps(report, indent=2,
                                                            sort_keys=profile != 'work'))
            self.assertEqual({p: p.read_bytes() for p in (base, db)}, before)

            # An alias of either input must not be opened as the output report.
            hardlink = root / 'input-alias.db'
            hardlink.hardlink_to(base)
            for invalid in (base, db, hardlink):
                with self.subTest(invalid=invalid), \
                     patch.object(native, 'check_' + profile) as checks, \
                     contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as stopped:
                        native.main(profile, ['--sources', directory, '--base', str(base),
                                            '--db', str(db), '--results', str(invalid)])
                    self.assertEqual(stopped.exception.code, 2)
                    checks.assert_not_called()
            self.assertEqual({p: p.read_bytes() for p in (base, db)}, before)

            for invalid in (base, root / 'missing.db'):
                with self.subTest(invalid=invalid), \
                     patch.object(native, 'check_' + profile) as checks, \
                     contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as stopped:
                        native.main(profile, ['--sources', directory, '--base', str(base),
                                       '--db', str(invalid), '--results', str(result)])
                    self.assertEqual(stopped.exception.code, 2)
                    checks.assert_not_called()
            self.assertEqual(json.loads(result.read_text()), report)
            self.assertEqual({p: p.read_bytes() for p in (base, db)}, before)

    def test_native_supply_verifier_isolated(self):
        self.assert_verifier_isolated('supply')

    def test_native_story_verifier_isolated(self):
        self.assert_verifier_isolated('story')

    def test_native_news_verifier_isolated(self):
        self.assert_verifier_isolated('news')

    def test_native_work_verifier_isolated(self):
        # The historical work verifier uses a different report schema and
        # summary line, and does not include a separate "passed" field.
        self.assert_verifier_isolated(
            'work',
            report={'parent_digest': 'parent', 'final_digest': 'example',
                    'tests': ['wrapper fixture only']},
            expected_message='PASS 1 checks; final example')

# Recovered replay profiles
BASE="""
create table locations(id integer primary key,parent_location_id integer,notes text);
insert into locations values(1,null,'{}'),(10,1,'{"rooms":[{"x":1}]}');
create table actors(id integer primary key,current_location_id integer);
insert into actors values(142,1),(645,1),(140,1);
"""
EXPLORE="""
create table explore_position(actor integer);
create table explore_runs(id text primary key,request text,result text);
create table explore_stages(run text);
create table explore_rooms(id integer);
create table explore_objects(id integer);
create table explore_maps(run text);
create table explore_reports(id text primary key,claim integer);
create table explore_objectives(id text primary key,status text);
create table explore_checks(run text);
create table explore_learning(run text,objective text);
create table explore_visits(run text,actor integer,kind text);
create table actor_evidence_access(actor_id integer,evidence_id integer);
create table claim_evidence(id integer,claim_id integer);
"""


class LoopDouble:
    def __init__(self,sources=None):pass
    def init(self,c):
        c.executescript(EXPLORE);c.commit();return 10
    def save(self,c,name,req,out):
        c.execute('insert into explore_runs values(?,?,?)',(name,dump(req),dump(out)))
        return out
    def duplicate(self,c,name,req):
        old=row(c,'select request,result from explore_runs where id=?',(name,))
        if old:
            if old[0]!=dump(req):raise ValueError('Conflicting request')
            return json.loads(old[1])
    def verified(self,c,name,oid,correct=True,value=.8):
        c.execute('update explore_objectives set status=? where id=?',('confirmed' if correct else 'contradicted',oid))
        c.execute('insert into explore_checks values(?)',(name,))
        c.execute('insert into explore_learning values(?,?)',(name,oid))
        c.execute("insert into explore_visits values(?,645,'verification')",(name,))
        return dict(status='confirmed' if correct else 'contradicted',objective=oid,
            reported=[1] if correct else [2],actual=[1],check={'location':10},
            belief={'stance':'accepts' if correct else 'rejects'},source_value=value)
    def run(self,c,name,source,recipient,site,**kw):
        old=self.duplicate(c,name,kw)
        if old:return old
        if val(c,"select json_extract(notes,'$.rooms[0].x') from locations where id=10")!=1:raise ValueError('World layout changed')
        if kw.get('target')==2:return self.save(c,name,kw,{'status':'source_blocked'})
        oid='obj:'+name
        c.execute("insert into explore_objectives values(?,'pending')",(oid,))
        c.execute('insert into explore_reports values(?,1)',(name,))
        c.execute("insert into explore_visits values(?,142,'firsthand')",(name,))
        if kw.get('skill')==1:
            c.execute('insert into explore_checks values(?)',(name,))
            out=dict(status='challenge_failed',objective=oid)
        elif kw.get('close'):out=dict(status='access_blocked',objective=oid)
        elif kw.get('rest'):out=dict(status='deferred',objective=oid,selected='rest')
        else:
            out=self.verified(c,name,oid,value=.6 if name=='third' else .8)
            if name=='third':out.update(previous_source_value=.4,report_confidence=.5)
        return self.save(c,name,kw,out)
    def retry(self,c,name,oid,**kw):
        req=dict(oid=oid,**kw);old=self.duplicate(c,name,req)
        if old:return old
        correct=name!='second-retry'
        return self.save(c,name,req,self.verified(c,name,oid,correct,.8 if correct else .4))


class SchedulerDouble:
    def __init__(self,sources=None):self.sim=self
    def install(self,c):
        parent=digest(c)
        c.executescript("""
        create table sched_config(parent_checksum text);
        create table sched_actions(id text primary key,tick_before integer,result text);
        create table sched_learning(action text);
        create table sched_economy_journal(action text);
        create table sched_perceptions(action text);
        create table sched_clock_events(tick integer);
        create table sched_roster(actor integer,observed_tick integer);
        insert into sched_roster values(142,0),(645,0);
        create table clock(tick integer);
        insert into clock values(0);
        create table merchant_trade_contracts(id integer primary key,status text);
        """)
        c.execute('insert into sched_config values(?)',(parent,));c.commit()
    def clock(self,c):return val(c,'select tick from clock')
    def current_day(self,c):return self.clock(c)//48
    def accounts(self,c):return {142:{'enterprise':1},645:{'enterprise':2}}
    def check(self,c):
        integrity(c)
        assert all(t==self.clock(c) for t, in c.execute('select observed_tick from sched_roster'))
    def action_receipt(self,c,ident):
        return json.loads(val(c,'select result from sched_actions where id=?',(ident,)))
    def simulate_tick(self,c):
        assert c.in_transaction
        opening=self.clock(c);actor=645 if opening in (3,5) else 142
        ident=f'frontier:{opening}:{actor}';selected='sleep';out={'status':'completed'}
        if opening==0:
            selected='old';out=dict(status='challenge_failed',objective='old')
        elif opening==1:
            selected='old';out=dict(status='confirmed',objective='old')
        elif opening in (2,4):
            oid='verify:'+ident
            c.execute("insert into explore_objectives values(?,'pending')",(oid,))
            selected='survey';out=dict(status='objective_created',objective=oid,recipient=645)
        elif opening in (3,5):
            selected=f'verify:frontier:{opening-1}:142'
            out=dict(status='confirmed',objective=selected)
        elif opening==6:
            selected='meal'
            c.execute("insert into merchant_trade_contracts values(1,'fulfilled')")
            c.execute('insert into sched_economy_journal values(?)',(ident,))
            out.update(chain=[dict(recipe='purchase',native_contract=1,external_supplier={'enterprise':999}),
                              dict(recipe='prepare')],coin_conserved=True,food_consumed=1)
        elif opening in (7,8):
            selected='family';c.execute('insert into sched_perceptions values(?)',(ident,))
        if out['status']=='confirmed':
            c.execute("update explore_objectives set status='confirmed' where id=?",(selected,))
            c.execute('insert into explore_learning values(?,?)',('scheduler:'+ident,selected))
        old_tick=opening;tick=old_tick+1
        if tick//48>old_tick//48:c.execute('insert into sched_clock_events values(?)',(tick,))
        c.execute('update clock set tick=?',(tick,))
        c.execute('update sched_roster set observed_tick=?',(tick,))
        c.execute('insert into sched_learning values(?)',(ident,))
        result=dict(id=ident,actor=actor,selected=selected,outcome=out)
        c.execute('insert into sched_actions values(?,?,?)',(ident,opening,dump(result)))


class RecoveredReplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.sources=self.root/'sources';self.sources.mkdir()
        self.provenance={}
        for pattern,suffix in {**replay.LOOP_SOURCES,'questless-*':'src'}.items():
            name=pattern.replace('*','fixture')
            (self.sources/name/suffix).mkdir(parents=True)
            self.provenance[name]={'revision':'a'*40}
    def base(self,scheduler=False):
        path=self.root/'base.db'
        with contextlib.closing(connect(path)) as c,c:
            c.executescript(BASE)
            if scheduler:
                c.executescript(EXPLORE)
                c.execute("insert into explore_runs values('previous','{}','historic bytes')")
                c.execute("insert into explore_objectives values('old','pending')")
        return path
    @staticmethod
    def fresh(profile,sources,db):
        script="from rpg_world.state import connect,digest; import json,sys; c=connect(sys.argv[1]); print(json.dumps({'digest':digest(c)}))"
        return json.loads(subprocess.check_output([sys.executable,'-c',script,str(db)],cwd=replay.ROOT,text=True))
    def test_full_loop_harness_and_source_protection(self):
        base=self.base();raw=base.read_bytes();outdir=self.root/'loop'
        with patch.object(replay,'Loop',LoopDouble),patch.object(replay,'fresh_verify',self.fresh),contextlib.redirect_stdout(io.StringIO()):
            out=replay.run_replay('loop',self.sources,base,outdir,self.provenance)
        self.assertEqual([x['status'] for x in out['results']],['confirmed','challenge_failed','contradicted','confirmed','access_blocked','confirmed','deferred'])
        self.assertEqual(out['pending_objectives'],[{'id':'obj:deferred','status':'pending'}])
        self.assertEqual(out['counts']['explore_runs'],7)
        self.assertEqual(base.read_bytes(),raw)
        self.assertEqual(json.loads((outdir/'results.json').read_text()),out)
        manifest=json.loads((outdir/'source-manifest.json').read_text())
        self.assertFalse(manifest['verified']);self.assertEqual(len(manifest['declared_sources']),12)
    def test_failed_loop_cannot_leak_learning(self):
        class Leak(LoopDouble):
            def run(self,c,name,*args,**kw):
                result=super().run(c,name,*args,**kw)
                if name=='second':c.execute("insert into explore_learning values('second','obj:second')")
                return result
        base=self.base()
        with contextlib.closing(connect(base)) as c:
            with self.assertRaisesRegex(AssertionError,'no verification knowledge'):
                replay.loop_checks(c,Leak())
    def test_full_scheduler_harness_and_actual_uncommitted_process_death(self):
        base=self.base(True);raw=base.read_bytes();outdir=self.root/'scheduler'
        # Redirect only the native crash process to the synthetic factory: real SQLite,
        # real subprocess death, no replacement for journal recovery.
        actual_run=subprocess.run
        def crash_command(args,**kwargs):
            self.assertIn('--crash-child',args)
            script="import sys; from tests.scenarios.replay import crash_scheduler; from tests.test_native import SchedulerDouble; crash_scheduler(sys.argv[1],sys.argv[2],SchedulerDouble)"
            return actual_run([sys.executable,'-c',script,str(self.sources),args[-1]],**kwargs)
        with patch.object(replay,'Scheduler',SchedulerDouble),patch.object(replay,'fresh_verify',self.fresh),patch.object(replay.subprocess,'run',crash_command),contextlib.redirect_stdout(io.StringIO()):
            # check_output normally calls run, so use an independently created process for the fresh check.
            with patch.object(replay,'fresh_verify',lambda p,s,d: self.fresh_via_popen(d)):
                out=replay.run_replay('scheduler',self.sources,base,outdir,self.provenance)
        self.assertEqual(len(out['results']),3*48);self.assertEqual(out['summary']['market_contracts'],1)
        self.assertEqual(out['summary']['external_market_contracts'],1)
        self.assertEqual(out['summary']['day'],3)
        self.assertIn('SQLite crash recovery restored exact checkpoint',out['checks'])
        self.assertEqual(base.read_bytes(),raw)
    @staticmethod
    def fresh_via_popen(db):
        script="import sys,json; from rpg_world.state import connect,digest; print(json.dumps({'digest':digest(connect(sys.argv[1]))}))"
        with subprocess.Popen([sys.executable,'-c',script,str(db)],cwd=replay.ROOT,stdout=subprocess.PIPE,text=True) as proc:
            stdout,_=proc.communicate()
            if proc.returncode:raise RuntimeError('Synthetic fresh process failed')
            return json.loads(stdout)
    def test_source_manifest_gate_and_historical_audit_mask(self):
        base=self.base()
        with patch.object(replay,'Loop') as factory:
            with self.assertRaisesRegex(ValueError,'Missing declared'):
                replay.run_replay('loop',self.sources,base,self.root/'bad',{})
            factory.assert_not_called()
        with contextlib.closing(connect(base)) as c:
            c.executescript("create table interactions(id integer,t text); insert into interactions values(1,'2026-01-01 01:02:03');")
            h=gameplay_digest(c);strict=scheduler_replay_digest(c)
            c.execute("update interactions set t='2026-01-02 01:02:03'")
            self.assertEqual(gameplay_digest(c),h)
            self.assertNotEqual(scheduler_replay_digest(c),strict)

    def test_canonical_worker_layout_and_access_contract(self):
        def write(name,code):
            p=self.sources/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(code)
        write('autonomous_world-fixture/game/systems/interior_gen.py',"""
from dataclasses import dataclass
@dataclass
class Layout:
    name:str
    rooms:list
    seed:int
    residents:int
def generate_realistic_interior(kind,name,seed,num_residents):
    assert kind=='tavern'
    return Layout(name,[dict(x=0,y=0,w=3,h=3,room_type='common_room'),dict(x=3,y=0,w=3,h=3,room_type='staff')],seed,num_residents)
""")
        write('bakerrrr-fixture/engine/ecs.py','class ECS: pass\n')
        write('bakerrrr-fixture/game/property_access.py',"""
from dataclasses import dataclass
@dataclass
class Access:
    permitted:bool
    room_kind:str
    hour:int
def evaluate_property_access(sim,actor,prop,x,y,z):
    room=sim.structure_at(x,y,z)
    assert room['building_id']==prop['id'] and room['floor']==0
    return Access(actor==prop['owner'] or room['room_kind']=='common_room',room['room_kind'],sim.world_traits['clock']['start_hour'])
""")
        script=replay.ROOT/'rpg_world/upstream.py'
        def call(mode,payload):
            return json.loads(subprocess.check_output([sys.executable,str(script),str(self.sources),mode],input=json.dumps(payload),text=True))
        layout=call('layout',{'name':'Test tavern','seed':7})
        self.assertEqual(layout,dict(name='Test tavern',seed=7,residents=6,rooms=[
            dict(x=0,y=0,w=3,h=3,room_type='common_room'),
            dict(x=3,y=0,w=3,h=3,room_type='staff'),
        ]))
        access=dict(layout=layout,prop={'id':17,'owner':142},actor=645,hour=12)
        visitor=[dict(room=0,permitted=True,room_kind='common_room',hour=12),
                 dict(room=1,permitted=False,room_kind='staff',hour=12)]
        owner=[visitor[0],{**visitor[1],'permitted':True}]
        self.assertEqual(call('access',access),visitor)
        self.assertEqual(call('access',{**access,'actor':142}),owner)
        self.assertEqual(call('access',{**access,'actors':[645,142]}),
            [dict(actor=645,**x) for x in visitor]+[dict(actor=142,**x) for x in owner])

if __name__ == "__main__":
    unittest.main()
