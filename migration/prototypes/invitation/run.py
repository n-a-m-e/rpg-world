import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest/src';sys.path[:0]=[str(r/'Caerness-master'),str(r/'Maxim-main/src'),str(r/'Aevum-main/src')]
from engine import db,simulation,opportunity
from engine.interactions import apply_player_response
from maxim.decisions.nac import NAc,Valence
from aevum.character.decision import score_self_directed_action
out=[]
for family in [20,90]:
 dest=p/f'{family}.db';dest.unlink(missing_ok=True)
 with sqlite3.connect(p.parent/'interdependence/team.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  day=simulation.current_day(c);n=NAc();n.load(str(p.parent/'interdependence/team-645.json'),apply_decay=False);v=n.get_links_for_event('cooperate:140')[0].predicted_value
  char={'needs':{'connection':57,'family_responsibility':family},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*v,'family_duty':50},'recent_actions':[]}
  acts=[{'name':'accept','action_type':'socialize','satisfies':{'connection':40}},{'name':'reject','action_type':'family_duty','satisfies':{'family_responsibility':40}}];scores={a['name']:score_self_directed_action(char,{'day':day,'hour':10},a)['score'] for a in acts};choice=max(scores,key=scores.get)
  pid=opportunity.create_proposal(c,140,'commission','trade','Joint expedition invitation',target_actor_id=645,metadata={'experiment':'invitation','reward_share':0.5});opportunity.add_term(c,pid,'supply_commitment',value={'quantity':5,'good':'food'});iid=opportunity.present_proposal(c,pid);response=apply_player_response(c,iid,645,choice,day)
  print(choice,response,flush=True)
  n=NAc();n.load(str(p.parent/'interdependence/team-140.json'),apply_decay=False);link=n.observe(event_type='social',event_signature='invite:645',outcome_type='result',outcome_signature='response',outcome_valence=Valence.POSITIVE if choice=='accept' else Valence.NEGATIVE,delta_seconds=1.);n.save(str(p/f'{family}.json'),overwrite=True)
  simulation.advance_connection(c,1);out.append(dict(family=family,scores=scores,choice=choice,response=str(response),proposal=dict(c.execute('select * from opportunity_proposals where id=?',(pid,)).fetchone()),interaction=dict(c.execute('select * from interactions where id=?',(iid,)).fetchone()),memory=link.predicted_value,day=simulation.current_day(c),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall())))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
