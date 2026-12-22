import json,sys,dataclasses
from types import SimpleNamespace
from game.property_access import evaluate_property_access
layout=json.load(sys.stdin)
prop={'id':'tavern','kind':'building','owner_eid':99,'x':0,'y':0,'z':0,'metadata':{'archetype':'tavern','public':True,'access_controller_hours':[14,2],'footprint':{'left':0,'top':0,'right':layout['width']-1,'bottom':layout['height']-1}}}
class Sim(SimpleNamespace):
 def structure_at(self,x,y,z):
  for r in layout['rooms']:
   if r['x']<=x<r['x']+r['w'] and r['y']<=y<r['y']+r['h']:return {'building_id':'tavern','room_kind':r['room_type'],'floor':z}
  return {}
from engine.ecs import ECS
out=[]
for hour in [16,8]:
 for actor in [99,140]:
  for i,r in enumerate(layout['rooms']):
   sim=Sim(ecs=ECS(),tick=0,world_traits={'clock':{'start_hour':hour}},properties={'tavern':prop})
   a=evaluate_property_access(sim,actor,prop,x=r['x']+1,y=r['y']+1,z=0)
   out.append({'hour':hour,'actor':actor,'room':i,**dataclasses.asdict(a)})
print(json.dumps(out))
