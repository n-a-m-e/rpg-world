exec(open('/mnt/data/matched_bench/run.py').read().split('results={}')[0].split('jobs={')[0])
jobs={
'one_plan':(root('one-sim-')+'/sim','''from onesim.agent.plan import compile_day
from types import SimpleNamespace
import json
out=[]
for money in [100,1000]:
 for connection in [.2,.9]:
  for scarce in [False,True]:
   s=SimpleNamespace(id='pov',money=money,needs={'connection':connection},goals=[],scarcity=scarce)
   p=compile_day(s,day=2,weather='clear',bonds_get=None,seed=1);out.append([money,connection,scarce,p.intent_at(750),p.intent_at(1250)])
print(json.dumps(out))'''),
'worldseed':(root('Worldseed-'),'''from worldseed.config import load_world
from worldseed.engine import Engine,state_hash
from pathlib import Path
import json
out=[]
for f in [1,.7,.4]:
 s,r=load_world(Path('worlds/tabula_rasa'));r['build']['farm']['produces']['food']*=f;e=Engine(r);initial=sum(x.population for x in s.regions.values())
 for i in range(100):s,ev,ids=e.resolve(s,[])
 out.append([f,initial,sum(x.population for x in s.regions.values()),state_hash(s)])
print(json.dumps(out))'''),
'history':(root('world-history-'),'''from worldsim.config import make_manifest
from worldsim.storage import RunStore
from worldsim.application import simulate
import tempfile,json
out=[]
for f in [1,.7,.4]:
 with tempfile.TemporaryDirectory() as d:
  with RunStore.create(d,make_manifest(seed=73,provinces=24,overrides={'food_yield':f})) as s:
   initial=int(s.load_state().arrays['cohorts'].sum());r=simulate(s,100);out.append([f,initial,r['population'],s.validate(deep=True)['ok']])
print(json.dumps(out))'''),
'life':(B+'Life-Game-main/src','''from simulation import Simulation
import tempfile,json
out=[]
for seed in [1,2,3]:
 for f in [1,.4]:
  with tempfile.TemporaryDirectory() as d:
   s=Simulation(seed=seed,log_dir=d);orig=s.env.get_season_factor
   for i in range(150):
    if i==50:s.env.get_season_factor=lambda t:orig(t)*f
    s.step()
   out.append([seed,f,s.summary()])
print(json.dumps(out))''')}
results=json.loads((P/'results.json').read_text())
for name,(cwd,code) in jobs.items():
 (P/('case_'+name+'.py')).write_text(code);env={**os.environ,'PYTHONPATH':cwd+':'+cwd+'/src','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'};t=time.monotonic();r=subprocess.run(['/usr/bin/time','-f','RSS_KB=%M','timeout','40','python',str(P/('case_'+name+'.py'))],cwd=cwd,env=env,capture_output=True,text=True);results[name]={'seconds':time.monotonic()-t,'exit':r.returncode,'stdout':r.stdout,'stderr':r.stderr};(P/'results.json').write_text(json.dumps(results,indent=2));print(name,r.returncode,r.stdout[-5000:],r.stderr[-800:],flush=True)
