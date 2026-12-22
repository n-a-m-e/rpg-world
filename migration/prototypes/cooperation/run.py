import sys,os,json,sqlite3,subprocess
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest/src';sys.path[:0]=[str(r/'Caerness-master'),str(r/'Maxim-main/src'),str(r/'Aevum-main/src')]
from engine import db,simulation,relationships
from maxim.decisions.nac import NAc,Valence
from aevum.character.decision import score_self_directed_action
out={}
for label,skill in [('full',4),('partial',1)]:
 dest=p/(label+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(p.parent/'quest_reconcile/equal.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 social=json.loads(subprocess.check_output([sys.executable,str(p/'worker.py'),'social',str(skill)]));success=social['resolution'][0]=='full_success'
 with db.connect() as c:
  day=simulation.current_day(c);eid=simulation.log_event(c,simulation.SimEvent(day,'mediation','adventurer dispute',json.dumps(social),source_actor_id=140,visibility='private'));scores=[]
  for actor,partner in [(140,645),(645,140)]:
   n=NAc();n.observe(event_type='social',event_signature=f'cooperate:{partner}',outcome_type='result',outcome_signature='settlement',outcome_valence=Valence.POSITIVE if success else Valence.NEGATIVE,delta_seconds=1.);v=n.get_links_for_event(f'cooperate:{partner}')[0].predicted_value;n.save(str(p/f'{label}-{actor}.json'),overwrite=True)
   if success:relationships.record_relationship_effect(c,actor,partner,day,source_kind='mediation',source_id=eid,summary='Full settlement',stance_delta=8,trust_delta=5)
   char={'needs':{'connection':57,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*v,'family_duty':50},'recent_actions':[]};acts=[{'name':'cooperate','action_type':'socialize','satisfies':{'connection':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}];sc={a['name']:score_self_directed_action(char,{'day':day,'hour':10},a)['score'] for a in acts};scores.append(dict(actor=actor,value=v,scores=sc,choice=max(sc,key=sc.get)))
  simulation.advance_connection(c,7);out[label]=dict(social=social,decisions=scores,day=simulation.current_day(c),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
