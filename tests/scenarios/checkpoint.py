"""Checkpoint verification scenarios."""
import sys
from pathlib import Path

# Permit isolated execution from outside the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.scenarios import scenario_command, preserve_database_path
from rpg_world.state import assert_database_integrity, exploration_time
from rpg_world.state import backup, connect, digest, gameplay_digest, row, actor_location
from tests.scenarios import checkpoint_payload, persist_checkpoint_payload, has_integration_receipt, record_integration_receipt
import sqlite3, json, glob, subprocess
from rpg_world.characters import validate_actor_memories
from rpg_world.story import social_interaction_candidates
from rpg_world.story import recognize_relationships, relationship_projection as social_projection
from rpg_world.environment import colocated_pairs,note_local_actor,actors_colocated
from rpg_world.runtime import Scheduler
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


def unified_state(c,accounts,health):
    """Read objective state and separately identify the actor's last observation."""
    day,tick=exploration_time(c)
    observation=row(c,'select tick,payload from sched_perceptions where actor=? and subject=? order by tick desc limit 1',(142,645))
    if observation is not None:
        assert observation[0]<=tick
        observation=dict(tick=observation[0],day=observation[0]//48,payload=json.loads(observation[1]))
    return dict(day=day,tick=tick,locations=[actor_location(c,a) for a in (142,645)],
                accounts=[dict(actor=a,**v) for a,v in sorted(accounts.items())],
                health=health.build_health_packet(c,142)['functional_capacity'],
                observation=observation)


def unified_refresh(c,scheduler,health):
    """Replan from current runtime state, without persisting a second projection."""
    before=digest(c)
    scheduler.check(c)
    memories=c.execute('select actor,memory,sha256 from explore_memory order by actor').fetchall()
    assert any(actor==142 for actor,_,_ in memories)
    restored=validate_actor_memories(scheduler.api.NAc,memories)
    accounts=scheduler.accounts(c)
    meal=scheduler.meal_view(c,142,accounts)
    result=dict(unified_state(c,accounts,health),plan=meal[2] if meal else None,
                restored_actors=restored)
    assert digest(c)==before
    return result


def unified_clock(c,scheduler,health):
    """Advance the real scheduler, preserving memories until an actual observation."""
    assert c.in_transaction
    scheduler.check(c)
    prior=unified_state(c,scheduler.accounts(c),health)
    memories={actor:checksum for actor,checksum in c.execute('select actor,sha256 from explore_memory order by actor')}
    scheduler.advance(c,48)
    scheduler.check(c)
    result=unified_state(c,scheduler.accounts(c),health)
    assert result['day']==prior['day']+1 and result['tick']==prior['tick']+48
    assert result['observation']==prior['observation']
    assert memories==dict(c.execute('select actor,sha256 from explore_memory'))
    return dict(result,memory_hashes=[dict(actor=a,sha256=h) for a,h in sorted(memories.items())],
                state_hash=gameplay_digest(c))


def run_clock_database(r,dest):
    from contextlib import closing
    with preserve_database_path(dest):
        scheduler=Scheduler(r)
        from engine import health
        with closing(connect(dest)) as c,c:
            c.execute('begin immediate')
            return unified_clock(c,scheduler,health)


def run_refresh_database(r,dest,*,repeat=False):
    from contextlib import closing
    with preserve_database_path(dest):
        scheduler=Scheduler(r)
        from engine import health
        with closing(connect(dest)) as c:
            result=unified_refresh(c,scheduler,health)
            if repeat:assert result==unified_refresh(c,scheduler,health)
            return result


def run_unified(r,p,fixture):
    from tests.scenarios import database_digest
    original=database_digest(fixture)
    out=[]
    for mode in ('continuous','restart'):
        dest=p/(mode+'.db')
        backup(fixture,dest)
        result=run_refresh_database(r,dest,repeat=mode=='continuous')
        if mode=='restart':
            fresh=subprocess.check_output([*scenario_command('cross_refresh'),'--source-root',str(r),
                '--output',str(p),'--fixture',str(fixture.resolve()),'--profile','unified',
                '--refresh-replay',str(dest)],text=True)
            assert json.loads(fresh.splitlines()[-1])==json.loads(json.dumps(result))
        assert database_digest(dest)==original
        out.append(result)
    assert out[0]==out[1] and database_digest(fixture)==original
    (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))


def aeon_pending(c, worker, crash=False):
 import os
 day,tick=exploration_time(c)
 key=f'aeon-investigation:{tick}'
 if has_integration_receipt(c,key):return None
 s=checkpoint_payload(c);cp=s['current_projection'];gate=cp['policy_evidence_gate']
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
 parser.add_argument("--source-root",type=Path,required=True,help="Reviewed scheduler sources directory for unified and clock profiles")
 parser.add_argument("--output",type=Path,required=True)
 parser.add_argument("--fixture",type=Path,required=True)
 parser.add_argument("--restore",type=Path)
 parser.add_argument("--profile",choices=("cross","social","unified","clock","aeon","aeon-pending","aeon-rng","social-projection","social-candidates"),default="cross")
 parser.add_argument("--clock-replay",type=Path,help="Internal fresh-process clock replay database")
 parser.add_argument("--refresh-replay",type=Path,help=argparse.SUPPRESS)
 parser.add_argument("--crash",action="store_true",help="Inject historical pending assignment crash")
 parser.add_argument("--recognizer",type=Path,help="Trusted historical Talktown drama source")
 parser.add_argument("--social-verify",type=Path,help="Internal fresh-process projection verification")
 a=parser.parse_args()
 if sys.flags.optimize: parser.error("Assertions must be enabled")
 r=a.source_root.resolve(strict=True)
 if a.clock_replay:
  if a.profile!="clock":parser.error("clock replay requires clock profile")
  print(json.dumps(run_clock_database(r,a.clock_replay.resolve(strict=True))));return
 if a.refresh_replay:
  if a.profile!="unified":parser.error("refresh replay requires unified profile")
  print(json.dumps(run_refresh_database(r,a.refresh_replay.resolve(strict=True))));return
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
  from tests.scenarios import database_digest
  original=database_digest(a.fixture)
  out={}
  for mode in ('continuous','restart'):
   dest=p/(mode+'.db');backup(a.fixture,dest)
   out[mode]=run_clock_database(r,dest) if mode=='continuous' else json.loads(subprocess.check_output([*scenario_command('cross_refresh'),'--source-root',str(r),'--output',str(p),'--fixture',str(a.fixture),'--profile','clock','--clock-replay',str(dest)],text=True).splitlines()[-1])
  assert out['continuous']==out['restart'] and database_digest(a.fixture)==original,out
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
 sys.path[:0]=[str(r/'retest/src/Caerness-master'),glob.glob(str(r/'injury_mystery/src/one-sim*/sim'))[0]]
 from engine import simulation
 from onesim.tom import note_perception
 f=p/'world.db'
 backup(a.fixture, f)
 with sqlite3.connect(f) as c:
  c.execute('pragma foreign_keys=on');c.execute('begin immediate');day=simulation.current_day(c);s=checkpoint_payload(c);mem=json.loads(json.dumps(s['memory']));loc=dict(c.execute('select id,current_location_id from actors'));assert actors_colocated(c,142,645);note_local_actor(c,note_perception,mem,142,645,label='Sable Pike',attitude='unknown',evidence='co-location proxy',tick=day,day=day)
  pairs=recognize(c,ns);local=[x for x in pairs if loc.get(x[0]) is not None and loc.get(x[0])==loc.get(x[1])]
  result={'day':day,'investigation':mem,'political':{'rivalries':pairs,'colocated':local},'historical_seen_day':s['memory']['645']['seen_day']};s['current_projection']['investigation']=mem;s['current_projection']['political']=result['political'];persist_checkpoint_payload(c,s,sort_keys=True);c.commit()
 with sqlite3.connect(f) as c:
  s=checkpoint_payload(c);assert s['current_projection']['investigation']==mem
  assert_database_integrity(c)
 result['economic_restore']=json.loads(subprocess.check_output([sys.executable,str(restore),str(f)]));(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))

# Daily progression

# Restore checkpoint

if __name__ == "__main__":
    cross_refresh_main()
