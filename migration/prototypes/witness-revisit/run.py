import sys,os,json,sqlite3,glob
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src/Caerness-master'),glob.glob(str(r/'injury_mystery/src/one-sim*/sim'))[0]]
from engine import db,simulation,ecology,belief
from onesim.tom import note_perception,stale_belief
out={}
for branch in ['visit','remote']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'injury_mystery/medical_record.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  def loc(a):return c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
  def name(l):return c.execute('select name from locations where id=?',(l,)).fetchone()[0]
  day=simulation.current_day(c); target=loc(645); origin=loc(142); print(branch,day,origin,target,flush=True)
  # historical location from pre-expedition checkpoint, not a fabricated current observation
  with sqlite3.connect(r/'invite/20.db') as old:
   prior=old.execute('select current_location_id from actors where id=645').fetchone()[0]; observer=old.execute('select current_location_id from actors where id=142').fetchone()[0]
  assert prior==observer
  memory={};note_perception(memory,'645','Sable Pike',str(prior),name(prior),'unknown','last co-location',139,139)
  stale=stale_belief(memory,[('645','Sable Pike')],lambda _:str(loc(645)))
  plan=None
  if branch=='visit':plan=ecology.start_travel(c,'actor',142,target,metadata={'experiment':'witness revisit'})
  for i in range(19):simulation.advance_connection(c,1)
  now=simulation.current_day(c); surprise=None
  if loc(142)==loc(645):surprise=note_perception(memory,'645','Sable Pike',str(loc(645)),name(loc(645)),'unknown','co-location',now,now)
  eid=simulation.log_event(c,simulation.SimEvent(now,'investigator_location_knowledge','Investigator location knowledge',json.dumps(memory),source_actor_id=142,visibility='private'))
  out[branch]=dict(start=day,end=now,origin=origin,target=target,observer_end=loc(142),subject_end=loc(645),stale_before=stale,stale_after=stale_belief(memory,[('645','Sable Pike')],lambda _:str(loc(645))),surprise=surprise,memory=memory,event=eid,plan=plan,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
