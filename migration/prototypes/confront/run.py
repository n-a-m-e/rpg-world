exec(open('/mnt/data/false_journey/run.py').read().split('out={}')[0])
from engine import relationships
import subprocess
out={}
for skill in [1,4]:
 dest=p/f'{skill}.db';dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'source_choice/199.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  day=lambda:simulation.current_day(c)
  loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
  ecology.start_travel(c,'actor',142,12,metadata={'experiment':'return to informant'})
  for i in range(10):
   simulation.advance_connection(c,1)
   if loc(142)==12:break
  assert loc(142)==loc(199)==12
  social=json.loads(subprocess.check_output([sys.executable,str(r/'retest/worker.py'),'social',str(skill)]))
  full=social['resolution'][0]=='full_success'
  eid=simulation.log_event(c,simulation.SimEvent(day(),'informant_dispute','Dispute over failed lead',json.dumps(social),source_actor_id=142,visibility='private'))
  relationships.record_relationship_effect(c,142,199,day(),source_kind='mediation',source_id=eid,summary='Experimental dispute outcome',stance_delta=8 if full else -8,trust_delta=5 if full else -5)
  rel=c.execute('select stance,trust from relationships where actor_a_id=142 and actor_b_id=199').fetchone()
  n=NAc();n.load(str(r/'source_choice/199.json'),apply_decay=False)
  v=n.observe(event_type='social',event_signature='dispute:199',outcome_type='result',outcome_signature='resolution',outcome_valence=Valence.POSITIVE if full else Valence.NEGATIVE,delta_seconds=1.).predicted_value
  n.save(str(p/f'{skill}.json'),overwrite=True)
  out[skill]=dict(day=day(),location=loc(142),social=social,relationship=list(rel),expectation=v,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
