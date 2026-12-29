"""Historical matched and category benchmarks, with isolated reviewed source checkouts.

Measurements are diagnostics, not native integration qualification.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import itertools
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import signal
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from rpg_world.upstream import plan_source,worker_environment,run_bounded

UPSTREAM=Path(__file__).resolve().parents[2]/'rpg_world'/'upstream.py'

# Logical name, recovered upstream worker mode, source pattern, historical cwd suffix.
MAIN={
    'aevum':('aevum_decision_benchmark','Aevum-*',''),
    'maxim':('maxim_reversal_benchmark','Maxim-*',''),
    'questless':('questless_harvest_benchmark','questless-*',''),
    'meditrader':('meditrader_harvest_benchmark','meditrader-*',''),
    'evoforge':('evoforge_scarcity_benchmark','evoforge-*','Evoforge_v2.2'),
    'goblets':('goblets_population_benchmark','Agent-Based-Life-Simulator-*',''),
    'caerness_memory':('memory_retention','Caerness-*',''),
}
EXTRA={
    'one_plan':('one_sim_plan_benchmark','one-sim-*','sim'),
    'worldseed':('worldseed_harvest_benchmark','Worldseed-*',''),
    'history':('world_history_harvest_benchmark','world-history-*',''),
    'life':('life_season_benchmark','Life-Game-*','src'),
}
CATEGORY={
    'Aevum-main':('Aevum-*','',('-m','pytest','-q','tests')),
    'Maxim-main':('Maxim-*','',('-m','pytest','-q','tests/learning','--maxfail=1')),
    'neighborly-main':('neighborly-*','',('-m','pytest','-q','tests','--maxfail=1')),
    'talktown-master':('talktown-*','',('-c','import person, relationship, routine')),
    'genesis-main':('genesis-main*','',('-m','pytest','-q','tests/test_discovery.py','tests/test_affordances_experiment.py','tests/test_cast.py')),
    'The-Playing-God-main':('The-Playing-God-*','',('-m','pytest','-q','tests','--maxfail=1')),
    'popsim-main':('popsim-*','',('-m','popsim.benchmark','--population','4','--ticks','192','--max-seconds','10')),
    'worldsim-main':('worldsim-*','',('-m','pytest','-q','tests/test_baseline.py','tests/test_agents.py','--maxfail=1')),
    'loom-engine-main/python':('loom-engine-*','python',('-m','pytest','-q','tests','--maxfail=1')),
    'Life-Game-main':('Life-Game-*','',('src/headless.py','--seed','7','--steps','100','--log-dir','{life-log}')),
    'evoforge-main/Evoforge_v2.2':('evoforge-*','Evoforge_v2.2',('-m','pytest','-q','tests','--maxfail=1')),
    'Agent-Based-Life-Simulator-main':('Agent-Based-Life-Simulator-*','',('generate.py','--runs','1','--ticks','100')),
    'civ_sim-main':('civ_sim-*','',('-m','pytest','-q','tests','--maxfail=1')),
    'civitas-main':('civitas-*','',('main.py',)),
    'MMO_Simulator-main':('MMO_Simulator-*','',('-m','pytest','-q','simulation_framework/tests','--maxfail=1')),
    'age-of-scribes-sse-main':('age-of-scribes-sse-*','',('false_accusation_scenario.py',)),
    'df-llm-main':('df-llm-*','',('-m','tests.run')),
    'text-adventures-for-mortals-main':('text-adventures-for-mortals-*','',('-c','import rpg_engine.npc_voice, rpg_engine.trigger_engine, rpg_engine.action_resolver')),
    'MayaSim-master':('MayaSim-*','',('-c','from mayasim.model import ModelCore; m=ModelCore(); m.run(2)')),
}


def number(x):return type(x) in (int,float) and math.isfinite(x)


def validate_payload(name,data):
    """Check complete historical comparison grid, not native outcome equivalence."""
    if name=='caerness_memory':
        assert isinstance(data,list) and len(data)==5 and all(number(x) for x in data)
        return
    factors=(1,.7,.4)
    keys={
        'aevum':list(itertools.product((10,50,90),(0,100))),
        'maxim':list(itertools.product((1,5,10,20,25,30,40),('safe','risky'))),
        'questless':[(f,) for f in factors],
        'meditrader':list(itertools.product((1,2,3),factors)),
        'evoforge':list(itertools.product((1,2,3),(1,.4))),
        'goblets':list(itertools.product((1,2,3),(0,3))),
        'one_plan':list(itertools.product((100,1000),(.2,.9),(False,True))),
        'worldseed':[(f,) for f in factors],
        'history':[(f,) for f in factors],
        'life':list(itertools.product((1,2,3),(1,.4))),
    }[name]
    width={'aevum':3,'maxim':3,'questless':2,'meditrader':4,'evoforge':3,'goblets':5,
           'one_plan':5,'worldseed':4,'history':4,'life':3}[name]
    assert isinstance(data,list) and len(data)==len(keys)
    for row,key in zip(data,keys):
        assert isinstance(row,list) and len(row)==width and tuple(row[:len(key)])==key
        if name=='aevum':assert isinstance(row[2],list) and len(row[2])==3 and all(number(x) for x in row[2])
        elif name in ('meditrader','goblets','maxim','questless'):assert all(number(x) for x in row[len(key):])
        elif name in ('evoforge','life'):assert isinstance(row[2],dict)
        elif name=='history':assert number(row[1]) and number(row[2]) and row[3] is True
        elif name=='worldseed':assert number(row[1]) and number(row[2]) and isinstance(row[3],str) and row[3]


def matched_job(name,mode,cwd,root,p,timeout):
    value=dict(actor=99,event='trade-betrayal',seeds=[1,2,3,4,5]) if name=='caerness_memory' else {}
    command=[sys.executable,str(UPSTREAM),str(root),mode]
    stdout=p/(name+'.stdout');stderr=p/(name+'.stderr')
    result=run_bounded(command,cwd,worker_environment(cwd),timeout,stdout,stderr,input_text=json.dumps(value))
    result.update(stdout=stdout.read_text(errors='replace'),stderr=stderr.read_text(errors='replace'))
    if result['exit']==0:
        try:
            data=json.loads(result['stdout'].strip().splitlines()[-1])
            validate_payload(name,data)
            result['payload']=data
        except (ValueError,IndexError,AssertionError,TypeError) as exc:
            result['validation_error']=repr(exc)
    return result


def category_job(name,args,cwd,p):
    args=[arg.replace('{life-log}',str(p/'life-log')) for arg in args]
    command=[sys.executable,*args]
    target=p/(name.replace('/','_')+'.log')
    result=run_bounded(command,cwd,worker_environment(cwd,category=True),12,target)
    return dict(name=name,command=command,exit=result['exit'],seconds=result['seconds'],
                rss_kb=result['rss_kb'],timed_out=result['timed_out'],tail=target.read_text(errors='replace')[-1300:])


def run(args):
    root=args.source_root.resolve(strict=True)
    p=args.output.resolve()
    source_info=json.loads(args.provenance.read_text())
    if not isinstance(source_info,dict):raise ValueError('Provenance must be a checkout-name mapping')
    jobs=MAIN if args.profile=='matched' else EXTRA if args.profile=='extra' else {**MAIN,**EXTRA} if args.profile=='combined' else CATEGORY
    names=args.job or list(jobs)
    if len(names)!=len(set(names)) or any(name not in jobs for name in names):
        raise ValueError('Select distinct job names from the requested profile')
    prior_sha=None;prior_failed=0;prior_count=0
    if args.profile=='extra':
        if not args.prior_results:raise ValueError('extra requires --prior-results')
        prior=args.prior_results.read_bytes();prior_sha=hashlib.sha256(prior).hexdigest()
        results=json.loads(prior)
        if not isinstance(results,dict) or set(names)&set(results) or not all(isinstance(r,dict) for r in results.values()):
            raise ValueError('Invalid or overlapping prior results')
        prior_count=len(results)
        prior_failed=sum(r.get('exit')!=0 or 'validation_error' in r or 'error' in r for r in results.values())
    else:results=[] if args.profile=='category' else {}
    planned={};manifest={}
    for name in names:
        job=jobs[name]
        pattern,suffix=(job[0],job[1]) if args.profile=='category' else (job[1],job[2])
        try:
            cwd,info=plan_source(root,pattern,suffix,source_info);planned[name]=cwd
            manifest[name]=info
        except (ValueError,OSError) as exc:manifest[name]={'error':str(exc)}
    p.mkdir(parents=True,exist_ok=False)
    # Record declared source provenance before any subprocess is launched.
    (p/'manifest.json').write_text(json.dumps(dict(profile=args.profile,selected=names,all_jobs=list(jobs),
        complete_selection=len(names)==len(jobs),sources=manifest,prior_results_sha256=prior_sha,python=sys.version,platform=platform.platform()),indent=2))
    def execute(name):
        if name not in planned:
            return dict(exit=None,error=manifest[name]['error'])
        try:
            if args.profile=='category':return category_job(name,jobs[name][2],planned[name],p)
            return matched_job(name,jobs[name][0],planned[name],root,p,35 if name in MAIN else 40)
        except (OSError,RuntimeError) as exc:return dict(exit=None,error=repr(exc))
    if args.profile=='category':
        # Historical category checks were bounded to six simultaneous workers.
        with ThreadPoolExecutor(max_workers=min(6,len(names))) as executor:
            for name,result in zip(names,executor.map(execute,names)):
                results.append(dict(result,name=name))
                (p/'results.json').write_text(json.dumps(results,indent=2))
        selected=results
    else:
        for name in names:
            results[name]=execute(name)
            (p/'results.json').write_text(json.dumps(results,indent=2))
        selected=[results[name] for name in names]
    failed=sum(r.get('exit')!=0 or 'validation_error' in r or 'error' in r for r in selected)
    print(json.dumps(dict(selected=len(selected),failed=failed,unselected=len(jobs)-len(names),
                          prior_count=prior_count,prior_failed=prior_failed,output=str(p)),indent=2))
    return int(bool(failed or prior_failed))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',required=True,choices=('matched','extra','combined','category'))
    parser.add_argument('--source-root',required=True,type=Path,help='Disposable reviewed checkouts')
    parser.add_argument('--provenance',required=True,type=Path,help='JSON checkout names mapped to declared revision or archive SHA256')
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--prior-results',type=Path,help='Existing matched results for extra profile; never modified')
    parser.add_argument('--job',action='append',help='Optional exact job name; repeat for subsets')
    args=parser.parse_args()
    if sys.flags.optimize:parser.error('Assertions must be enabled')
    sys.exit(run(args))


if __name__=='__main__':main()
