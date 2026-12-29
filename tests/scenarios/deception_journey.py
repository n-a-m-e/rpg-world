import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from rpg_world.characters import disclosure_scores, observe_historical_search
from rpg_world.information import publish_location_lead
from rpg_world.environment import actor_present_at,note_local_actor,start_report_guided_travel
from rpg_world.state import backup
import argparse, sys, os, json, sqlite3, hashlib, subprocess
from pathlib import Path
from datetime import datetime,timedelta

def main():
    parser=argparse.ArgumentParser(description='Deception and false journey scenarios')
    parser.add_argument('--source', type=Path, action='append', required=True, help='Trusted upstream import directory; repeat for each engine')
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--profile', choices=['deception','false-journey'], default='false-journey')
    parser.add_argument('--memory', type=Path, required=True, help='Prior results JSON')
    parser.add_argument('--prior-learning', type=Path, help='Prior Maxim snapshot for false journey')
    args=parser.parse_args()
    p=args.output.resolve(); p.mkdir(parents=True, exist_ok=False)
    sys.path[:0]=[str(x.resolve()) for x in args.source]
    from engine import db,simulation,ecology,belief
    from aevum.character.decision import score_self_directed_action
    from maxim.decisions.nac import NAc,Valence
    from rumor_engine import Rumor
    from onesim.tom import note_perception
    out={}
    for pressure in [20,90]:
     dest=p/f'{pressure}.db';assert not dest.exists()
     backup(args.database, dest)
     os.environ['CAERNESS_DB_PATH']=str(dest)
     with db.connect() as c:
      day=simulation.current_day(c);loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0];name=lambda l:c.execute('select name from locations where id=?',(l,)).fetchone()[0]
      assert loc(99)==loc(142)==51
      # informant's knowledge is a fixture, independent of authoritative target location
      known=5;false=12 if args.profile=='false-journey' else 51
      char={'needs':{'connection':57,'family_responsibility':pressure},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':57,'family_duty':50},'recent_actions':[]}
      decision=disclosure_scores(lambda ch,w,act:score_self_directed_action(ch,w,act)['score'],char,{'day':day,'hour':10},known,false)
      scores,choice,lead=decision['scores'],decision['choice'],decision['lead']
      rumor,cid,state=publish_location_lead(c,belief,Rumor,99,142,lead,f'Sable is in {name(lead)}',claim_key=f'sable-location:{lead}')
      start_report_guided_travel(c,ecology,142,lead,state['stance'],metadata={'experiment':'selected disclosure'})
      arrival=None
      for i in range(19):
       simulation.advance_connection(c,1)
       if arrival is None and loc(142)==lead:arrival=simulation.current_day(c)
      if args.profile=='false-journey':assert arrival is not None
      now=simulation.current_day(c);here=loc(142);found=actor_present_at(c,645,here);memory=json.loads(args.memory.read_text())['90' if args.profile=='false-journey' else 'none']['memory']
      note_local_actor(c,note_perception,memory,142,645,label='Sable Pike',attitude='unknown',evidence='co-location',tick=now,day=now)
      n=NAc()
      if args.profile=='false-journey':
       if args.prior_learning is None:raise ValueError('--prior-learning required for false-journey')
       n.load(str(args.prior_learning),apply_decay=False)
      v=observe_historical_search(n,99,found,Valence);n.save(str(p/f'{pressure}.json'),overwrite=True)
      result=dict(scores=scores,choice=choice,lead=lead,belief=state,day=now,location=here,found=found,expectation=v,memory=memory)
      if args.profile=='false-journey':result.update(arrival=arrival,travel_days=arrival-day)
      result['event']=simulation.log_event(c,simulation.SimEvent(now,'investigator_search','Search outcome',json.dumps(result),source_actor_id=142,visibility='private'));result['integrity']=c.execute('pragma integrity_check').fetchone()[0];result['fk']=len(c.execute('pragma foreign_key_check').fetchall());out[pressure]=result
    (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))

if __name__ == "__main__":
    main()
