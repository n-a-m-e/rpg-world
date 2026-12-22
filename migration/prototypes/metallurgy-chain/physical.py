import json
from types import SimpleNamespace as S
from engine.metallurgy import smelt,MetallurgyState,teach_practice
out=[]
for name,furnace,bellows in [('pit','pit_kiln',False),('bloomery','bloomery',False),('bellows','bloomery',True)]:
 s=S(agents=S(intelligence=[.8],conscientiousness=[.8],culture=[0]),tick=0,_metal_state=MetallurgyState())
 if bellows:teach_practice(s._metal_state,0,'bellows')
 ok,e,reason=smelt(s,0,'hematite',5,furnace=furnace)
 assert ok,reason
 out.append(dict(name=name,iron=e['Fe'],fuel=s._metal_state.total_fuel_kg,ore=5))
print(json.dumps(out))
