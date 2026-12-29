import sys,json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from rpg_world.characters import score_named_actions,expedition_action_values
import argparse
parser=argparse.ArgumentParser(description='Historical party value sweep; corrected model is the default')
parser.add_argument('--legacy-root', type=Path, required=True)
parser.add_argument('--source-root', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--model', choices=['corrected','historical'], default='corrected')
args=parser.parse_args()
r=args.source_root;sys.path[:0]=[str(r/'Maxim-main/src'),str(r/'Aevum-main/src')]
from maxim.decisions.nac import NAc
from aevum.character.decision import score_self_directed_action
s=json.loads((args.legacy_root/'skill_sweep/results.json').read_text()); probs={k:v/s['trials'] for k,v in s['success'].items()};out=[]
for actor,partner,solo in [(140,645,'navigator'),(645,140,'guard')]:
 n=NAc();n.load(str(args.legacy_root/'interdependence'/f'team-{actor}.json'),apply_decay=False);links=n.get_links_for_event(f'cooperate:{partner}');v=sum(x.predicted_value for x in links)/len(links)
 for reliability in [v,0.9,1.0]:
  for reward in [100,300,600]:
   for cost in [0,10,30]:
    # Reliability interpreted as probability companion participates; otherwise solo fallback.
    values=expedition_action_values(probs[solo],probs['team'],reliability,reward,cost,model=args.model)
    ev_s,ev_t=values['solo_ev'],values['team_ev']
    char={'needs':{'hunger':60,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':50,'family_duty':50},'recent_actions':[]}
    acts=values['actions']
    scores=score_named_actions(score_self_directed_action, char, lambda: {'day':138,'hour':10}, acts);out.append(dict(actor=actor,memory=v,reliability=reliability,reward=reward,cost=cost,solo_ev=ev_s,team_ev=ev_t,scores=scores,choice=max(scores,key=scores.get)))
args.output.write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
