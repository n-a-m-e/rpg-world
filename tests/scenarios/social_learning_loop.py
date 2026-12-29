"""Historical global and recipient-specific social learning scenarios."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from rpg_world.state import backup
from rpg_world.characters import historical_social_scores, observe_historical_social_response,apply_native_decision,resolved_social_outcomes,native_social_request
import argparse, sys, os, json, sqlite3
from pathlib import Path

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--profile', choices=['global','recipient'], default='recipient')
 for name in ['caerness','maxim','aevum','database','output']:
  parser.add_argument('--'+name, type=Path, required=True)
 args=parser.parse_args()
 p=args.output.resolve()
 source=args.database.resolve(strict=True)
 sys.path[:0]=[str(x.resolve(strict=True)) for x in (args.caerness,args.maxim,args.aevum)]
 p.mkdir(parents=True, exist_ok=False)
 from engine import db,simulation,health,model_gateway as mg
 from maxim.decisions.nac import NAc
 from maxim.decisions.causal_link import Valence
 from aevum.character.decision import score_self_directed_action
 out=[]
 for branch in [('recipient' if args.profile=='recipient' else 'adaptive'),'neutral']:
  dest=p/(branch+'.db')
  backup(source, dest)
  os.environ['CAERNESS_DB_PATH']=str(dest)
  n=NAc();seen=set()
  with db.connect() as c:
   mg.set_model_config(c,packet_dir=str(p/branch));seen.update(x[0] for x in c.execute('select id from interactions where proposer_actor_id=99'))
   for i in range(12 if args.profile=='recipient' else 6):
    links=n.get_links_for_event('socialize');v=links[0].predicted_value if links else .5
    rid,opts,h=native_social_request(c,mg,health,99)
    scored,choice=historical_social_scores(score_self_directed_action,lambda: {"day":simulation.current_day(c),"hour":10},opts,h,n,recipient=args.profile=='recipient', learned=branch!='neutral', include_expectation=args.profile=='recipient')
    result=apply_native_decision(c,mg,rid,choice['key'],'Aevum score with native utility tie break')
    simulation.advance_connection(c,7)
    resolved=[]
    for x in resolved_social_outcomes(c,99,seen):
     seen.add(x['id']);resolved.append(dict(x));observe_historical_social_response(n,Valence,x['status'],x['recipient_actor_id'],recipient=args.profile=='recipient')
    out.append({'branch':branch,'resolved':resolved,'health':h,'memory':v,'options':opts,'scores':scored,'choice':choice,'result':result,'integrity':c.execute('pragma integrity_check').fetchone()[0],'foreign_keys':len(c.execute('pragma foreign_key_check').fetchall())})
    print(branch,v,choice,resolved,flush=True)
   n.save(str(p/(branch+'.memory.json')))
 (p/'results.json').write_text(json.dumps(out,indent=2))

if __name__ == "__main__":
 main()
