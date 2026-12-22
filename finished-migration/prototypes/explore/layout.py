import sys,json,dataclasses
sys.path.insert(0,'/mnt/data/unified_explore/src/autonomous_world-main')
from game.systems.interior_gen import generate_realistic_interior
def encode(o):
 if dataclasses.is_dataclass(o):return dataclasses.asdict(o)
 if hasattr(o,'tolist'):return o.tolist()
 return vars(o)
print(json.dumps(generate_realistic_interior('tavern','Mornlight inn',seed=42,num_residents=6),default=encode))
