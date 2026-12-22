import json,sys,dataclasses
from types import SimpleNamespace
from game.property_access import evaluate_property_access
from engine.ecs import ECS
v=json.load(sys.stdin);layout=v['layout'];prop=v['prop']
class Sim(SimpleNamespace):
 def structure_at(self,x,y,z):
  for r in layout['rooms']:
   if r['x']<=x<r['x']+r['w'] and r['y']<=y<r['y']+r['h']:return {'building_id':prop['id'],'room_kind':r['room_type'],'floor':z}
  return {}
out=[]
for actor in v['actors']:
 sim=Sim(ecs=ECS(),tick=0,world_traits={'clock':{'start_hour':v['hour']}},properties={prop['id']:prop})
 for i,r in enumerate(layout['rooms']):
  a=evaluate_property_access(sim,actor,prop,x=r['x']+1,y=r['y']+1,z=0)
  out.append({'actor':actor,'room':i,**dataclasses.asdict(a)})
print(json.dumps(out))
