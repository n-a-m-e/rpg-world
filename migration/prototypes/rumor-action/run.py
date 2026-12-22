import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest'; prior=p.parent/'rumor_branch'
sys.path[:0]=[str(r/'src/Caerness-master'),str(r/'src/Maxim-main/src'),str(r/'src/Aevum-main/src')]
from engine import db,simulation,model_gateway as mg
from maxim.decisions.nac import NAc
from aevum.character.decision import score_self_directed_action
out={}
for branch in ['correction','no_correction']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(prior/(branch+'.db')) as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  mg.set_model_config(c,packet_dir=str(p/branch)); n=NAc();n.load(str(prior/(branch+'-140.json')),apply_decay=False);v=n.get_links_for_event('mediator:99')[0].predicted_value
  r=mg.create_decision_request(c,140,'ACTIVE','chatgpt');rid=r['request_id'];opts=json.loads(c.execute('select input_json from model_requests where id=?',(rid,)).fetchone()[0])['candidate_options'];print(branch,v,opts,flush=True)
  scores=[]
  for o in opts:
   target=o['target_actor_id']; pref=v if target==99 else .5
   char={'needs':{'connection':57,'fatigue':30},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*pref,'rest':50},'recent_actions':[]}
   action={'name':o['candidate_key'],'action_type':'rest' if target is None else 'socialize','satisfies':{'fatigue':40} if target is None else {'connection':40}}
   scores.append(dict(key=o['candidate_key'],score=score_self_directed_action(char,{'day':simulation.current_day(c),'hour':10},action)['score'],utility=o['utility_hint']))
  choice=max(scores,key=lambda x:(x['score'],x['utility']))
  seen={x[0] for x in c.execute('select id from interactions')};day=simulation.current_day(c)
  mg.import_response(c,rid,json.dumps({'task_type':'npc_decision','request_id':rid,'proposal':{'candidate_key':choice['key'],'rationale':'Aevum score using saved report memory'}})); result=mg.apply_model_request(c,rid)
  simulation.advance_connection(c,7)
  interactions=[dict(x) for x in c.execute('select id,proposer_actor_id,recipient_actor_id,status from interactions where proposer_actor_id=140') if x['id'] not in seen]
  out[branch]=dict(value=v,scores=scores,choice=choice,result=result,interactions=interactions,day_start=day,day_end=simulation.current_day(c),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
  print(branch,out[branch],flush=True)
(p/'results.json').write_text(json.dumps(out,indent=2))
