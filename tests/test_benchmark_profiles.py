"""Synthetic benchmark orchestration tests; no real upstream benchmark qualification."""
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from migration.consolidated.benchmark_profiles import (MAIN,EXTRA,CATEGORY,plan_source,
    run_bounded,validate_payload,worker_environment)
from rpg_world.upstream import source

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/'migration/consolidated/benchmark_profiles.py'
REV='a'*40


def write(root,name,body):
    f=root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(body)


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
                cmd=[sys.executable,str(CANDIDATE),'--profile',profile,'--source-root',str(root),'--provenance',str(provenance),'--output',str(out),*extra]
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
            cmd=[sys.executable,str(CANDIDATE),'--profile','category','--source-root',str(root),'--provenance',str(provenance),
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
