"""Routine upstream verification."""
from tests.scenarios import scenario_command
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from tests.scenarios.verification import (MAIN,EXTRA,CATEGORY,plan_source,
    run_bounded,validate_payload,worker_environment)
from rpg_world.upstream import source
import hashlib
import zipfile
import stat
from tests.scenarios import verification as tools

# Benchmark profiles
ROOT=Path(__file__).resolve().parents[1]
REV='a'*40


def write(root,name,body):
    f=root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(body)



class ProductionWorkerTests(unittest.TestCase):
    def test_worker_timeout_and_failure(self):
        from unittest.mock import patch
        from rpg_world import upstream
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"RPG_WORLD_ENGINE_ENVS":""}):
            root=Path(d)
            script=root/"worker.py"
            with patch.object(upstream,"__file__",str(script)):
                script.write_text("import json,sys; print(json.dumps(json.load(sys.stdin)))")
                self.assertEqual(upstream.run_worker(root,"layout",{"seed":7}),{"seed":7})
                script.write_text("import sys; print('native failure',file=sys.stderr); sys.exit(3)")
                with self.assertRaises(subprocess.CalledProcessError) as failure:
                    upstream.run_worker(root,"layout",{})
                self.assertEqual(failure.exception.returncode,3)
                self.assertIn("native failure",failure.exception.stderr)
                script.write_text("import time; time.sleep(60)")
                with self.assertRaises(subprocess.TimeoutExpired):
                    upstream.run_worker(root,"layout",{},timeout=0.2)

    def test_missing_isolated_environment_fails_closed(self):
        from unittest.mock import patch
        from rpg_world.upstream import run_worker
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"RPG_WORLD_ENGINE_ENVS":d}):
            with self.assertRaisesRegex(RuntimeError,"Offline environment unavailable"):
                run_worker(d,"layout",{})


class BenchmarkProfiles(unittest.TestCase):
    def test_historical_grid_completeness_and_failed_validation(self):
        factors=(1,.7,.4)
        data={
            'aevum':[[h,o,[1,2,3]] for h,o in itertools.product((10,50,90),(0,100))],
            'maxim':[[i,n,.5] for i,n in itertools.product((1,5,10,20,25,30,40),('safe','risky'))],
            'questless':[[f,2] for f in factors],
            'meditrader':[[s,f,2,3] for s,f in itertools.product((1,2,3),factors)],
            'evoforge':[[s,f,{'population':1}] for s,f in itertools.product((1,2,3),(1,.4))],
            'goblets':[[s,p,1,2,3] for s,p in itertools.product((1,2,3),(0,3))],
            'caerness_memory':[1,2,3,4,5],
            'one_plan':[[m,c,s,'work','rest'] for m,c,s in itertools.product((100,1000),(.2,.9),(False,True))],
            'worldseed':[[f,100,90,'sha'] for f in factors],
            'history':[[f,100,90,True] for f in factors],
            'life':[[s,f,{'population':1}] for s,f in itertools.product((1,2,3),(1,.4))]}
        self.assertEqual(set(data),set(MAIN)|set(EXTRA))
        self.assertEqual(len(CATEGORY),19)
        for k,v in data.items():
            with self.subTest(k=k):
                validate_payload(k,v)
                with self.assertRaises(AssertionError):validate_payload(k,v[:-1])
        data['history'][1][-1]=False
        with self.assertRaises(AssertionError):validate_payload('history',data['history'])

    def test_source_ambiguity_and_provenance_gates(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);folder=root/'Aevum-one';folder.mkdir()
            (root/'Aevum-one.zip').write_text('not a checkout')
            with self.assertRaises(ValueError):plan_source(root,'Aevum-*','',{})
            cwd,info=plan_source(root,'Aevum-*','',{folder.name:dict(revision=REV)})
            self.assertEqual(cwd,folder)
            self.assertFalse(info['verified'])
            self.assertEqual(source(root,'Aevum-*'),folder)
            (root/'Aevum-two').mkdir()
            with self.assertRaises(ValueError):plan_source(root,'Aevum-*','',{folder.name:dict(revision=REV)})
            with self.assertRaises(ValueError):source(root,'Aevum-*')

    def test_resource_capture_nonzero_and_timeout(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);env=worker_environment(p)
            self.assertNotIn('CAERNESS_DB_PATH',env)
            r=run_bounded([sys.executable,'-c',"import sys; print('out'); print('err',file=sys.stderr); sys.exit(3)"],
                          p,env,3,p/'stdout',p/'stderr')
            self.assertEqual(r['exit'],3);self.assertFalse(r['timed_out']);self.assertGreater(r['rss_kb'],0)
            self.assertEqual((p/'stdout').read_text(),'out\n');self.assertEqual((p/'stderr').read_text(),'err\n')
            r=run_bounded([sys.executable,'-c',"import time; print('started',flush=True); time.sleep(20)"],
                          p,env,.4,p/'time.log')
            self.assertEqual(r['exit'],124);self.assertTrue(r['timed_out']);self.assertLess(r['seconds'],3)
            self.assertIn('started',(p/'time.log').read_text())

    def test_real_matched_and_extra_subprocesses(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);root=p/'sources';root.mkdir()
            write(root,'Aevum-fixture/src/aevum/character/decision.py',"""
def score_self_directed_action(c,w,a):
    assert w=={'day':1,'hour':10}
    if a['name']=='Paid expedition':assert a['tags']==['risk']
    return {'score':sum(c['needs'][k]*v for k,v in a['satisfies'].items())-c['traits']['rule_obedience']}
""")
            write(root,'Caerness-fixture/engine/memory.py',"""
def retention_days(actor,event,seed):
    assert (actor,event)==(99,'trade-betrayal')
    return seed+1
""")
            write(root,'one-sim-fixture/sim/onesim/agent/plan.py',"""
from types import SimpleNamespace
def compile_day(s,day,weather,bonds_get,seed):
    assert (day,weather,bonds_get,seed)==(2,'clear',None,1)
    return SimpleNamespace(intent_at=lambda t: 'work' if s.scarcity or t==750 else 'rest')
""")
            provenance=p/'provenance.json';provenance.write_text(json.dumps({x.name:dict(revision=REV) for x in root.iterdir()}))
            def run(profile,name,jobs,extra=(),success=True):
                out=p/name
                cmd=[*scenario_command("benchmark_profiles"),'--profile',profile,'--source-root',str(root),'--provenance',str(provenance),'--output',str(out),*extra]
                for j in jobs:cmd.extend(['--job',j])
                r=subprocess.run(cmd,capture_output=True,text=True)
                if success:self.assertEqual(r.returncode,0,r.stderr)
                else:self.assertNotEqual(r.returncode,0)
                return out,json.loads((out/'results.json').read_text()),json.loads(r.stdout)
            out,r,summary=run('matched','match',['aevum','caerness_memory'])
            self.assertEqual(summary['unselected'],5)
            self.assertEqual(r['caerness_memory']['payload'],[2,3,4,5,6])
            self.assertEqual(len(r['aevum']['payload']),6)
            self.assertGreater(r['aevum']['rss_kb'],0)
            self.assertFalse(json.loads((out/'manifest.json').read_text())['complete_selection'])
            prior=out/'results.json';before=prior.read_bytes()
            out,r2,summary=run('extra','extra',['one_plan'],['--prior-results',str(prior)])
            self.assertEqual(len(r2['one_plan']['payload']),8)
            self.assertEqual(r2['aevum'],r['aevum'])
            self.assertEqual(prior.read_bytes(),before)
            self.assertEqual(summary['prior_count'],2)
            self.assertIsNotNone(json.loads((out/'manifest.json').read_text())['prior_results_sha256'])
            # Bad payload and missing checkout are both explicit failures; other selected jobs still run.
            write(root,'Caerness-fixture/engine/memory.py','def retention_days(*args):return None\n')
            out,r,summary=run('matched','failure',['caerness_memory','maxim','aevum'],success=False)
            self.assertIn('validation_error',r['caerness_memory'])
            self.assertIsNone(r['maxim']['exit'])
            self.assertEqual(r['aevum']['exit'],0)
            self.assertEqual(summary['failed'],2)

    def test_category_jobs_capture_logs_and_failure_status(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);root=p/'sources';root.mkdir()
            for module in ('person','relationship','routine'):
                write(root,'talktown-fixture/'+module+'.py',"import os; assert os.environ['SDL_VIDEODRIVER']=='dummy'\n")
            write(root,'civitas-fixture/main.py',"import os; assert os.environ['MPLBACKEND']=='Agg'; print('category ran')\n")
            write(root,'df-llm-fixture/tests/__init__.py','')
            write(root,'df-llm-fixture/tests/run.py',"print('upstream failed'); raise SystemExit(4)\n")
            provenance=p/'provenance.json';provenance.write_text(json.dumps({x.name:dict(revision=REV) for x in root.iterdir()}))
            out=p/'category'
            cmd=[*scenario_command("benchmark_profiles"),'--profile','category','--source-root',str(root),'--provenance',str(provenance),
                 '--output',str(out)]
            for name in ('talktown-master','civitas-main','df-llm-main','MayaSim-master'):cmd.extend(['--job',name])
            r=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(r.returncode,1,r.stderr)
            results=json.loads((out/'results.json').read_text())
            self.assertEqual([x['exit'] for x in results],[0,0,4,None])
            self.assertIn('category ran',results[1]['tail'])
            self.assertIn('upstream failed',(out/'df-llm-main.log').read_text())
            self.assertGreater(results[2]['rss_kb'],0)
            self.assertEqual(json.loads(r.stdout)['failed'],2)

# Qualification tools
class QualificationToolsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.archives=self.root/'archives';self.archives.mkdir()
        self.manifest={}
        self.manifest_path=self.root/'manifest.json'
    def record(self,name):
        raw=(self.archives/name).read_bytes()
        self.manifest[name]=dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
        self.manifest_path.write_text(json.dumps(self.manifest))
        return raw
    def archive(self,name,members):
        with zipfile.ZipFile(self.archives/name,'w') as z:
            for member,content in members:z.writestr(member,content)
        return self.record(name)
    def good_sources(self,setup=None):
        if setup is None:setup="""from pathlib import Path
import sys,os
assert sys.argv[1:]==['build_ext','--inplace']
assert 'CAERNESS_DB_PATH' not in os.environ
assert Path('../source-manifest.json').exists()
assert Path('../reviewed-sources.json').exists()
Path('built.txt').write_text('built')
"""
        self.archive('brileta-synthetic.zip',[('brileta-synthetic/',b''),('brileta-synthetic/setup.py',setup)])
        self.archive('age-of-scribes-synthetic.zip',[('age-of-scribes-synthetic/README.md','fixture')])
        (self.archives/'caerness.db').write_bytes(b'fake database fixture')
        self.record('caerness.db')

    def test_report_original_positive_and_all_seven_negative_cases(self):
        p=self.root/'report.jsonl'
        positive='{"test":"a","status":"PASS"}\nTOTAL {"PASS":1}'
        p.write_text(positive);self.assertEqual(tools.qualify(p,['a']),1)
        cases=[
            ('TOTAL {}',[]),
            ('{"test":"a","status":"PASS"}',['a']),
            ('{"test":"a","status":"FAIL"}\nTOTAL {"FAIL":1}',['a']),
            ('{"test":"a","status":"TIMEOUT"}\nTOTAL {"TIMEOUT":1}',['a']),
            (positive,['a','b']),
            ('{"test":"a","status":"PASS"}\n{"test":"a","status":"PASS"}\nTOTAL {"PASS":2}',['a']),
            ('{"test":"a","status":"PASS"}\nTOTAL {"PASS":2}',['a']),
            ('{"test":"a","status":"PASS"}\nTOTAL {"PASS":true}',['a']),
            ('{"test":"a","status":"SKIP"}\nTOTAL {"SKIP":1}',['a']),
            (positive,['b']),
        ]
        for body,names in cases:
            with self.subTest(body=body,names=names):
                p.write_text(body)
                with self.assertRaises(ValueError):tools.qualify(p,names)
        p.write_text(positive)
        expected=self.root/'expected.json';expected.write_text('["a"]')
        payload=json.loads(subprocess.check_output([*scenario_command("qualification_tools"),'validate-report',str(p),'--expected',str(expected)],text=True))
        self.assertEqual(payload,dict(report_valid=True,expected_count=1,qualified=False))

    def test_prepare_sources_requires_explicit_reviewed_manifest(self):
        self.good_sources()
        dst=self.root/'unreviewed'
        proc=subprocess.run([*scenario_command("qualification_tools"),'prepare-sources',
                            str(self.archives),str(dst)],capture_output=True,text=True)
        self.assertNotEqual(proc.returncode,0)
        self.assertIn('--manifest',proc.stderr)
        self.assertFalse(dst.exists())

    def test_verified_archives_real_build_invocation_and_provenance(self):
        self.good_sources()
        before={p.name:p.read_bytes() for p in self.archives.iterdir()}
        dst=self.root/'src'
        result=json.loads(subprocess.check_output([*scenario_command("qualification_tools"),'prepare-sources',str(self.archives),str(dst),'--manifest',str(self.manifest_path)],text=True))
        self.assertEqual(result['archive_count'],2)
        self.assertEqual(result['verified_inputs'],3)
        self.assertFalse(result['qualified'])
        self.assertEqual((dst/'brileta-synthetic'/'built.txt').read_text(),'built')
        self.assertFalse((dst/'caerness.db').exists())
        self.assertEqual(json.loads((dst/'reviewed-sources.json').read_text())['brileta-synthetic']['sha256'],self.manifest['brileta-synthetic.zip']['sha256'])
        self.assertEqual(json.loads((dst/'ready.json').read_text()),result)
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.archives.iterdir()})
        with self.assertRaises(FileExistsError):
            tools.prepare_sources(self.archives,dst,self.manifest_path)

    def test_verify_every_input_before_build_and_path_rejections(self):
        self.good_sources()
        dst=self.root/'bad'
        (self.archives/'caerness.db').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'hash differs'):
            tools.prepare_sources(self.archives,dst,self.manifest_path)
        self.assertFalse(dst.exists())
        self.record('caerness.db')
        for name,member,regex in [('escape.zip','../escape.txt','Unsafe'),
                ('absolute.zip','/tmp/escape.txt','Unsafe'),
                ('windows.zip','bad\\escape.txt','Unsafe'),
                ('overlap.zip','brileta-synthetic/setup.py','Overlapping')]:
            self.archive(name,[(member,'bad')])
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError,regex):
                    tools.prepare_sources(self.archives,dst,self.manifest_path)
                self.assertFalse(dst.exists())
            del self.manifest[name];self.manifest_path.write_text(json.dumps(self.manifest))
        symlink=zipfile.ZipInfo('malicious/link');symlink.create_system=3
        symlink.external_attr=(stat.S_IFLNK|0o777)<<16
        self.archive('malicious.zip',[(symlink,'/tmp')])
        with self.assertRaisesRegex(ValueError,'Unsupported archive member type'):
            tools.prepare_sources(self.archives,dst,self.manifest_path)
        self.assertFalse(dst.exists())

    def test_failed_build_cannot_claim_ready(self):
        self.good_sources('raise SystemExit(9)')
        dst=self.root/'failed'
        with self.assertRaises(subprocess.CalledProcessError):
            tools.prepare_sources(self.archives,dst,self.manifest_path)
        self.assertTrue((dst/'build.log').is_file())
        self.assertTrue((dst/'source-manifest.json').is_file())
        self.assertFalse((dst/'ready.json').exists())

    def test_age_of_scribes_probe_subprocess_and_failures(self):
        sources=self.root/'sources';checkout=sources/'age-of-scribes-synthetic'
        checkout.mkdir(parents=True)
        (checkout/'memory_core.py').write_text("""class MemoryNode:
    def __init__(self,description,location,persons,tags,event_id,timestamp):
        assert (description,location,persons,tags,event_id)==('A merchant left',(0,0),['merchant'],['witnessed'],'event-1')
        self.description=description
""")
        correct="""import math
class Rumor:
    def __init__(self,content,source,location,source_memory,rumor_id,timestamp_created):
        assert rumor_id=='rumor-1'
        self.content=content;self.location=location;self.source_memory=source_memory
        self.timestamp_created=timestamp_created;self.confidence_level=1.;self.spread_count=0;self.heard_by={source}
    def spread(self,sender,listener,mutation_chance):
        assert mutation_chance==0
        result=Rumor(self.content,sender,self.location,self.source_memory,'rumor-1',self.timestamp_created)
        result.heard_by.add(listener);result.spread_count=self.spread_count+1
        return result
    def decay(self,time_passed_hours):
        self.confidence_level*=math.exp(-.05*time_passed_hours)
"""
        rumor=checkout/'rumor_engine.py';rumor.write_text(correct)
        provenance={checkout.name:{'revision':'a'*40}}
        with self.assertRaisesRegex(ValueError,'Missing declared'):
            tools.run_rumor_probe(sources,{},self.root/'missing')
        dst=self.root/'probe'
        self.assertTrue(tools.run_rumor_probe(sources,provenance,dst)['passed'])
        self.assertEqual((dst/'stdout.log').read_text(),
            'PASS: transmission, listener isolation, provenance, explicit clock, confidence decay\n')
        # Actual probe detects aliasing instead of mutating the original rumor.
        rumor.write_text(correct.replace('result.heard_by.add(listener)','self.heard_by.add(listener);result.heard_by.add(listener)'))
        failure=self.root/'broken'
        with self.assertRaisesRegex(RuntimeError,'probe failed'):
            tools.run_rumor_probe(sources,provenance,failure)
        self.assertFalse(json.loads((failure/'results.json').read_text())['passed'])
        self.assertIn('AssertionError',(failure/'stderr.log').read_text())
        # A zero exit without having run the assertions is not a pass.
        rumor.write_text('raise SystemExit(0)')
        skipped=self.root/'skipped'
        with self.assertRaisesRegex(RuntimeError,'probe failed'):
            tools.run_rumor_probe(sources,provenance,skipped)
        self.assertFalse(json.loads((skipped/'results.json').read_text())['passed'])

# Registry
class RegistryTest(unittest.TestCase):
    def test_registry(self):
        registry = json.loads((Path(__file__).resolve().parents[1] / 'configuration/engines.json').read_text())
        self.assertEqual(registry['schema_version'], 1)
        engines = registry['engines']
        self.assertEqual(len(engines), 23)
        self.assertEqual(len({e['id'] for e in engines}), len(engines))
        for e in engines:
            with self.subTest(engine=e['id']):
                if e['revision'] is not None:
                    self.assertRegex(e['revision'], r'^[0-9a-f]{40}$')
                    self.assertTrue(e['repository'].startswith('https://github.com/'))
                self.assertIs(type(e['execution_enabled']), bool)
                if e['revision'] is None:
                    self.assertFalse(e['execution_enabled'])
                if e['execution_enabled']:
                    self.assertIsNotNone(e['revision'])
                    self.assertTrue(e.get('dependency_lock'))
                    self.assertTrue(e.get('test_command'))


    def test_autonomous_world_probe_lock(self):
        root = Path(__file__).resolve().parents[1]
        registry = json.loads((root / 'configuration/engines.json').read_text())
        engine = next(e for e in registry['engines'] if e['id'] == 'autonomous-world')
        probe = engine['probe']
        self.assertFalse(engine['execution_enabled'])
        self.assertEqual(engine['revision'], 'ac786586a5189bd8129abf1f117f67100153160c')
        lock = (root / probe['dependency_lock']).read_bytes()
        self.assertEqual(hashlib.sha256(lock).hexdigest(), probe['lockfile_sha256'])
        pins = lock.decode('ascii').splitlines()
        self.assertEqual(len(pins), 23)
        names = set()
        for pin in pins:
            self.assertRegex(pin, r'^[A-Za-z0-9_.-]+==[A-Za-z0-9.+!-]+$')
            names.add(pin.split('==')[0].lower().replace('_', '-'))
        self.assertEqual(len(names), len(pins))


class VerificationEntrypointsTest(unittest.TestCase):
    def test_all_scenario_and_native_profile_help(self):
        from tests.scenarios import SCENARIO_MODULES, scenario_command
        self.assertEqual(len(set(SCENARIO_MODULES.values())), 12)
        for profile in SCENARIO_MODULES:
            with self.subTest(scenario=profile):
                command = scenario_command(profile, '--help')
                result = subprocess.run(command, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('usage:', result.stdout)
        for profile in ('work', 'story', 'supply', 'news'):
            with self.subTest(native=profile):
                result = subprocess.run(
                    [sys.executable, '-m', 'tests.native', profile, '--help'],
                    capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('--results', result.stdout)

if __name__ == "__main__":
    unittest.main()


class CanonicalAdapters(unittest.TestCase):
    def test_story_recognizer_single_print_conversion(self):
        import contextlib,io
        from rpg_world.upstream import load_story_recognizer
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'drama.py'
            original="class StoryRecognizer:\n def speak(self):\n  print 'hello'\n  print \n"
            p.write_text(original)
            output=io.StringIO()
            with contextlib.redirect_stdout(output):
                load_story_recognizer(p)().speak()
            self.assertEqual(output.getvalue(),'hello\n\n')
            self.assertEqual(p.read_text(),original)
