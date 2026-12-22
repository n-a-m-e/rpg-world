exec(open('/mnt/data/false_journey/run.py').read().split('out={}')[0])
import hashlib,subprocess
from engine import relationships
sys.path.insert(0,glob.glob(str(r/'injury_mystery/src/emergent*'))[0]+'/src')
from emergent_rpg.world.demo import build_demo_world
from emergent_rpg.domain.models import Fact,FactInferenceRule
from emergent_rpg.engine.mystery import MysteryGraph
# Single SQLite transaction owns both world and specialist snapshots.
dest=p/'world.db';dest.unlink(missing_ok=True)
with sqlite3.connect(r/'search_replan/False.db') as a,sqlite3.connect(dest) as b:a.backup(b)
os.environ['CAERNESS_DB_PATH']=str(dest)
def digest(x):return hashlib.sha256(x).hexdigest()
with db.connect() as c:
 c.execute('create table integration_checkpoint (id integer primary key, day integer, payload text not null, memory blob not null, sha256 text not null)')
 day=lambda:simulation.current_day(c)
 loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
 name=lambda l:c.execute('select name from locations where id=?',(l,)).fetchone()[0]
 n=NAc();n.load(str(r/'search_replan/False.json'),apply_decay=False)
 memory=json.loads((r/'deception/results.json').read_text())['90']['memory']
 trace=[]; start=day();assert loc(142)==loc(198)==12
 def event(kind,data):
  eid=simulation.log_event(c,simulation.SimEvent(day(),kind,kind,json.dumps(data),source_actor_id=142,visibility='private'));trace.append(dict(day=day(),event=eid,kind=kind,data=data));return eid
 scores={}
 for a in [198,199]:
  assert loc(a)==loc(142)
  links=n.get_links_for_event(f'lead:{a}');v=links[0].predicted_value if links else .5
  char={'needs':{'connection':57},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*v},'recent_actions':[]}
  scores[a]=score_self_directed_action(char,{'day':day(),'hour':10},{'name':str(a),'action_type':'socialize','satisfies':{'connection':40}})['score']
 source=max(scores,key=scores.get);event('source_selection',{'scores':scores,'source':source})
 # Authored informant knowledge; no global target lookup for routing.
 lead={198:5,199:51}[source]; rumor=Rumor(f'Sable is in {name(lead)}',str(source),(0,0),confidence_level=.9).spread(str(source),'142',mutation_chance=0);rumor.decay(1)
 cid=belief.ensure_claim(c,f'sable-location:{lead}',rumor.content);e=belief.add_claim_evidence(c,cid,evidence_kind='testimony',summary=rumor.content,reliability=rumor.confidence_level,source_actor_id=source);state=belief.observe_claim(c,142,cid,e).as_dict();assert state['stance']=='accepts';event('lead_received',{'claim':cid,'destination':lead,'belief':state})
 ecology.start_travel(c,'actor',142,lead,metadata={'experiment':'unified'})
 for _ in range(60):
  simulation.advance_connection(c,1)
  if loc(142)==lead:break
 assert loc(142)==lead
 found=loc(645)==loc(142);assert found
 note_perception(memory,'645','Sable Pike',str(lead),name(lead),'unknown','co-location',day(),day())
 v=n.observe(event_type='social',event_signature=f'lead:{source}',outcome_type='result',outcome_signature='search_found',outcome_valence=Valence.POSITIVE,delta_seconds=1.).predicted_value
 event('search_result',{'found':found,'location':lead,'expectation':v})
 injury=c.execute('select id,onset_day,severity from health_conditions where actor_id=645').fetchone();assert injury
 w=build_demo_world();w.facts={k:Fact(id=k,proposition=t,source='campaign') for k,t in {'record':f'Condition {injury[0]} onset {injury[1]}','presence':'Sable located','confirmed':'Injury documented; responsibility unresolved'}.items()};w.inference_rules={'verify':FactInferenceRule(id='verify',premises={'record','presence'},conclusion='confirmed')};w.player_known_facts={'record','presence'}
 inferred=[x.fact_id for x in MysteryGraph.infer_events(w,w.player_id,1)];assert 'confirmed' in inferred
 k=belief.ensure_claim(c,'injury:645:documented','Injury documented; responsibility unresolved');ev=belief.add_claim_evidence(c,k,evidence_kind='observation',summary=w.facts['record'].proposition,reliability=1);belief.observe_claim(c,142,k,ev);event('medical_inference',{'condition':injury[0],'inferred':inferred})
 n.save(str(p/'memory.json'),overwrite=True);blob=(p/'memory.json').read_bytes();payload=dict(day=day(),actor=142,location=loc(142),subject=645,subject_location=loc(645),memory=memory,inferred=inferred,trace=trace,expectation=v,source=source)
 c.execute('insert into integration_checkpoint values(1,?,?,?,?)',(day(),json.dumps(payload),blob,digest(blob)))
with db.connect() as c:
 d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);assert d==simulation.current_day(c)==s['day'];assert digest(blob)==h;assert c.execute('select current_location_id from actors where id=142').fetchone()[0]==s['location'];(p/'restored.json').write_bytes(blob);m=NAc();m.load(str(p/'restored.json'),apply_decay=False);assert m.get_links_for_event(f'lead:{source}')[0].predicted_value==v
 result=dict(start=start,end=d,checkpoint=s,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()),reload=True)
(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
