import sys,json
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest/src';sys.path[:0]=[str(r/'Maxim-main/src'),str(r/'Aevum-main/src')]
from maxim.decisions.nac import NAc
from aevum.character.decision import score_self_directed_action
s=json.loads((p.parent/'skill_sweep/results.json').read_text()); probs={k:v/s['trials'] for k,v in s['success'].items()};out=[]
for actor,partner,solo in [(140,645,'navigator'),(645,140,'guard')]:
 n=NAc();n.load(str(p.parent/'interdependence'/f'team-{actor}.json'),apply_decay=False);links=n.get_links_for_event(f'cooperate:{partner}');v=sum(x.predicted_value for x in links)/len(links)
 for reliability in [v,0.9,1.0]:
  for reward in [100,300,600]:
   for cost in [0,10,30]:
    # Reliability interpreted as probability companion participates; otherwise solo fallback.
    team_p=reliability*probs['team']+(1-reliability)*probs[solo]; ev_s=probs[solo]*reward;ev_t=reliability*(probs['team']*reward/2-cost)+(1-reliability)*ev_s
    char={'needs':{'hunger':60,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':50,'family_duty':50},'recent_actions':[]}
    acts=[{'name':k,'action_type':'train','satisfies':{'hunger':max(0,min(100,ev/3))}} for k,ev in [('solo',ev_s),('team',ev_t)]]+[{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
    scores={a['name']:score_self_directed_action(char,{'day':138,'hour':10},a)['score'] for a in acts};out.append(dict(actor=actor,memory=v,reliability=reliability,reward=reward,cost=cost,solo_ev=ev_s,team_ev=ev_t,scores=scores,choice=max(scores,key=scores.get)))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
