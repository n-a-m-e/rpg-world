exec(open('/mnt/data/false_journey/run.py').read().split('out={}')[0])
from engine import relationships
out={}
for skill in [1,4]:
 dest=p/f'{skill}.db';dest.unlink(missing_ok=True)
 with sqlite3.connect(r/f'confront/{skill}.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 n=NAc();n.load(str(r/f'confront/{skill}.json'),apply_decay=False)
 with db.connect() as c:
  day=simulation.current_day(c)
  vals={k:n.get_links_for_event(k)[0].predicted_value for k in ['lead:199','dispute:199']}
  scores={}
  for name,key in [('ask','lead:199'),('reconcile','dispute:199'),('family',None)]:
   char={'needs':{'connection':57,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*vals.get(key,.5),'family_duty':50},'recent_actions':[]}
   act={'name':name,'action_type':'socialize' if key else 'family_duty','satisfies':{'connection' if key else 'family_responsibility':40}}
   scores[name]=score_self_directed_action(char,{'day':day,'hour':10},act)['score']
  choice=max(scores,key=scores.get)
  result=dict(day=day,values=vals,scores=scores,choice=choice)
  result['event']=simulation.log_event(c,simulation.SimEvent(day,'dispute_followup','Follow-up activity selected',json.dumps(result),source_actor_id=142,visibility='private'))
  result['integrity']=c.execute('pragma integrity_check').fetchone()[0];result['fk']=len(c.execute('pragma foreign_key_check').fetchall());out[skill]=result
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
