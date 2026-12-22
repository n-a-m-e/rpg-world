from sim.engine import D1Config,D1Sim,V3
import json,numpy as np
out=[]
for seed in [1,2,3]:
 for f in [1,.7,.4]:
  r=D1Sim(D1Config(seed=seed,years=3,yield_sigma=0,yield_overrides={1:f},kappa=.005,**V3)).run();out.append([seed,f,float(np.mean(r['ask_mean'][365:730])),float(np.sum(r['shortage'][365:730]))])
print(json.dumps(out))