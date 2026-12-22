exec(open('/mnt/data/false_journey/run.py').read().split('out={}')[0])
out={}
for preferred in [198,199]:
 dest=p/f'{preferred}.db';dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'search_replan/False.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  day=lambda:simulation.current_day(c)
  loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
  n=NAc();n.load(str(r/'search_replan/False.json'),apply_decay=False)
  # controlled prior experience, not newly executed historical searches
  def learn(a,ok):return n.observe(event_type='social',event_signature=f'lead:{a}',outcome_type='result',outcome_signature='search_found',outcome_valence=Valence.POSITIVE if ok else Valence.NEGATIVE,delta_seconds=1.).predicted_value
  for a in [198,199]:learn(a,a==preferred)
  scores={};priors={}
  for a in [198,199]:
   assert loc(a)==loc(142)==12
   v=n.get_links_for_event(f'lead:{a}')[0].predicted_value;priors[a]=v
   char={'needs':{'connection':57},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*v},'recent_actions':[]}
   scores[a]=score_self_directed_action(char,{'day':day(),'hour':10},{'name':f'ask:{a}','action_type':'socialize','satisfies':{'connection':40}})['score']
  chosen=max(scores,key=scores.get);lead={198:5,199:51}[chosen]
  rumor=Rumor(f'Sable is in location {lead}',str(chosen),(0,0),confidence_level=.9).spread(str(chosen),'142',mutation_chance=0);rumor.decay(1)
  cid=belief.ensure_claim(c,f'sable-location:{lead}',rumor.content);e=belief.add_claim_evidence(c,cid,evidence_kind='testimony',summary=rumor.content,reliability=rumor.confidence_level,source_actor_id=chosen);state=belief.observe_claim(c,142,cid,e).as_dict();assert state['stance']=='accepts'
  ecology.start_travel(c,'actor',142,lead,metadata={'experiment':'source choice'})
  arrival=None;found=None;updated=None
  for _ in range(19):
   simulation.advance_connection(c,1)
   if arrival is None and loc(142)==lead:
    arrival=day();found=loc(645)==lead;updated=learn(chosen,found)
  assert arrival is not None
  n.save(str(p/f'{preferred}.json'),overwrite=True);m=NAc();m.load(str(p/f'{preferred}.json'),apply_decay=False);assert m.get_links_for_event(f'lead:{chosen}')[0].predicted_value==updated
  result=dict(priors=priors,scores=scores,chosen=chosen,lead=lead,arrival=arrival,found=found,updated=updated,day=day(),belief=state,reload=True)
  result['event']=simulation.log_event(c,simulation.SimEvent(day(),'investigator_search','Selected informant',json.dumps(result),source_actor_id=142,visibility='private'));result['integrity']=c.execute('pragma integrity_check').fetchone()[0];result['fk']=len(c.execute('pragma foreign_key_check').fetchall());out[preferred]=result
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
