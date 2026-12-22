import sys,os,json,sqlite3,subprocess,glob
from pathlib import Path
p=Path(__file__).parent; root=p.parent
G=lambda s:glob.glob(str(p/'src'/s))[0]
sys.path[:0]=[str(root/'retest/src/Caerness-master'),G('emergent*')+'/src',G('one-sim*')+'/sim']
from engine import db,simulation,belief
from emergent_rpg.world.demo import build_demo_world
from emergent_rpg.domain.models import Fact,FactInferenceRule
from emergent_rpg.engine.mystery import MysteryGraph
from onesim.tom import note_perception,stale_belief
physical=json.loads(subprocess.check_output([sys.executable,str(p/'physical.py')],env={**os.environ,'PYTHONPATH':G('bakerrrr*')}))
out={}
for branch in ['testimony_only','medical_record']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(root/'health_adapt/injured.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  day=simulation.current_day(c); injury=c.execute('select id,label,onset_day,severity from health_conditions where actor_id=645').fetchone(); assert injury
  cid=belief.ensure_claim(c,'injury:645:140:responsibility','Teren caused Sable’s injury')
  e=belief.add_claim_evidence(c,cid,evidence_kind='testimony',summary='Witness alleges Teren caused injury',reliability=physical['reports'][0]['identity_confidence'],source_actor_id=99)
  stance=belief.observe_claim(c,142,cid,e).as_dict()
  state=build_demo_world(); facts={'allegation':'Witness alleges responsibility','record':f'Native health condition {injury[0]} records injury onset day {injury[2]}','confirmed':'Injury independently documented; cause remains unknown'}
  state.facts={k:Fact(id=k,proposition=v,source='scenario' if k=='allegation' else 'health record') for k,v in facts.items()};state.inference_rules={'verify':FactInferenceRule(id='verify',premises={'allegation','record'},conclusion='confirmed')};state.player_known_facts={'allegation'}
  if branch=='medical_record':state.player_known_facts.add('record')
  inferred=[x.fact_id for x in MysteryGraph.infer_events(state,state.player_id,1)]
  if inferred:
   k=belief.ensure_claim(c,'injury:645:documented',facts['confirmed']);ev=belief.add_claim_evidence(c,k,evidence_kind='observation',summary=facts['record'],reliability=1);belief.observe_claim(c,142,k,ev)
  eid=simulation.log_event(c,simulation.SimEvent(day,'injury_investigation','Injury investigation',json.dumps({'condition_id':injury[0],'inferred':inferred,'responsibility':stance}),source_actor_id=142,visibility='private'))
  out[branch]=dict(day=day,injury=list(injury),inferred=inferred,responsibility=stance,event=eid,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
