"""Checkpoint verification scenarios."""
import sys
from pathlib import Path

# Permit isolated execution from outside the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.scenarios import scenario_command, preserve_database_path
from rpg_world.state import assert_database_integrity, exploration_time
from rpg_world.state import backup, digest, sha
from tests.scenarios import persist_checkpoint_payload, has_integration_receipt, record_integration_receipt
import sqlite3, json, glob, subprocess
from rpg_world.characters import validate_actor_memories, resave_memory_at_clock
from rpg_world.story import social_interaction_candidates
from rpg_world.story import recognize_relationships, relationship_projection as social_projection
from rpg_world.environment import colocated_pairs,note_local_actor,actors_colocated
from rpg_world.runtime import perceived_state
from rpg_world.information import assign_pending_investigation, read_espionage_state, synchronize_pending_mission, advance_espionage
from rpg_world.upstream import load_story_recognizer, run_worker

# Cross refresh
def recognize(c, ns):
 pairs,_=recognize_relationships(c,ns['StoryRecognizer'],('_excavate_rivalries',))
 return pairs['_excavate_rivalries']

def social_refresh(c, ns):
 d,t=exploration_time(c)
 pairs=recognize(c,ns)
 local=colocated_pairs(c,pairs)
 assert (140,645) not in pairs
 return dict(day=d,tick=t,rivalries=pairs,local_rivalries=local,
             family_pair=[140,645],family_is_rivalry=False)

def social_candidates(c, recognizer):
    _,tick=exploration_time(c)
    return social_interaction_candidates(c,social_projection(c,recognizer),tick)


def social_profile_state(c,recognizer,profile):
    if profile=='social-candidates':
        return social_candidates(c,recognizer)
    if profile=='social-projection':
        return social_projection(c,recognizer)
    raise ValueError('Unknown social verification profile')


def social_candidate_probe(c,recognizer,profile):
    """Compute the current projection, probe invalidation, and roll back."""
    is_candidates=profile=='social-candidates'
    original=digest(c)
    c.execute('begin immediate')
    try:
        day,tick=exploration_time(c)
        before=social_profile_state(c,recognizer,profile)
        if is_candidates:
            assert len({x['key'] for x in before})==len(before)
            item=next(x for x in before if x['kind']=='mediation')
            a,b=item['actor'],item['target']
        else:
            a,b=before['rivalries'][0]
        c.execute('update relationships set stance=0 where actor_a_id=? and actor_b_id=?',(a,b))
        after=social_profile_state(c,recognizer,profile)
        if is_candidates:
            assert item['key'] not in {x['key'] for x in after}
        else:
            assert (a,b) not in after['rivalries'] and before['relationship_hash']!=after['relationship_hash']
    finally:
        c.rollback()
    assert digest(c)==original and social_profile_state(c,recognizer,profile)==before
    assert_database_integrity(c)
    result=dict(day=day,tick=tick,projection=before,invalidation=True,rollback=True)
    if is_candidates:
        return dict(result,count=len(before),mediation=sum(x['kind']=='mediation' for x in before),
                    friendship=sum(x['kind']=='friendship_conversation' for x in before))
    return dict(result,rivalries=len(before['rivalries']),asymmetric_friendships=len(before['asymmetric_friendships']),
                local_rivalries=len(before['local_rivalries']),counterfactual_pair=[a,b])


def run_social_projection(a,r,restore):
    from contextlib import closing
    src=a.recognizer or r/'retest/src/talktown-master/drama.py'
    recognize=load_story_recognizer(src.resolve(strict=True))
    f=a.output.resolve()/'world.db'
    backup(a.fixture,f)
    with closing(sqlite3.connect(f)) as c:
        result=social_candidate_probe(c,recognize,a.profile)
    fresh=subprocess.check_output([*scenario_command('cross_refresh'),'--source-root',str(r),
                    '--output',str(a.output.resolve()),'--fixture',str(a.fixture.resolve()),
                    '--profile',a.profile,'--recognizer',str(src.resolve()),'--social-verify',str(f)],text=True)
    assert json.loads(fresh)==json.loads(json.dumps(result['projection']))
    print('fresh process projection verified')
    subprocess.run([sys.executable,str(restore),str(f)],check=True)
    (a.output/'results.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))


def unified_refresh(c, simulation, health, NAc, BoundedPlanner, PerceivedState, new_person, goal):
 import tempfile
 from rpg_world.characters import restore_memory
 d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);assert d==simulation.current_day(c)
 memories=[(142,blob,h)]+c.execute('select actor,memory,sha256 from explore_memory').fetchall()
 restored=validate_actor_memories(NAc,memories)
 seller,buyer,_=s['trade_fixture'];cash=lambda x:c.execute('select cash from civilian_enterprises where id=?',(x,)).fetchone()[0];stock=lambda x:c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(x,)).fetchone()[0];loc=lambda x:c.execute('select current_location_id from actors where id=?',(x,)).fetchone()[0]
 person=new_person('142');person['condition'].update(nourishment=35,rest=100,health=round(health.build_health_packet(c,142)['functional_capacity']))
 vals={'cash':cash(buyer),'food':0,'raw':stock(buyer),'position':'bakery' if loc(142)==loc(645) else 'home','shop_stock':stock(seller) if loc(142)==loc(645) else 0,'household_food':0,'social_partners':[],'worker':False}
 view=perceived_state(PerceivedState,142,d,person,vals,[goal('142','nourishment','pressure',30,70)],
      source='Caerness projection',budget=3,commitment={'due':32,'fulfilled':True});plan=BoundedPlanner().choose(view)['selected']['steps']
 projection=dict(day=d,locations=[loc(142),loc(645)],balances=[cash(seller),cash(buyer),stock(seller),stock(buyer)],plan=plan,restored_actors=restored,interior_status='invalidated: no authoritative interior entry',quest_status='historical: independent economy',knowledge_seen_day=s['memory']['645']['seen_day'])
 s['current_projection']=projection;persist_checkpoint_payload(c,s,checkpoint_id=1);return projection

def unified_clock(c, simulation, health, NAc):
 import tempfile
 from rpg_world.characters import restore_memory, learning_clock
 from rpg_world.state import advance_native_day
 from tests.scenarios import verify_checkpoint
 d,s,b=verify_checkpoint(c,simulation.current_day(c))
 t=json.loads(b)['saved_at']+86400
 advance_native_day(simulation,c,d+1)
 b=resave_memory_at_clock(NAc,b,sha(b),t)
 loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
 seller,buyer,_=s['trade_fixture']
 balances=c.execute('select id,cash from civilian_enterprises where id in (?,?) order by id',(seller,buyer)).fetchall()
 stock=c.execute('select enterprise_id,quantity from commercial_stock where enterprise_id in (?,?) and good_id=2 order by enterprise_id',(seller,buyer)).fetchall()
 projection=dict(day=d+1,locations=[loc(142),loc(645)],balances=[list(x) for x in balances],stock=[list(x) for x in stock],health=health.build_health_packet(c,142)['functional_capacity'],memory_time=t,observation_day=s['memory']['645']['seen_day'],plan_status='invalidated pending replan',condition_status='historical pending physiological update',quest_status='historical independent economy')
 s['current_projection']=projection;s['day']=d+1
 persist_checkpoint_payload(c,s,day=d+1,memory=b,checkpoint_id=1)
 return dict(projection=projection,memory_hash=sha(b))

def run_clock_database(r,dest):
 import os
 from contextlib import closing
 sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src']]
 from engine import db,simulation,health
 from maxim.decisions.nac import NAc
 with preserve_database_path(dest):
  with closing(db.connect()) as c,c:
   c.execute('begin immediate');result=unified_clock(c,simulation,health,NAc)
   assert_database_integrity(c)
  return result

def run_unified(r,p,fixture):
 import os
 from contextlib import closing
 sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src']]+[str(r/'replan/popsim-main/src')]
 from engine import db,simulation,health
 from maxim.decisions.nac import NAc
 from popsim.planning import BoundedPlanner,PerceivedState
 from popsim.people import new_person,goal
 out=[]
 with preserve_database_path():
  for mode in ('continuous','restart'):
   dest=p/(mode+'.db');backup(fixture,dest);os.environ['CAERNESS_DB_PATH']=str(dest)
   def cycle(c):
    with c:return unified_refresh(c,simulation,health,NAc,BoundedPlanner,PerceivedState,new_person,goal)
   with closing(db.connect()) as c:
    a=cycle(c)
    if mode=='continuous':b=cycle(c)
   if mode=='restart':
    with closing(db.connect()) as c:b=cycle(c)
   assert a==b
   with closing(db.connect()) as c:
    assert_database_integrity(c)
   out.append(b)
  assert out[0]==out[1]
 (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))

def aeon_pending(c, worker, crash=False):
 import os
 day,tick=exploration_time(c)
 key=f'aeon-investigation:{tick}'
 if has_integration_receipt(c,key):return None
 s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);cp=s['current_projection'];gate=cp['policy_evidence_gate']
 name=c.execute('select name from actors where id=142').fetchone()[0]
 result=assign_pending_investigation(c,worker,tick=tick,actor=142,name=name,claim=gate['claim'],gate=gate,duration=7)
 snapshot=result['snapshot']
 h=c.execute('select sha256 from espionage_state').fetchone()[0]
 if crash:os._exit(80)
 cp['aeon_pending']=dict(claim=gate['claim'],tick=tick,actor=142,status='pending',sha256=h)
 persist_checkpoint_payload(c,s,sort_keys=True)
 record_integration_receipt(c,key,day,'aeon_assignment')
 assert_database_integrity(c)
 return snapshot

def aeon_rng_probe(c,worker):
 day,tick=exploration_time(c)
 _,snapshot,rng=read_espionage_state(c,expected_tick=tick)
 from copy import deepcopy
 x=dict(snapshot=snapshot,rng=rng,seed=7);deadline=int(x['snapshot']['missions']['1']['ends_tick']/1800)
 early=worker('espionage_progress',dict(deepcopy(x),tick=deadline-1));assert not early['results'] and early['rng']==x['rng']
 a=worker('espionage_progress',dict(deepcopy(x),tick=deadline));b=worker('espionage_progress',dict(deepcopy(x),tick=deadline));assert a==b and len(a['results'])==1
 repeat=worker('espionage_progress',dict(snapshot=deepcopy(a['snapshot']),rng=deepcopy(a['rng']),tick=deadline,seed=7));assert not repeat['results'] and repeat['rng']==a['rng']
 assert_database_integrity(c)
 return dict(day=day,tick=tick,deadline=deadline,early_rejected=True,deterministic_future_probe=True,duplicate_resolution_prevented=True,probe_result=a['results'],probe_mission=a['snapshot']['missions']['1'],actual_mission_active=x['snapshot']['missions']['1']['is_active'])

def aeon_sync(c, worker):
 """Validate a pending mission at the authoritative tick without advancing it."""
 day,tick=exploration_time(c)
 x=synchronize_pending_mission(c,worker,tick)
 try:
  advance_espionage(c,worker,tick+1,7)
 except ValueError as exc:
  assert str(exc)=='Espionage clock mismatch'
 else:
  raise AssertionError('guard failed')
 assert_database_integrity(c)
 return dict(day=day,tick=tick,mission_active=x['snapshot']['missions']['1']['is_active'],rng_unchanged=True,invalid_tick_rejected=True)



def cross_refresh_main():
 import argparse
 parser=argparse.ArgumentParser(description="Historical migration regression candidate; use trusted pinned sources and fixtures")
 parser.add_argument("--source-root",type=Path,required=True)
 parser.add_argument("--output",type=Path,required=True)
 parser.add_argument("--fixture",type=Path,required=True)
 parser.add_argument("--restore",type=Path)
 parser.add_argument("--profile",choices=("cross","social","unified","clock","aeon","aeon-pending","aeon-rng","social-projection","social-candidates"),default="cross")
 parser.add_argument("--clock-replay",type=Path,help="Internal fresh-process clock replay database")
 parser.add_argument("--crash",action="store_true",help="Inject historical pending assignment crash")
 parser.add_argument("--recognizer",type=Path,help="Trusted historical Talktown drama source")
 parser.add_argument("--social-verify",type=Path,help="Internal fresh-process projection verification")
 a=parser.parse_args()
 if sys.flags.optimize: parser.error("Assertions must be enabled")
 r=a.source_root.resolve(strict=True)
 if a.clock_replay:
  if a.profile!="clock":parser.error("clock replay requires clock profile")
  print(json.dumps(run_clock_database(r,a.clock_replay.resolve(strict=True))));return
 if a.social_verify:
  if a.profile not in ("social-projection","social-candidates"):parser.error("Projection profile required")
  from contextlib import closing
  with closing(sqlite3.connect(a.social_verify.resolve(strict=True).as_uri()+'?mode=ro',uri=True)) as c:
   assert_database_integrity(c)
   print(json.dumps(social_profile_state(c,load_story_recognizer((a.recognizer or r/'retest/src/talktown-master/drama.py').resolve(strict=True)),a.profile)))
  return
 if a.profile in ("social-projection","social-candidates") and not a.restore:parser.error("--restore required")
 p=a.output.resolve()
 p.mkdir(parents=True,exist_ok=False)
 if a.profile == "cross" and a.restore is None: parser.error("--restore required for cross")
 restore=a.restore.resolve(strict=True) if a.restore else None
 if a.profile in ("social-projection","social-candidates"):return run_social_projection(a,r,restore)
 
 if a.profile.startswith('aeon'):
  from contextlib import closing
  def worker(mode,payload):
   return run_worker(r,mode,payload)
  f=p/'world.db';backup(a.fixture,f)
  with closing(sqlite3.connect(f)) as c,c:
   c.execute('begin immediate')
   if a.profile=='aeon-pending':result=aeon_pending(c,worker,a.crash)
   elif a.profile=='aeon':result=aeon_sync(c,worker)
  if a.profile=='aeon-rng':
   with closing(sqlite3.connect(f)) as c:result=aeon_rng_probe(c,worker)
  (p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result));return
 if a.profile=='clock':
  out={}
  for mode in ('continuous','restart'):
   dest=p/(mode+'.db');backup(a.fixture,dest)
   out[mode]=run_clock_database(r,dest) if mode=='continuous' else json.loads(subprocess.check_output([*scenario_command('cross_refresh'),'--source-root',str(r),'--output',str(p),'--fixture',str(a.fixture),'--profile','clock','--clock-replay',str(dest)],text=True).splitlines()[-1])
  assert out['continuous']==out['restart'],out
  (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2));return
 if a.profile=='unified':
  run_unified(r,p,a.fixture);return
 ns={'StoryRecognizer':load_story_recognizer(r/'retest/src/talktown-master/drama.py')}
 if a.profile=='social':
  from contextlib import closing
  f=p/'world.db';backup(a.fixture,f)
  with closing(sqlite3.connect(f)) as c, c:
   c.execute('begin immediate');result=social_refresh(c,ns)
   assert_database_integrity(c)
  with closing(sqlite3.connect(f)) as c:assert recognize(c,ns)==result['rivalries']
  (p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));return
 sys.path[:0]=[glob.glob(str(r/'injury_mystery/src/one-sim*/sim'))[0]]
 from onesim.tom import note_perception
 f=p/'world.db'
 backup(a.fixture, f)
 with sqlite3.connect(f) as c:
  c.execute('pragma foreign_keys=on');c.execute('begin immediate');day,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);mem=json.loads(json.dumps(s['memory']));loc=dict(c.execute('select id,current_location_id from actors'));assert actors_colocated(c,142,645);note_local_actor(c,note_perception,mem,142,645,label='Sable Pike',attitude='unknown',evidence='co-location proxy',tick=day,day=day)
  pairs=recognize(c,ns);local=[x for x in pairs if loc.get(x[0]) is not None and loc.get(x[0])==loc.get(x[1])]
  result={'day':day,'investigation':mem,'political':{'rivalries':pairs,'colocated':local},'historical_seen_day':s['memory']['645']['seen_day']};s['current_projection']['investigation']=mem;s['current_projection']['political']=result['political'];persist_checkpoint_payload(c,s,sort_keys=True);c.commit()
 with sqlite3.connect(f) as c:
  s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);assert s['current_projection']['investigation']==mem
  assert_database_integrity(c)
 result['economic_restore']=json.loads(subprocess.check_output([sys.executable,str(restore),str(f)]));(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))

# Daily progression

# Restore checkpoint

if __name__ == "__main__":
    cross_refresh_main()
