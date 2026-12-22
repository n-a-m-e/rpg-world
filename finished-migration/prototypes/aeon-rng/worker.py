import sys,json,glob
from pathlib import Path
sys.path.insert(0,glob.glob(str(Path(__file__).parent.parent/'unified_politics/src/aeon-*'))[0])
from engine.espionage.system import EspionageSystem
from engine.utils.rng import RNG
x=json.load(sys.stdin);s=EspionageSystem.from_dict(x['snapshot']);s.rng=RNG(7)
if 'rng' in x:
 def tup(v):return tuple(map(tup,v)) if isinstance(v,list) else v
 s.rng.set_state(tup(x['rng']))
results=s.update(0,x['tick']*1800)
print(json.dumps(dict(snapshot=s.to_dict(),rng=s.rng.get_state(),results=[int(v) for v in results]),sort_keys=True))
