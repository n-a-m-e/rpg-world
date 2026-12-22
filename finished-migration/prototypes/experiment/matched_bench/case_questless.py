from questless import Simulation
import json
out=[]
for f in [1,.7,.4]:
 s=Simulation.from_scenario('scenarios/baseline.toml');s.step(14)
 if f!=1:s.shock('site_output',f,25,'harvest shock','farms')
 s.step(35);out.append([f,len(s.contracts())])
print(json.dumps(out))