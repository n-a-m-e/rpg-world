import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'newtests/Caerness-master'),'/tmp/benchnew/Maxim-main/src','/tmp/benchnew/Aevum-main/src','/tmp/benchnew/age-of-scribes-sse-main']
from engine import db,simulation,belief
from maxim.decisions.nac import NAc
from aevum.character.decision import score_self_directed_action
from rumor_engine import Rumor
import random
results={}
for label in ['experienced','novice']:
 dest=p/(label+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'drama_feedback'/ (label+'.db')) as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 n=NAc();n.load(str(r/'drama_feedback'/(label+'.json')),apply_decay=False);v=n.get_links_for_event('manor_mediation')[0].predicted_value
 with db.connect() as c:
  day=simulation.current_day(c); events=[]
  def event(kind,data,parent):
   eid=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),kind,kind,json.dumps(dict(parent=parent,data=data)),source_actor_id=99,visibility='private'));events.append(dict(id=eid,kind=kind,data=data,parent=parent));return eid
  prior=json.loads((r/'drama_feedback/results.json').read_text())[label]; parent=prior['events'][-1]['id']; assert c.execute('select 1 from events where id=?',(parent,)).fetchone()
  # Equal immediate need pressure; vary only learned activity preference in scoring.
  char={'needs':{'connection':50,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*v,'family_duty':50},'recent_actions':[]}
  actions=[{'name':'mediate','action_type':'socialize','satisfies':{'connection':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
  sweep=[]
  for need in range(40,71):
   char['needs']['connection']=need
   ss={a['name']:score_self_directed_action(char,{'day':day,'hour':10},a)['score'] for a in actions};sweep.append(dict(need=need,scores=ss,choice=max(ss,key=ss.get)))
  char['needs']['connection']=50
  scores={a['name']:score_self_directed_action(char,{'day':day,'hour':10},a)['score'] for a in actions};choice=max(scores,key=scores.get);eid=event('learned_followup_choice',dict(value=v,scores=scores,choice=choice),parent)
  # Actual prior policy outcome, communicated as a report, not objective omniscience.
  policy=prior['events'][1]['data']['action']; random.seed(7)
  rumor=Rumor('The lord granted a rent concession' if policy=='CONCEDE' else 'The lord made no concession','99',(0,0),confidence_level=.9,rumor_id='policy:'+label)
  cid=belief.ensure_claim(c,'policy-report:'+label,rumor.content,authoritative_event_id=prior['events'][1]['id']); transmissions=[]
  for sender,recipient in [(99,140),(140,142),(142,143)]:
   simulation.advance_connection(c,1);rumor=rumor.spread(str(sender),str(recipient),mutation_chance=0);rumor.decay(1)
   e=belief.add_claim_evidence(c,cid,evidence_kind='testimony',summary=rumor.content,reliability=rumor.confidence_level); b=belief.observe_claim(c,recipient,cid,e); transmissions.append(dict(sender=sender,recipient=recipient,confidence=rumor.confidence_level,belief=str(b)));eid=event('policy_report_transmission',transmissions[-1],eid)
  results[label]=dict(sweep=sweep,choice=choice,scores=scores,value=v,policy=policy,transmissions=transmissions,events=events,day=simulation.current_day(c),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
  print(label,results[label],flush=True)
(p/'results.json').write_text(json.dumps(results,indent=2))
