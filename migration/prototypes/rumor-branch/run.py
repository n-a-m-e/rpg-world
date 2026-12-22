import sys,os,json,sqlite3,random
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest'
sys.path[:0]=[str(r/'src/Caerness-master'),str(r/'src/Maxim-main/src'),str(p/'src/age-of-scribes-sse-main')]
from engine import db,simulation,belief,relationships
from rumor_engine import Rumor
from maxim.decisions.nac import NAc,Valence
out={}
for label in ['correction','no_correction']:
 dest=p/(label+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'experienced.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest);random.seed(7)
 with db.connect() as c:
  day=simulation.current_day(c); eid=c.execute("select max(id) from events where event_type='mediation'").fetchone()[0] if False else None
  cid=belief.ensure_claim(c,'test:mediation-failed','The mediation between 437 and 486 failed')
  rumor=Rumor('The mediation failed','437',(0,0),confidence_level=.9)
  states={};memories={};events=[]
  for sender,recipient in [(437,140),(140,142),(142,143)]:
   rumor=rumor.spread(str(sender),str(recipient),mutation_chance=0);rumor.decay(1)
   e=belief.add_claim_evidence(c,cid,evidence_kind='testimony',summary=rumor.content,reliability=rumor.confidence_level,source_actor_id=sender)
   states[recipient]=[belief.observe_claim(c,recipient,cid,e).as_dict()]
  if label=='correction':
   e=belief.add_claim_evidence(c,cid,evidence_kind='observation',summary='Actual encounter succeeded',polarity='contradicts',reliability=1,source_actor_id=99)
   states[140].append(belief.observe_claim(c,140,cid,e).as_dict())
   e2=belief.add_claim_evidence(c,cid,evidence_kind='testimony',summary='Independent participant confirms success',polarity='contradicts',reliability=.95,source_actor_id=486)
   states[140].append(belief.observe_claim(c,140,cid,e2).as_dict())
  for actor,history in states.items():
   stance=history[-1]['stance']; n=NAc()
   if stance!='uncertain':
    n.observe(event_type='social',event_signature='mediator:99',outcome_type='report',outcome_signature='mediation',outcome_valence=Valence.NEGATIVE if stance=='accepts' else Valence.POSITIVE,delta_seconds=1.)
    memories[actor]=n.get_links_for_event('mediator:99')[0].predicted_value
   n.save(str(p/f'{label}-{actor}.json'),overwrite=True)
   before=relationships.relationship_view(c,actor,99)
   eid=simulation.log_event(c,simulation.SimEvent(day,'report_response','report_response',json.dumps(history),source_actor_id=actor,visibility='private'))
   delta={'accepts':-4,'rejects':4,'uncertain':0}[stance]
   relationships.record_relationship_effect(c,actor,99,day,source_kind='report_response',source_id=eid,summary=stance,trust_delta=delta)
   events.append(dict(actor=actor,before=before,after=relationships.relationship_view(c,actor,99)))
  out[label]=dict(states=states,memories=memories,relationships=events,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
