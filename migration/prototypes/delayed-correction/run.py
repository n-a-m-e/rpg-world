import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent; root=p.parent;r=root/'retest/src'
sys.path[:0]=[str(r/'Caerness-master'),str(r/'Maxim-main/src'),str(r/'Aevum-main/src')]
from engine import db,simulation,model_gateway as mg,belief,relationships
from maxim.decisions.nac import NAc,Valence
from aevum.character.decision import score_self_directed_action
out={}
for branch in ['delayed','control']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(root/'rumor_feedback'/'no_correction.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 n=NAc();n.load(str(root/'rumor_feedback'/'no_correction-memory.json'),apply_decay=False)
 def value(target):
  links=n.get_links_for_event('mediator:99' if target==99 else f'partner:{target}');weights=[x.observation_count*(2 if x.outcome_type=='result' else 1) for x in links];return sum(x.predicted_value*w for x,w in zip(links,weights))/sum(weights) if weights else .5
 seen={x[0] for h in json.loads((root/'rumor_feedback/results.json').read_text())['no_correction']['history'] for x in h['learned']}; history=[]; correction=[]
 with db.connect() as c:
  mg.set_model_config(c,packet_dir=str(p/branch))
  if branch=='delayed':
   cid=belief.ensure_claim(c,'test:mediation-failed','The mediation between 437 and 486 failed')
   for kind,source,rel in [('observation',99,1),('testimony',486,.95)]:
    e=belief.add_claim_evidence(c,cid,evidence_kind=kind,summary='Delayed confirmation of successful mediation',polarity='contradicts',reliability=rel,source_actor_id=source)
    correction.append(belief.observe_claim(c,140,cid,e).as_dict())
   if correction[-1]['stance']=='rejects':
    n.observe('social','mediator:99','report','mediation',Valence.POSITIVE,1.)
    eid=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),'delayed_correction','delayed_correction',json.dumps(correction),source_actor_id=140,visibility='private'))
    relationships.record_relationship_effect(c,140,99,simulation.current_day(c),source_kind='report_response',source_id=eid,summary='Delayed correction',trust_delta=8)
  for cycle in range(4):
   learned=[]
   for x in c.execute('select id,recipient_actor_id,status from interactions where proposer_actor_id=140'):
    i,t,s=x
    if i in seen or s not in ('accepted','rejected','declined','refused'):continue
    seen.add(i);before=value(t);n.observe('social','mediator:99' if t==99 else f'partner:{t}','result','response',Valence.POSITIVE if s=='accepted' else Valence.NEGATIVE,1.);learned.append([i,t,s,before,value(t)])
   rid=mg.create_decision_request(c,140,'ACTIVE','chatgpt')['request_id'];opts=json.loads(c.execute('select input_json from model_requests where id=?',(rid,)).fetchone()[0])['candidate_options'];scores=[]
   for o in opts:
    t=o['target_actor_id'];char={'needs':{'connection':57,'fatigue':30},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*value(t),'rest':50},'recent_actions':[]};action={'name':o['candidate_key'],'action_type':'rest' if t is None else 'socialize','satisfies':{'fatigue':40} if t is None else {'connection':40}};scores.append((score_self_directed_action(char,{'day':simulation.current_day(c),'hour':10},action)['score'],o['utility_hint'],o['candidate_key']))
   choice=max(scores);mg.import_response(c,rid,json.dumps({'task_type':'npc_decision','request_id':rid,'proposal':{'candidate_key':choice[2],'rationale':'Learn from resolved interactions'}}));result=mg.apply_model_request(c,rid);history.append(dict(day=simulation.current_day(c),learned=learned,choice=choice,result=result));simulation.advance_connection(c,7)
  out[branch]=dict(correction=correction,values={t:value(t) for t in [99,142,645]},seen=sorted(seen),history=history,interactions=[dict(x) for x in c.execute('select id,recipient_actor_id,status from interactions where proposer_actor_id=140')],day=simulation.current_day(c),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
  n.save(str(p/f'{branch}-memory.json'),overwrite=True)
  print(branch,json.dumps(out[branch]),flush=True)
(p/'results.json').write_text(json.dumps(out,indent=2))
