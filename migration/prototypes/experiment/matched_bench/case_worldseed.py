from worldseed.config import load_world
from worldseed.engine import Engine,state_hash
from pathlib import Path
import json
out=[]
for f in [1,.7,.4]:
 s,r=load_world(Path('worlds/tabula_rasa'));r['build']['farm']['produces']['food']*=f;e=Engine(r);initial=sum(x.population for x in s.regions.values())
 for i in range(100):s,ev,ids=e.resolve(s,[])
 out.append([f,initial,sum(x.population for x in s.regions.values()),state_hash(s)])
print(json.dumps(out))