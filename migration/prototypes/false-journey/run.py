import sys,os,json,sqlite3,glob
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src/Caerness-master'),str(r/'retest/src/Aevum-main/src'),str(r/'retest/src/Maxim-main/src'),glob.glob(str(r/'injury_mystery/src/one-sim*/sim'))[0],str(r/'rumor_branch/src/age-of-scribes-sse-main')]
from engine import db,simulation,ecology,belief
from aevum.character.decision import score_self_directed_action
from maxim.decisions.nac import NAc,Valence
from rumor_engine import Rumor
from onesim.tom import note_perception
out={}
for pressure in [20,90]:
 dest=p/f'{pressure}.db';dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'deception/90.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  day=simulation.current_day(c);loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0];name=lambda l:c.execute('select name from locations where id=?',(l,)).fetchone()[0]
  assert loc(99)==loc(142)==51
  # informant's knowledge is a fixture, independent of authoritative target location
  known=5;false=12
  char={'needs':{'connection':57,'family_responsibility':pressure},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':57,'family_duty':50},'recent_actions':[]}
  acts=[{'name':'disclose','action_type':'socialize','satisfies':{'connection':40}},{'name':'misdirect','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
  scores={a['name']:score_self_directed_action(char,{'day':day,'hour':10},a)['score'] for a in acts};choice=max(scores,key=scores.get);lead=known if choice=='disclose' else false
  rumor=Rumor(f'Sable is in {name(lead)}','99',(0,0),confidence_level=.9).spread('99','142',mutation_chance=0);rumor.decay(1)
  cid=belief.ensure_claim(c,f'sable-location:{lead}',rumor.content);e=belief.add_claim_evidence(c,cid,evidence_kind='testimony',summary=rumor.content,reliability=rumor.confidence_level,source_actor_id=99);state=belief.observe_claim(c,142,cid,e).as_dict()
  if state['stance']=='accepts' and lead!=loc(142):ecology.start_travel(c,'actor',142,lead,metadata={'experiment':'selected disclosure'})
  arrival=None
  for i in range(19):
   simulation.advance_connection(c,1)
   if arrival is None and loc(142)==lead:arrival=simulation.current_day(c)
  assert arrival is not None
  now=simulation.current_day(c);here=loc(142);found=bool(c.execute('select 1 from actors where id=645 and current_location_id=?',(here,)).fetchone());memory=json.loads((r/'deception/results.json').read_text())['90']['memory']
  if found:note_perception(memory,'645','Sable Pike',str(here),name(here),'unknown','co-location',now,now)
  n=NAc();n.load(str(r/'deception/90.json'),apply_decay=False);v=n.observe(event_type='social',event_signature='lead:99',outcome_type='result',outcome_signature='search_found',outcome_valence=Valence.POSITIVE if found else Valence.NEGATIVE,delta_seconds=1.).predicted_value;n.save(str(p/f'{pressure}.json'),overwrite=True)
  result=dict(arrival=arrival,travel_days=arrival-day,scores=scores,choice=choice,lead=lead,belief=state,day=now,location=here,found=found,expectation=v,memory=memory)
  result['event']=simulation.log_event(c,simulation.SimEvent(now,'investigator_search','Search outcome',json.dumps(result),source_actor_id=142,visibility='private'));result['integrity']=c.execute('pragma integrity_check').fetchone()[0];result['fk']=len(c.execute('pragma foreign_key_check').fetchall());out[pressure]=result
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
