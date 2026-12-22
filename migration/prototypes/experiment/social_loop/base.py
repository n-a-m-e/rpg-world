import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent; root=p.parent
sys.path[:0]=[str(root/'newtests/Caerness-master'),'/tmp/benchnew/Maxim-main/src','/tmp/benchnew/Aevum-main/src']
from engine import db,simulation,health,model_gateway as mg
from maxim.decisions.nac import NAc
from aevum.character.decision import score_self_directed_action
out=[]
for branch in ['success','injury']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(root/'chain_health'/ (branch+'.db')) as a,sqlite3.connect(dest) as z:a.backup(z)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 n=NAc();n.load(str(root/'chain_health'/(branch+'.memory.json')),apply_decay=False);v=n.get_links_for_event('experiment')[0].predicted_value
 with db.connect() as c:
  mg.set_model_config(c,packet_dir=str(p/'packets'));r=mg.create_decision_request(c,99,'ACTIVE','chatgpt');rid=r['request_id'];payload=json.loads(c.execute('select input_json from model_requests where id=?',(rid,)).fetchone()[0]);opts=payload['candidate_options'];h=health.build_health_packet(c,99)
  char={'needs':{'fatigue':100-h['stamina_capacity'],'connection':50,'safety':100-h['functional_capacity']},'traits':{'rule_obedience':0},'activity_preferences':{},'recent_actions':[]}
  scored=[]
  for o in opts:
   kind=o['action_kind']; satisfies={'fatigue':40} if kind=='hold_position' else ({'safety':40,'connection':20} if kind=='social_request' else {'connection':40})
   a={'name':o['candidate_key'],'action_type':'rest' if kind=='hold_position' else 'socialize','satisfies':satisfies}
   score=score_self_directed_action(char,{'day':simulation.current_day(c),'hour':10},a)['score']
   scored.append({'key':o['candidate_key'],'score':score,'native_utility':o['utility_hint']})
  choice=max(scored,key=lambda x:(x['score'],x['native_utility']))
  mg.import_response(c,rid,json.dumps({'task_type':'npc_decision','request_id':rid,'proposal':{'candidate_key':choice['key'],'rationale':'Aevum score with native utility tie break'}}));result=mg.apply_model_request(c,rid)
  out.append({'branch':branch,'health':h,'memory':v,'options':opts,'scores':scored,'choice':choice,'result':result,'integrity':c.execute('pragma integrity_check').fetchone()[0],'foreign_keys':len(c.execute('pragma foreign_key_check').fetchall())})
  print(branch,scored,choice,result,flush=True)
(p/'results.json').write_text(json.dumps(out,indent=2))
