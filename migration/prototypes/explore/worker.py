import sys,json,random,ast,glob
from types import SimpleNamespace as N
mode=sys.argv[1]; G=lambda s:glob.glob('/mnt/data/unified_explore/src/'+s)[0]
if mode=='map':
 sys.path.insert(0,G('Adventure*'));import items
 tree=ast.parse(open(G('Adventure*')+'/entities.py').read()); ns={'random':random,'items':items}
 for name in ['create_map','get_map_value']:
  node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name);exec(compile(ast.Module(body=[node],type_ignores=[]),'upstream','exec'),ns)
 obj=N(world_size=100,item_type_objs={'parchment':N(base_value=1),'ink':N(base_value=1)},economy=N(set_base_value=lambda *a:None));obj.get_map_value=lambda lvl:ns['get_map_value'](obj,lvl)
 random.seed(7); m=ns['create_map'](obj,N(name='Manor',gx=20,gy=30),cartography_lvl=int(sys.argv[2]));print(json.dumps({'recorded':[m.gx,m.gy],'correct':(m.gx,m.gy)==(20,30),'value':m.value}))
elif mode=='spy':
 sys.path.insert(0,G('aeon*'));from engine.espionage.system import EspionageSystem,MissionType;from engine.utils.rng import RNG
 s=EspionageSystem(RNG(7));a=s.recruit_spy(99,'Investigator',stealth=8,deception=8,perception=8);m=s.assign_mission(a.spy_id,MissionType.GATHER_INTEL,target_entity_id=140,difficulty=float(sys.argv[2]),duration_days=7);s.update(7,604800);print(json.dumps(m.to_dict()))
elif mode=='social':
 sys.path.insert(0,G('voidnodes*'));from engine import social
 encs=social._load_encounters(); key,enc=next((k,v) for k,v in encs.items() if v['type']=='challenge');random.seed(7);state=social.create_encounter_state(key,enc,'140','Reeve');char=N(name='Investigator',get_skill=lambda s:int(sys.argv[2]));game=N(current_character=lambda:char,_consume_invoke_bonus=lambda **k:0)
 for step in enc['steps']:social.resolve_challenge_step(game,state,'attempt')
 print(json.dumps({'encounter':key,'steps':state['step_results'],'resolution':social.get_challenge_resolution(state)}))
