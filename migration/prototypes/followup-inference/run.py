import sys,sqlite3,json,hashlib,glob,subprocess,os
from pathlib import Path
from datetime import datetime,timedelta
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src/Caerness-master'),glob.glob(str(r/'injury_mystery/src/one-sim*/sim'))[0],glob.glob(str(r/'injury_mystery/src/emergent*/src'))[0],glob.glob(str(r/'rumor_branch/src/age*'))[0]]
from engine import db,simulation,belief
from onesim.tom import note_perception
from rumor_engine import Rumor

from emergent_rpg.world.demo import build_demo_world
from emergent_rpg.domain.models import Fact,FactInferenceRule
from emergent_rpg.engine.mystery import MysteryGraph
f=p/'world.db';f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_observation_close/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
os.environ['CAERNESS_DB_PATH']=str(f)
with db.connect() as c:
 c.execute('begin immediate');day,tick=c.execute('select day,tick from integration_clock').fetchone();s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);cp=s['current_projection'];w=cp['investigation_followup'];w=dict(w,observer=142,location=c.execute('select current_location_id from actors where id=142').fetchone()[0]);assert (day,tick)==(w['day'],w['tick']);a=w['account'];assert a['suspect_eid'] is None
 mem=cp['investigation'];old=json.loads(json.dumps(mem.get('645')));key=f'unknown:{w["observer"]}:{tick}';name=c.execute('select name from locations where id=?',(w['location'],)).fetchone()[0];note_perception(mem,key,'Unidentified person',str(w['location']),name,'unknown',json.dumps(a['description'],sort_keys=True),tick,day);assert mem.get('645')==old
 content=f'Unidentified person observed at {name}; identity unverified';rumor=Rumor(content,str(w['observer']),(0,0),rumor_id=key,confidence_level=json.loads(subprocess.check_output([sys.executable,str(p/'transmit.py'),json.dumps(a)]))['transmission']['carried_quality'],timestamp_created=datetime(2000,1,1)+timedelta(minutes=tick*30)); # no second transmission: BAKERRRR already transmitted
 cid=belief.ensure_claim(c,key,content);eid=belief.add_claim_evidence(c,cid,evidence_kind='testimony',summary=rumor.content,reliability=rumor.confidence_level,source_actor_id=w['observer']);stance=belief.observe_claim(c,w['observer'],cid,eid).as_dict()
 world=build_demo_world();facts={'report':content,'unidentified':'Witness did not establish identity','followup':'Identity verification required','identified':'Identity verified','culprit':'Responsibility established'};world.facts={k:Fact(id=k,proposition=v,source='campaign') for k,v in facts.items()};world.inference_rules={'verify':FactInferenceRule(id='verify',premises={'report','unidentified'},conclusion='followup'),'culprit':FactInferenceRule(id='culprit',premises={'identified'},conclusion='culprit')};world.player_known_facts={'report','unidentified'};inferred=[e.fact_id for e in MysteryGraph.infer_events(world,world.player_id,tick)];assert inferred==['followup']
 result=dict(day=day,tick=tick,anonymous_key=key,prior_named_belief_unchanged=True,rumor_confidence=rumor.confidence_level,claim=cid,belief=stance,inferred=inferred,identity_verified=False,action_executed=False);cp['followup_inference']=result;c.execute('update integration_checkpoint set payload=?',(json.dumps(s,sort_keys=True),));c.execute('insert into integration_receipts values(?,?,?)',('inference:'+key,day,'witness_inference'));c.commit()
with sqlite3.connect(f) as c:
 s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);assert s['current_projection']['followup_inference']==result;assert all(hashlib.sha256(json.dumps(s[k],sort_keys=True).encode()).hexdigest()==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
result['restore']=json.loads(subprocess.check_output([sys.executable,str(r/'unified_investigate_action/restore.py'),str(f)]));(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
