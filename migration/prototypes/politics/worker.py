import sys,json,glob
from pathlib import Path
from types import SimpleNamespace as N
p=Path(__file__).parent
if sys.argv[1]=='spy':
 sys.path.insert(0,glob.glob(str(p/'src/aeon-*'))[0]);from engine.espionage.system import EspionageSystem,MissionType
 from engine.utils.rng import RNG
 s=EspionageSystem(RNG(7));a=s.recruit_spy(142,'Aven',stealth=8,deception=8,perception=8);m=s.assign_mission(a.spy_id,MissionType.GATHER_INTEL,target_entity_id=140,difficulty=float(sys.argv[2]),duration_days=7);s.update(7,604800);print(json.dumps(m.to_dict(),default=str))
else:
 sys.path.insert(0,glob.glob(str(p/'src/Eth*'))[0]+'/src');from ethosutra.institutions.grammar import tally
 ids=sys.argv[2:5];votes=dict(zip(ids,sys.argv[5:8]));print(json.dumps(tally(N(agents={i:N(alive=True) for i in ids}),N(members=ids,rules={'decision_rule':'majority'}),N(votes=votes))))
