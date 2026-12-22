import json,random
from systems.diseases.pathogen import Pathogen,InfectionState
random.seed(7)
p=Pathogen('fictional_fever',1,.5,.5,.01,asymptomatic_chance=0)
s=InfectionState(p);rows=[]
for day in range(1,8):
 s.advance(1);rows.append({'day':day,'phase':s.phase.name,'contagious':s.is_contagious()})
print(json.dumps(rows))
