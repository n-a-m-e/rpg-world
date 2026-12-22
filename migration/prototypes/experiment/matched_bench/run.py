import subprocess,os,glob,json,time,pathlib
P=pathlib.Path(__file__).parent; B='/tmp/benchnew/'
def root(s):return glob.glob('/tmp/rpgtest/'+s+'*')[0]
jobs={
'aevum':(B+'Aevum-main', '''from aevum.character.decision import score_self_directed_action
import json
out=[]
for h in [10,50,90]:
 for o in [0,100]:
  c={'needs':{'hunger':h,'family_responsibility':50,'safety':50},'traits':{'rule_obedience':o},'activity_preferences':{},'recent_actions':[]}
  acts=[{'name':'Stay safe','action_type':'rest','satisfies':{'safety':30}}, {'name':'Paid expedition','action_type':'train','satisfies':{'hunger':40},'tags':['risk']},{'name':'Help family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
  out.append([h,o,[score_self_directed_action(c,{'day':1,'hour':10},a)['score'] for a in acts]])
print(json.dumps(out))'''),
'maxim':(B+'Maxim-main','''from maxim.decisions.nac import NAc
from maxim.decisions.causal_link import Valence
import json
n=NAc();out=[]
for i in range(40):
 for name,v in [('safe',Valence.POSITIVE if i<20 else Valence.NEGATIVE),('risky',Valence.NEGATIVE if i<20 else Valence.POSITIVE)]:
  l=n.observe(event_type='tool',event_signature=name,outcome_type='result',outcome_signature='result',outcome_valence=v,delta_seconds=1.)
  if i in [0,4,9,19,24,29,39]:out.append([i+1,name,l.predicted_value])
print(json.dumps(out))'''),
'questless':(root('questless-'),'''from questless import Simulation
import json
out=[]
for f in [1,.7,.4]:
 s=Simulation.from_scenario('scenarios/baseline.toml');s.step(14)
 if f!=1:s.shock('site_output',f,25,'harvest shock','farms')
 s.step(35);out.append([f,len(s.contracts())])
print(json.dumps(out))'''),
'meditrader':(root('meditrader-'),'''from sim.engine import D1Config,D1Sim,V3
import json,numpy as np
out=[]
for seed in [1,2,3]:
 for f in [1,.7,.4]:
  r=D1Sim(D1Config(seed=seed,years=3,yield_sigma=0,yield_overrides={1:f},kappa=.005,**V3)).run();out.append([seed,f,float(np.mean(r['ask_mean'][365:730])),float(np.sum(r['shortage'][365:730]))])
print(json.dumps(out))'''),
'evoforge':(B+'evoforge-main/Evoforge_v2.2','''from evoforge.config import WorldConfig
from evoforge.world import World
import json
out=[]
for seed in [1,2,3]:
 for f in [1,.4]:
  w=World(WorldConfig(width=300,height=200,initial_agents=30,initial_plants=60,max_agents=150,max_plants=300,plant_spawn_rate=1.0),seed=seed)
  for i in range(300):
   if i==100:w.config.plant_spawn_rate*=f
   w.step()
  out.append([seed,f,w.stats()])
print(json.dumps(out))'''),
'goblets':(B+'Agent-Based-Life-Simulator-main','''import params,json
from sim import run_headless
out=[]
for seed in [1,2,3]:
 for predators in [0,3]:
  r=run_headless(params.load_settings(),seed,max_ticks=600,predators=predators);out.append([seed,predators,r['final_alive'],r['births'],r['deaths']])
print(json.dumps(out))'''),
'caerness_memory':('/mnt/data/newtests/Caerness-master','''from engine.memory import retention_days
import json
print(json.dumps([retention_days(99,'trade-betrayal',s) for s in [1,2,3,4,5]]))''')}
results={}
for name,(cwd,code) in jobs.items():
 (P/('case_'+name+'.py')).write_text(code); env={**os.environ,'PYTHONPATH':cwd+':'+cwd+'/src','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}
 t=time.monotonic();r=subprocess.run(['/usr/bin/time','-f','RSS_KB=%M','timeout','35','python',str(P/('case_'+name+'.py'))],cwd=cwd,env=env,capture_output=True,text=True);results[name]={'seconds':time.monotonic()-t,'exit':r.returncode,'stdout':r.stdout,'stderr':r.stderr};(P/'results.json').write_text(json.dumps(results,indent=2));print(name,r.returncode,r.stdout[-2000:],r.stderr[-400:],flush=True)
