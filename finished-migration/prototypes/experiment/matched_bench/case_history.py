from worldsim.config import make_manifest
from worldsim.storage import RunStore
from worldsim.application import simulate
import tempfile,json
out=[]
for f in [1,.7,.4]:
 with tempfile.TemporaryDirectory() as d:
  with RunStore.create(d,make_manifest(seed=73,provinces=24,overrides={'food_yield':f})) as s:
   initial=int(s.load_state().arrays['cohorts'].sum());r=simulate(s,100);out.append([f,initial,r['population'],s.validate(deep=True)['ok']])
print(json.dumps(out))