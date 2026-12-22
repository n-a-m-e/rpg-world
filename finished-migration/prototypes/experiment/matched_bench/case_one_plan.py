from onesim.agent.plan import compile_day
from types import SimpleNamespace
import json
out=[]
for money in [100,1000]:
 for connection in [.2,.9]:
  for scarce in [False,True]:
   s=SimpleNamespace(id='pov',money=money,needs={'connection':connection},goals=[],scarcity=scarce)
   p=compile_day(s,day=2,weather='clear',bonds_get=None,seed=1);out.append([money,connection,scarce,p.intent_at(750),p.intent_at(1250)])
print(json.dumps(out))