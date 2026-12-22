import sys,os,json,sqlite3,glob
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src/Caerness-master'),glob.glob(str(r/'injury_mystery/src/one-sim*/sim'))[0],str(r/'rumor_branch/src/age-of-scribes-sse-main')]
from engine import db,simulation,ecology,belief
from onesim.tom import note_perception
from rumor_engine import Rumor
out={}
for branch in ['accurate','misleading','none']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'witness_revisit/remote.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
  name=lambda l:c.execute('select name from locations where id=?',(l,)).fetchone()[0]
  day=simulation.current_day(c); memory=json.loads((r/'witness_revisit/results.json').read_text())['remote']['memory']; origin=loc(142); trace=[]
  # search remembered place first; only local presence query, no target location read for routing
  assert int(memory['645']['where'])==origin
  found=bool(c.execute('select 1 from actors where id=645 and current_location_id=?',(origin,)).fetchone());trace.append({'day':day,'search':origin,'found':found})
  lead=None;plan=None
  if not found and branch!='none':
   # authored informant report, not generated from target truth
   lead=5 if branch=='accurate' else 51
   assert loc(99)==origin
   rumor=Rumor(f'Sable is in {name(lead)}','99',(0,0),confidence_level=.9).spread('99','142',mutation_chance=0);rumor.decay(1)
   cid=belief.ensure_claim(c,f'sable-location:{lead}',rumor.content)
   e=belief.add_claim_evidence(c,cid,evidence_kind='testimony',summary=rumor.content,reliability=rumor.confidence_level,source_actor_id=99)
   state=belief.observe_claim(c,142,cid,e).as_dict();trace.append({'report':rumor.content,'belief':state})
   if state['stance']=='accepts' and lead!=origin:plan=ecology.start_travel(c,'actor',142,lead,metadata={'experiment':'reported lead'})
  for i in range(19):simulation.advance_connection(c,1)
  now=simulation.current_day(c);here=loc(142);found=bool(c.execute('select 1 from actors where id=645 and current_location_id=?',(here,)).fetchone());surprise=None
  if found:surprise=note_perception(memory,'645','Sable Pike',str(here),name(here),'unknown','co-location',now,now)
  trace.append({'day':now,'search':here,'found':found});eid=simulation.log_event(c,simulation.SimEvent(now,'investigator_search','Investigator search',json.dumps({'trace':trace,'memory':memory}),source_actor_id=142,visibility='private'))
  out[branch]=dict(trace=trace,plan=plan,found=found,memory=memory,surprise=surprise,event=eid,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
