import sys,json
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src/Maxim-main/src'),str(r/'retest/src/Aevum-main/src')]
from maxim.decisions.nac import NAc,Valence
from aevum.character.decision import score_self_directed_action
# Learn only from verified search outcomes, not from authoritative remote location.
results=json.loads((r/'search_lead/results.json').read_text());out={}
for branch in ['accurate','misleading','none']:
 n=NAc();trace=[]
 for count in range(1,6):
  if branch!='none':
   link=n.observe(event_type='social',event_signature='lead:99',outcome_type='result',outcome_signature='search_found',outcome_valence=Valence.POSITIVE if results[branch]['found'] else Valence.NEGATIVE,delta_seconds=1.)
   v=link.predicted_value
  else:v=.5
  char={'needs':{'connection':57,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*v,'family_duty':50},'recent_actions':[]}
  acts=[{'name':'ask_same','action_type':'socialize','satisfies':{'connection':40}},{'name':'other_priority','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
  scores={a['name']:score_self_directed_action(char,{'day':256,'hour':10},a)['score'] for a in acts};trace.append(dict(count=count,value=v,scores=scores,choice=max(scores,key=scores.get)))
 if branch!='none':
  n.save(str(p/f'{branch}.json'),overwrite=True);m=NAc();m.load(str(p/f'{branch}.json'),apply_decay=False);assert m.get_links_for_event('lead:99')[0].predicted_value==v
 out[branch]=trace
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
