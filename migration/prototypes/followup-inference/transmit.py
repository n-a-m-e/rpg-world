import sys,glob,json
from pathlib import Path
sys.path.insert(0,glob.glob(str(Path(__file__).parent.parent/'injury_mystery/src/bak*'))[0])
from game.identity_evidence import transmitted_subject_account
print(json.dumps(transmitted_subject_account(json.loads(sys.argv[1]),channel='rumor',source_eid=142,confidence=1.,propagation_depth=1)))
