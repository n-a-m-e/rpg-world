import sys,json,collections
from pathlib import Path
p=Path(__file__).parent
sys.path.insert(0,str(p.parent/'interdependence/loom-engine-main/python'))
from loom_engine.ruleset_ast import evaluate_action,make_context
state={'epoch':0,'worldSeed':0,'entities':{'140':{'properties':{},'tags':[]},'645':{'properties':{},'tags':[]}}}
def check(actor,bonus,seed):
 rule={'type':'check','roll':{'type':'dice','equation':f'1d20+{bonus}'},'dc':{'type':'literal','value':15},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}}
 v=evaluate_action(state,rule,make_context(state,str(actor),seed));return v['degree']=='success'
counts=collections.Counter(); patterns=collections.Counter()
for i in range(2000):
 # independent seed per challenge, common random numbers across branches
 a,b=2*i,2*i+1
 team=check(140,8,a) and check(645,8,b)
 nav=check(140,8,a) and check(140,0,b)
 guard=check(645,0,a) and check(645,8,b)
 for k,v in [('team',team),('navigator',nav),('guard',guard)]:counts[k]+=v
 patterns[str((team,nav,guard))]+=1
out={'trials':2000,'success':dict(counts),'patterns':dict(patterns)}
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
