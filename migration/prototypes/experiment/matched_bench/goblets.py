import params,json
from sim import run_headless
out=[]
for seed in [1,2,3]:
 for predators in [0,3]:
  r=run_headless(params.load_settings(),seed,max_ticks=600,predators=predators);out.append([seed,predators,r['final_alive'],r['births'],r['deaths']])
print(json.dumps(out))