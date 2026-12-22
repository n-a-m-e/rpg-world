from evoforge.config import WorldConfig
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
print(json.dumps(out))