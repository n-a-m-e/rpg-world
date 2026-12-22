exec(open('/mnt/data/false_journey/run.py').read().split('out={}')[0].replace('p=Path(__file__).parent;r=p.parent','p=Path(__file__).parent;r=p.parent'))
out={}
for available in [False,True]:
 dest=p/f'{available}.db';dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'deception/90.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
  day=lambda:simulation.current_day(c)
  n=NAc();n.load(str(r/'deception/90.json'),apply_decay=False)
  def travel(lead):
   ecology.start_travel(c,'actor',142,lead,metadata={'experiment':'search replan'})
   for _ in range(60):
    simulation.advance_connection(c,1)
    if loc(142)==lead:return day()
   raise RuntimeError('not arrived')
  def learn(source,found):return n.observe(event_type='social',event_signature=f'lead:{source}',outcome_type='result',outcome_signature='search_found',outcome_valence=Valence.POSITIVE if found else Valence.NEGATIVE,delta_seconds=1.).predicted_value
  arrival=travel(12);assert loc(645)!=loc(142);v=learn(99,False)
  cands=[('return',v,51),('stop',.5,None)]
  if available and loc(198)==loc(142):cands.append(('ask_local',.5,198))
  scores={}
  for label,pref,target in cands:
   char={'needs':{'connection':57,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*pref,'family_duty':50},'recent_actions':[]}
   act={'name':label,'action_type':'family_duty' if label=='stop' else 'socialize','satisfies':{'family_responsibility' if label=='stop' else 'connection':40}}
   scores[label]=score_self_directed_action(char,{'day':day(),'hour':10},act)['score']
  # configured urgency for asking a local source, not a learned preference
  if 'ask_local' in scores:
   char={'needs':{'connection':65},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':50},'recent_actions':[]};scores['ask_local']=score_self_directed_action(char,{'day':day(),'hour':10},{'name':'ask_local','action_type':'socialize','satisfies':{'connection':40}})['score']
  choice=max(scores,key=scores.get);found=False;confidence=None
  if choice=='ask_local':
   rumor=Rumor('Sable is in Mornlight Isles','198',(0,0),confidence_level=.9).spread('198','142',mutation_chance=0);rumor.decay(1)
   cid=belief.ensure_claim(c,'sable-location:5',rumor.content);e=belief.add_claim_evidence(c,cid,evidence_kind='testimony',summary=rumor.content,reliability=rumor.confidence_level,source_actor_id=198);state=belief.observe_claim(c,142,cid,e).as_dict();confidence=state
   if state['stance']=='accepts':travel(5);found=loc(645)==loc(142);learn(198,found)
  elif choice=='return':travel(51)
  n.save(str(p/f'{available}.json'),overwrite=True)
  result=dict(arrival=arrival,expectation=v,scores=scores,choice=choice,found=found,day=day(),location=loc(142),belief=confidence)
  result['event']=simulation.log_event(c,simulation.SimEvent(day(),'investigator_search','Replanned search',json.dumps(result),source_actor_id=142,visibility='private'));result['integrity']=c.execute('pragma integrity_check').fetchone()[0];result['fk']=len(c.execute('pragma foreign_key_check').fetchall());out[str(available)]=result
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
