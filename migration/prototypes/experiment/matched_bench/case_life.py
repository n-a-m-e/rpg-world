from simulation import Simulation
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
print(json.dumps(out))