import sys,os,json,sqlite3,random
from pathlib import Path
p=Path(__file__).parent; root=p.parent
sys.path[:0]=[str(root/'newtests/Caerness-master'),'/tmp/benchnew/Maxim-main/src','/tmp/benchnew/Aevum-main/src']
from engine import db,simulation,health,model_gateway as mg
from maxim.decisions.nac import NAc
from maxim.decisions.causal_link import Valence
from aevum.character.decision import score_self_directed_action
out=[]
with sqlite3.connect(root/'native_chain/injury.db') as c:
 ids=[99,140,142,146,139,141,143,144,145,147]
 ids+= [x[0] for x in c.execute("select id from actors where actor_type='character' and status='active' order by id") if x[0] not in ids][:90]
for branch in ['recipient','neutral']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(root/'native_chain'/'injury.db') as a,sqlite3.connect(dest) as z:a.backup(z)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 mem={i:NAc() for i in ids};seen=set();tracked={}
 with db.connect() as c:
  mg.set_model_config(c,packet_dir=str(p/branch))
  for i in range(12):
   for actor in random.Random(123+i).sample(ids,len(ids)):
    n=mem[actor]
    links=n.get_links_for_event('socialize');v=links[0].predicted_value if links else .5
    r=mg.create_decision_request(c,actor,'ACTIVE','chatgpt');rid=r['request_id'];payload=json.loads(c.execute('select input_json from model_requests where id=?',(rid,)).fetchone()[0]);opts=payload['candidate_options'];h=health.build_health_packet(c,actor)
    char={'needs':{'fatigue':100-h['stamina_capacity'],'connection':50,'safety':100-h['functional_capacity']},'traits':{'rule_obedience':0},'activity_preferences':{},'recent_actions':[]}
    scored=[]
    for o in opts:
     kind=o['action_kind']; satisfies={'fatigue':40} if kind=='hold_position' else ({'safety':40,'connection':20} if kind=='social_request' else {'connection':40})
     a={'name':o['candidate_key'],'action_type':'rest' if kind=='hold_position' else 'socialize','satisfies':satisfies}
     key='socialize:'+str(o['target_actor_id']); links=n.get_links_for_event(key); pref=links[0].predicted_value if links else .5; char['activity_preferences']={'socialize':100*pref if branch=='recipient' else 50}
     score=score_self_directed_action(char,{'day':simulation.current_day(c),'hour':10},a)['score']
     scored.append({'key':o['candidate_key'],'score':score,'native_utility':o['utility_hint'],'recipient_expectation':pref})
    choice=max(scored,key=lambda x:(x['score'],x['native_utility']))
    before=c.execute("select coalesce(max(id),0) from interactions").fetchone()[0]
    mg.import_response(c,rid,json.dumps({'task_type':'npc_decision','request_id':rid,'proposal':{'candidate_key':choice['key'],'rationale':'Aevum score with native utility tie break'}}));result=mg.apply_model_request(c,rid)
    for x in c.execute("select id,recipient_actor_id from interactions where id>? and proposer_actor_id=?",(before,actor)):tracked[x[0]]=(actor,x[1])
    out.append(dict(branch=branch,cycle=i,actor=actor,choice=choice,result=result))
   simulation.advance_connection(c,7)
   for x in c.execute("select id,status,recipient_actor_id from interactions where status in ('accepted','rejected','declined','refused')"):
    if x['id'] in seen or x['id'] not in tracked:continue
    seen.add(x['id']);actor,target=tracked[x['id']];mem[actor].observe('action','socialize:'+str(target),'result','response',Valence.POSITIVE if x['status']=='accepted' else Valence.NEGATIVE,1.)
    out.append(dict(branch=branch,cycle=i,actor=actor,outcome=dict(x)))
   print(branch,i,len(tracked),len(seen),flush=True)
  out.append(dict(branch=branch,integrity=c.execute('pragma integrity_check').fetchone()[0],foreign_keys=len(c.execute('pragma foreign_key_check').fetchall())))
  for actor,n in mem.items():n.save(str(p/f'{branch}-{actor}.json'))
(p/'results.json').write_text(json.dumps(out,indent=2))
