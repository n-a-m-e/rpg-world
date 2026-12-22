import sys,json,glob
from pathlib import Path
sys.path.insert(0,glob.glob(str(Path(__file__).parent.parent/'unified_politics/src/aeon-*'))[0])
from engine.espionage.system import EspionageSystem,MissionType
from engine.utils.rng import RNG
x=json.load(sys.stdin);t=x['tick']*1800
if 'snapshot' in x:
 s=EspionageSystem.from_dict(x['snapshot']);assert s.to_dict()==x['snapshot'];assert not s.update(0,t)
else:
 s=EspionageSystem(RNG(7));a=s.recruit_spy(x['actor'],x['name'],current_tick=t);m=s.assign_mission(a.spy_id,MissionType.GATHER_INTEL,target_location=None,duration_days=7,current_tick=t,description='Investigate anonymous report '+str(x['claim']));assert m is not None;assert not s.update(0,t)
print(json.dumps(s.to_dict(),sort_keys=True))
