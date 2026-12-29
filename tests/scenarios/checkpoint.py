"""Checkpoint verification scenarios."""
import sys
from pathlib import Path

# Permit isolated execution from outside the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.scenarios import dispatch, scenario_command, scenario_path, exploration_command
import sys as _sys
from pathlib import Path as _Path
from rpg_world.state import persist_checkpoint_payload, backup, sha, verify_projection_registry, has_integration_receipt, record_integration_receipt
import sqlite3, json, hashlib, glob, subprocess
from types import SimpleNamespace as N
from rpg_world.characters import (historical_drama_recognition,validate_legacy_memories,resave_memory_at_clock,apply_daily_need_cycle)
from rpg_world.story import historical_social_projection as social_projection,social_interaction_candidates
from rpg_world.environment import colocated_pairs,note_local_actor,current_actor_location,actors_colocated
from rpg_world.runtime import perceived_state
from rpg_world.information import prepare_pending_investigation,verify_pending_mission
from rpg_world.upstream import load_story_recognizer
from rpg_world.state import (register_historical_projections,install_historical_clock,historical_mission_snapshot,
    historical_aeon_snapshot,persist_pending_mission,initialize_historical_mission_rng,synchronize_historical_mission_clock,
    historical_popsim_snapshot,historical_aevum_snapshot,persist_historical_aevum,persist_historical_popsim)
from rpg_world.economy import load_historical_board,persist_historical_board,expire_reservations
from rpg_world.supply import historical_daily_need_projection

# Cross refresh
def recognize(c, ns):
 pairs=historical_drama_recognition(c,ns['StoryRecognizer'],('_excavate_rivalries',))
 return sorted({tuple(x) for x in pairs['_excavate_rivalries']})

def social_refresh(c, ns):
 d,t=c.execute('select day,tick from integration_clock').fetchone()
 s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
 pairs=recognize(c,ns)
 loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
 local=colocated_pairs(c,pairs)
 assert (140,645) not in pairs
 result=dict(day=d,tick=t,rivalries=pairs,local_rivalries=local,family_pair=[140,645],family_is_rivalry=False)
 s['social_refresh_313']=result
 verify_projection_registry(c,s)
 persist_checkpoint_payload(c,s)
 return result

def social_candidates(c, recognizer):
    _,tick=c.execute('select day,tick from integration_clock').fetchone()
    return social_interaction_candidates(c,social_projection(c,recognizer),tick)


def social_candidate_probe(c,recognizer,profile):
    """Commit projection, probe counterfactual in rollback-only transaction."""
    is_candidates=profile=='social-candidates'
    table='integration_social_candidates' if is_candidates else 'integration_social_projection'
    project=social_candidates if is_candidates else social_projection
    with c:
        c.execute('begin immediate')
        day,tick=c.execute('select day,tick from integration_clock').fetchone()
        before=project(c,recognizer)
        if is_candidates:
            assert len({x['key'] for x in before})==len(before)
            c.execute(f'create table {table}(id integer primary key check(id=1),payload text not null)')
            c.execute(f'insert into {table} values(1,?)',(json.dumps(before),))
        else:
            c.execute(f'create table {table}(id integer primary key check(id=1),tick integer,payload text)')
            c.execute(f'insert into {table} values(1,?,?)',(tick,json.dumps(before)))
    if is_candidates:
        item=next(x for x in before if x['kind']=='mediation')
        a,b=item['actor'],item['target']
    else:
        a,b=before['rivalries'][0]
    c.execute('begin immediate')
    try:
        c.execute('update relationships set stance=0 where actor_a_id=? and actor_b_id=?',(a,b))
        after=project(c,recognizer)
        if is_candidates:
            assert item['key'] not in {x['key'] for x in after}
        else:
            assert (a,b) not in after['rivalries'] and before['relationship_hash']!=after['relationship_hash']
    finally:
        c.rollback()
    assert project(c,recognizer)==before
    if is_candidates:
        return dict(count=len(before),mediation=sum(x['kind']=='mediation' for x in before),
                    friendship=sum(x['kind']=='friendship_conversation' for x in before),tick=tick,invalidation=True,rollback=True)
    return dict(day=day,tick=tick,rivalries=len(before['rivalries']),asymmetric_friendships=len(before['asymmetric_friendships']),
                local_rivalries=len(before['local_rivalries']),counterfactual_pair=[a,b],invalidation=True,rollback=True)


def verify_social_projection(c,recognizer,profile):
    if profile=='social-candidates':
        table='integration_social_candidates'; project=social_candidates
    else:
        table='integration_social_projection'; project=social_projection
    assert json.loads(c.execute(f'select payload from {table}').fetchone()[0])==json.loads(json.dumps(project(c,recognizer)))
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()


def load_social_recognizer(path):
    return load_story_recognizer(path,legacy=True)


def run_social_projection(a,r,restore):
    from contextlib import closing
    src=a.recognizer or r/'retest/src/talktown-master/drama.py'
    recognize=load_social_recognizer(src.resolve(strict=True))
    f=a.output.resolve()/'world.db'
    backup(a.fixture,f)
    with closing(sqlite3.connect(f)) as c:
        result=social_candidate_probe(c,recognize,a.profile)
    subprocess.run([*scenario_command('cross_refresh'),'--source-root',str(r),'--output',str(a.output.resolve()),
                    '--fixture',str(a.fixture.resolve()),'--profile',a.profile,
                    '--recognizer',str(src.resolve()),'--social-verify',str(f)],check=True)
    subprocess.run([sys.executable,str(restore),str(f)],check=True)
    (a.output/'results.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))


def unified_refresh(c, simulation, health, NAc, BoundedPlanner, PerceivedState, new_person, goal):
 import tempfile
 from rpg_world.characters import restore_memory
 d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);assert d==simulation.current_day(c)
 memories=[(142,blob,h)]+c.execute('select actor_id,memory,sha256 from integration_actor_memory').fetchall()
 restored=validate_legacy_memories(NAc,memories)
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
 from rpg_world.state import verify_checkpoint, advance_native_day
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
 old=os.environ.get('CAERNESS_DB_PATH');os.environ['CAERNESS_DB_PATH']=str(dest)
 try:
  with closing(db.connect()) as c,c:
   c.execute('begin immediate');result=unified_clock(c,simulation,health,NAc)
   assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
  return result
 finally:
  if old is None:os.environ.pop('CAERNESS_DB_PATH',None)
  else:os.environ['CAERNESS_DB_PATH']=old

def run_unified(r,p,fixture):
 import os
 from contextlib import closing
 sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src']]+[str(r/'replan/popsim-main/src')]
 from engine import db,simulation,health
 from maxim.decisions.nac import NAc
 from popsim.planning import BoundedPlanner,PerceivedState
 from popsim.people import new_person,goal
 out=[]
 old=os.environ.get('CAERNESS_DB_PATH')
 try:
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
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
   out.append(b)
  assert out[0]==out[1]
 finally:
  if old is None:os.environ.pop('CAERNESS_DB_PATH',None)
  else:os.environ['CAERNESS_DB_PATH']=old
 (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))

def aeon_pending(c, worker, crash=False):
 import os
 day,tick=c.execute('select day,tick from integration_clock').fetchone()
 key=f'aeon-investigation:{tick}'
 if has_integration_receipt(c,key):return None
 s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);cp=s['current_projection'];gate=cp['policy_evidence_gate']
 name=c.execute('select name from actors where id=142').fetchone()[0]
 snapshot=prepare_pending_investigation(worker,tick=tick,actor=142,name=name,claim=gate['claim'],gate=gate)
 h=persist_pending_mission(c,tick,snapshot)
 if crash:os._exit(80)
 cp['aeon_pending']=dict(claim=gate['claim'],tick=tick,actor=142,status='pending',sha256=h)
 persist_checkpoint_payload(c,s,sort_keys=True)
 record_integration_receipt(c,key,day,'aeon_assignment');verify_projection_registry(c,s)
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
 return snapshot

def aeon_rng_init(c,worker):
 tick=c.execute('select tick from integration_clock').fetchone()[0]
 _,snapshot=historical_mission_snapshot(c)
 x=verify_pending_mission(worker,snapshot,tick)
 initialize_historical_mission_rng(c,tick,x['rng'])

def aeon_rng_probe(c,worker):
 tick,day=c.execute('select tick,day from integration_clock').fetchone()
 _,snapshot,rng=historical_aeon_snapshot(c)
 from copy import deepcopy
 x=dict(snapshot=snapshot,rng=rng);deadline=int(x['snapshot']['missions']['1']['ends_tick']/1800)
 early=worker(dict(deepcopy(x),tick=deadline-1));assert not early['results'] and early['rng']==x['rng']
 a=worker(dict(deepcopy(x),tick=deadline));b=worker(dict(deepcopy(x),tick=deadline));assert a==b and len(a['results'])==1
 repeat=worker(dict(snapshot=deepcopy(a['snapshot']),rng=deepcopy(a['rng']),tick=deadline));assert not repeat['results'] and repeat['rng']==a['rng']
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
 return dict(day=day,tick=tick,deadline=deadline,early_rejected=True,deterministic_future_probe=True,duplicate_resolution_prevented=True,probe_result=a['results'],probe_mission=a['snapshot']['missions']['1'],actual_mission_active=x['snapshot']['missions']['1']['is_active'])

def aeon_sync(c, worker):
 """Validate a pending mission at the authoritative tick without advancing it."""
 tick,day=c.execute('select tick,day from integration_clock').fetchone()
 _,snapshot,rng=historical_aeon_snapshot(c)
 x=verify_pending_mission(worker,snapshot,tick,rng=rng)
 synchronize_historical_mission_clock(c,tick)
 try:
  c.execute('update integration_aeon set tick=?',(tick+1,))
 except sqlite3.IntegrityError as exc:
  assert str(exc)=='Aeon clock mismatch'
 else:
  raise AssertionError('guard failed')
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
 assert not c.execute('pragma foreign_key_check').fetchall()
 return dict(day=day,tick=tick,mission_active=x['snapshot']['missions']['1']['is_active'],rng_unchanged=True,invalid_tick_rejected=True)

def mission_progress(c, simulation, Asset, ContractTickReport, check_board, Profession, Economy, available, apply_awake_need_drift, apply_sleep_need_recovery, NAc):
 import pickle,tempfile
 from dataclasses import asdict
 from rpg_world.state import advance_native_day
 from rpg_world.economy import procurement_balances
 from rpg_world.characters import restore_memory
 day,raw=c.execute('select day,payload from integration_checkpoint').fetchone();assert day==306 and simulation.current_day(c)==day
 (board,tracker,ledger,npcs,stats),_=load_historical_board(c,day)
 e=historical_popsim_snapshot(c,day,Economy)
 actor,_,t,ch,h=historical_aevum_snapshot(c,day)
 def balances():return procurement_balances(c,(113,114),policy="raw")
 before=balances();day+=1;advance_native_day(simulation,c,day);assert balances()==before
 c.execute("update integration_clock set day=?,tick=?",(day,day*48+2))
 report=historical_daily_need_projection(board,tracker,ledger,npcs,stats,before,day,Asset,Profession,ContractTickReport,check_board)
 assert board.next_id==2 and not board.live()
 persist_historical_board(c,day,(board,tracker,ledger,npcs,stats),mode='replace')
 expired=expire_reservations(e,day*48,preserve_order=True);assert len(expired)==0
 assert available(e,'food:113')==8
 persist_historical_popsim(c,day,e,mode='replace')
 initial=dict(ch['needs']);apply_daily_need_cycle(ch,apply_awake_need_drift,apply_sleep_need_recovery,awake_hours=16,sleep_hours=8)
 persist_historical_aevum(c,day*48+2,ch,day=day)
 with tempfile.TemporaryDirectory() as tmp:
  blob,h=c.execute('select memory,sha256 from integration_actor_memory where actor_id=645').fetchone();assert sha(blob)==h;mf=Path(tmp)/'m.json';n=restore_memory(NAc,(blob,h),mf);learning=n.get_links_for_event('procurement:C-0001')[0].predicted_value
 result=dict(day=day,balances=before,contracts=len(board.contracts),next_id=board.next_id,live=len(board.live()),expired_reservations=expired,available=available(e,'food:113'),initial_needs=initial,final_needs=ch['needs'],memory=learning,report=asdict(report))
 s=json.loads(raw);s['day']=day;s['day306_projection']=s['current_projection'];s['current_projection']={'day':day,'economic_projection':before,'plan_status':'invalidated','memory_status':'historical; decay disabled','location_status':'requires refresh','actors':{str(i):c.execute('select current_location_id from actors where id=?',(i,)).fetchone()[0] for i in (142,645,106,209)}};s['continuation_day307']=result;persist_checkpoint_payload(c,s,day=day,default=str);assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();verify_projection_registry(c,s)
 return result

def run_mission_progress(r,p,fixture):
 from contextlib import closing
 sys.path[:0]=[str(next((r/"quest_bridge/src").iterdir())/"src"),str(r/"replan/popsim-main/src")]+[str(r/"retest/src"/x) for x in ("Maxim-main/src","Caerness-master","Aevum-main/src")]
 from engine import simulation
 from questless.sim.ledger import Asset
 from questless.contracts.engine import ContractTickReport
 from questless.contracts.validation import check_board
 from questless.sim.entities import Profession
 from popsim.resources import Economy
 from popsim.primitives import available
 from aevum.axiom.resolution import apply_awake_need_drift,apply_sleep_need_recovery
 from maxim.decisions.nac import NAc
 import tempfile
 f=p/"world.db";backup(fixture,f)
 with closing(sqlite3.connect(f)) as c,c:
  c.row_factory=sqlite3.Row;c.execute("begin immediate")
  result=mission_progress(c,simulation,Asset,ContractTickReport,check_board,Profession,Economy,available,apply_awake_need_drift,apply_sleep_need_recovery,NAc)
 (p/"results.json").write_text(json.dumps(result,default=str,indent=2));print(json.dumps(result,default=str))

def clock_guard(c):
 """Install and probe the historical authoritative clock guards."""
 day,raw=c.execute('select day,payload from integration_checkpoint').fetchone()
 tick=c.execute('select tick from integration_aevum').fetchone()[0]
 assert tick==json.loads(raw)['current_projection']['action_tick']
 with c:
  c.execute('begin immediate')
  install_historical_clock(c,day,tick)
 before=sha('\n'.join(c.iterdump()));tests={}
 for name,sql,expected in [('reverse','update integration_clock set tick=tick-1','clock reversal'),('wrong_day','update integration_clock set day=305','CHECK constraint failed'),('actor_clock_drift','update integration_aevum set tick=tick+1','clock mismatch')]:
  try:
   c.execute(sql)
  except sqlite3.IntegrityError as exc:
   assert expected in str(exc),str(exc);tests[name]=str(exc)
  else:
   raise AssertionError(name)
  finally:
   c.rollback()
 assert before==sha('\n'.join(c.iterdump()))
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
 assert not c.execute('pragma foreign_key_check').fetchall()
 return dict(day=day,tick=tick,rejected=tests,unchanged_after_rejections=True,sql_hash=before)

HISTORICAL_GROUPS={
 "autonomous":["planner","meal","goal_execution","feed","continuation_test"],
 "investigation":["memory","inferred","trace","identity_review"],
 "exploration":["exploration","exit"],
 "economic":["purchase","settlement","contract_fixture_test","contract_clock_test","quest_save_hex"],
 "political":["social","politics"],
 "discovery":["discovery"],
}


def build_registry(c):
 """Classify historical records without treating them as current authoritative facts."""
 day,raw=c.execute('select day,payload from integration_checkpoint').fetchone()
 payload=json.loads(raw)
 register_historical_projections(c,payload,HISTORICAL_GROUPS)
 actors={str(i):loc for i,loc in c.execute('select id,current_location_id from actors where id in (142,645)')}
 balances={str(i):{'cash':cash,'owner':owner,'location':loc,
                   'food':c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0]}
           for i,cash,owner,loc in c.execute('select id,cash,owner_actor_id,location_id from civilian_enterprises where id in (113,114)')}
 assert actors=={'142':5,'645':5} and balances['113']['food']==9
 payload['current_projection']={'day':day,'actors':actors,'balances':balances,'historical_registry':'integration_projection_registry',
                                'status':'authoritative facts only; specialist plans require revalidation'}
 verify_projection_registry(c,payload)
 persist_checkpoint_payload(c,payload,sort_keys=True)
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
 assert not c.execute('pragma foreign_key_check').fetchall()


def inspect_registry(c):
 day,raw=c.execute('select day,payload from integration_checkpoint').fetchone()
 v=json.loads(raw);verify_projection_registry(c,v)
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
 assert not c.execute('pragma foreign_key_check').fetchall()
 return dict(day=day,historical_records=c.execute('select count(*) from integration_projection_registry').fetchone()[0],
             chains=c.execute('select chain,count(*) from integration_projection_registry group by chain').fetchall(),
             current=v['current_projection'],integrity='ok',foreign_keys=0)


def perception_gate(c):
 day,raw=c.execute('select day,payload from integration_checkpoint').fetchone()
 s=json.loads(raw);v=s['current_projection'];m=v['investigation']
 loc=dict(c.execute('select id,current_location_id from actors'))
 assert loc[142]!=loc[645] and not actors_colocated(c,142,645)
 old=json.dumps(m,sort_keys=True)
 v['investigation_status']='not currently co-located; last known location retained'
 v['perception_gate']=dict(day=day,observer=142,subject=645,direct_observation_allowed=False,
                          reason='different authoritative locations')
 assert json.dumps(m,sort_keys=True)==old
 verify_projection_registry(c,s)
 persist_checkpoint_payload(c,s,sort_keys=True)
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
 assert not c.execute('pragma foreign_key_check').fetchall()
 return dict(gate=v['perception_gate'],retained_memory=m)


def run_registry_perception(a,p,restore):
 from contextlib import closing
 f=p/'world.db';backup(a.fixture,f)
 with closing(sqlite3.connect(f)) as c,c:
  c.execute('pragma foreign_keys=on');c.execute('begin immediate')
  if a.profile=='registry':build_registry(c)
  else:result=perception_gate(c)
 with closing(sqlite3.connect(f)) as c:
  if a.profile=='registry':result=inspect_registry(c)
  else:
   raw=c.execute('select payload from integration_checkpoint').fetchone()[0];s=json.loads(raw)
   verify_projection_registry(c,s)
   assert s['current_projection']['investigation']==result['retained_memory']
   assert s['current_projection']['perception_gate']==result['gate']
   assert c.execute('pragma integrity_check').fetchone()[0]=='ok' and not c.execute('pragma foreign_key_check').fetchall()
 if a.profile=='perception':result['economic_restore']=json.loads(subprocess.check_output([sys.executable,str(restore),str(f)]))
 (p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))


def cross_refresh_main():
 import argparse
 parser=argparse.ArgumentParser(description="Historical migration regression candidate; use trusted pinned sources and fixtures")
 parser.add_argument("--source-root",type=Path,required=True)
 parser.add_argument("--output",type=Path,required=True)
 parser.add_argument("--fixture",type=Path,required=True)
 parser.add_argument("--restore",type=Path)
 parser.add_argument("--profile",choices=("cross","social","unified","clock","aeon","aeon-pending","aeon-rng","mission-progress","clock-guard","social-projection","social-candidates","registry","perception"),default="cross")
 parser.add_argument("--clock-replay",type=Path,help="Internal fresh-process clock replay database")
 parser.add_argument("--aeon-worker",type=Path,help="Trusted historical Aeon RNG worker")
 parser.add_argument("--crash",action="store_true",help="Inject historical pending assignment crash")
 parser.add_argument("--recognizer",type=Path,help="Trusted historical Talktown drama source")
 parser.add_argument("--social-verify",type=Path,help="Internal fresh-process projection verification")
 a=parser.parse_args()
 if sys.flags.optimize: parser.error("Assertions must be enabled")
 if a.profile.startswith("aeon") and a.aeon_worker is None:parser.error("--aeon-worker required for aeon")
 r=a.source_root.resolve(strict=True)
 if a.clock_replay:
  if a.profile!="clock":parser.error("clock replay requires clock profile")
  print(json.dumps(run_clock_database(r,a.clock_replay.resolve(strict=True))));return
 if a.social_verify:
  if a.profile not in ("social-projection","social-candidates"):parser.error("Projection profile required")
  from contextlib import closing
  with closing(sqlite3.connect(a.social_verify.resolve(strict=True).as_uri()+'?mode=ro',uri=True)) as c:
   verify_social_projection(c,load_social_recognizer((a.recognizer or r/'retest/src/talktown-master/drama.py').resolve(strict=True)),a.profile)
  print('fresh process projection verified');return
 if a.profile in ("social-projection","social-candidates") and not a.restore:parser.error("--restore required")
 p=a.output.resolve()
 p.mkdir(parents=True,exist_ok=False)
 if a.profile in ("cross","perception") and a.restore is None: parser.error("--restore required for cross/perception")
 restore=a.restore.resolve(strict=True) if a.restore else None
 if a.profile in ("registry","perception"):return run_registry_perception(a,p,restore)
 if a.profile in ("social-projection","social-candidates"):return run_social_projection(a,r,restore)
 
 if a.profile.startswith('aeon'):
  from contextlib import closing
  worker_path=a.aeon_worker.resolve(strict=True)
  def worker(payload):
   return json.loads(subprocess.check_output([sys.executable,str(worker_path)],input=json.dumps(payload),text=True))
  f=p/'world.db';backup(a.fixture,f)
  with closing(sqlite3.connect(f)) as c,c:
   c.execute('begin immediate')
   if a.profile=='aeon-pending':result=aeon_pending(c,worker,a.crash)
   elif a.profile=='aeon-rng':aeon_rng_init(c,worker)
   else:result=aeon_sync(c,worker)
  if a.profile=='aeon-rng':
   with closing(sqlite3.connect(f)) as c:result=aeon_rng_probe(c,worker)
  (p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result));return
 if a.profile=='clock-guard':
  from contextlib import closing
  f=p/'world.db';backup(a.fixture,f)
  with closing(sqlite3.connect(f)) as c:result=clock_guard(c)
  (p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result));return
 if a.profile=='mission-progress':
  run_mission_progress(r,p,a.fixture);return
 if a.profile=='clock':
  out={}
  for mode in ('continuous','restart'):
   dest=p/(mode+'.db');backup(a.fixture,dest)
   out[mode]=run_clock_database(r,dest) if mode=='continuous' else json.loads(subprocess.check_output([*scenario_command('cross_refresh'),'--source-root',str(r),'--output',str(p),'--fixture',str(a.fixture),'--profile','clock','--clock-replay',str(dest)],text=True).splitlines()[-1])
  assert out['continuous']==out['restart'],out
  (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2));return
 if a.profile=='unified':
  run_unified(r,p,a.fixture);return
 ns={'StoryRecognizer':load_social_recognizer(r/'retest/src/talktown-master/drama.py')}
 if a.profile=='social':
  from contextlib import closing
  f=p/'world.db';backup(a.fixture,f)
  with closing(sqlite3.connect(f)) as c, c:
   c.execute('begin immediate');result=social_refresh(c,ns)
   assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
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
  verify_projection_registry(c,s)
  assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
 result['economic_restore']=json.loads(subprocess.check_output([sys.executable,str(restore),str(f)]));(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))

# Daily progression
def daily_progression_main():
    import sys as _sys
    from pathlib import Path as _Path
    from rpg_world.economy import procurement_balances,load_historical_board,expire_reservations,persist_historical_board
    from rpg_world.supply import historical_daily_need_projection
    from rpg_world.upstream import historical_aeon_worker
    from rpg_world.characters import restore_memory,apply_daily_need_cycle
    from rpg_world.state import advance_native_day, persist_checkpoint_payload, backup, sha, verify_projection_registry,historical_popsim_snapshot,historical_aevum_snapshot,historical_aeon_snapshot,persist_historical_aeon,persist_historical_popsim,persist_historical_aevum
    import sys,sqlite3,json,pickle,hashlib
    from pathlib import Path
    from types import SimpleNamespace as N
    from dataclasses import asdict
    import argparse
    parser=argparse.ArgumentParser(description="Advance a trusted historical checkpoint by one day")
    parser.add_argument('--profile', choices=['continue','nextday','cross-day','mission-progress','308','scheduler'], default='scheduler')
    parser.add_argument('--source', type=Path, action='append', required=True, help='Pinned upstream import directory; repeat in historical import order')
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='New output directory')
    parser.add_argument('--aeon-worker', type=Path)
    a=parser.parse_args()
    if not a.database.is_file(): parser.error('database must exist')
    if not all(x.is_dir() for x in a.source): parser.error('source directories must exist')
    if a.profile in ('scheduler','308') and (not a.aeon_worker or not a.aeon_worker.is_file()): parser.error('scheduler and 308 require an Aeon worker')
    sys.path[:0]=[str(x.resolve()) for x in a.source]
    p=a.output
    scheduled=a.profile=='scheduler'
    clocked=a.profile in ('mission-progress','308','scheduler')
    aeon=a.profile in ('308','scheduler')
    early=a.profile in ('continue','nextday')

    from engine import simulation
    from questless.sim.ledger import Asset
    from questless.contracts.engine import ContractTickReport
    from questless.contracts.validation import check_board
    from questless.sim.entities import Profession
    from popsim.resources import Economy
    from popsim.primitives import available
    from aevum.axiom.resolution import apply_awake_need_drift,apply_sleep_need_recovery
    from aevum.character.decision import score_self_directed_action
    from maxim.decisions.nac import NAc
    import tempfile,subprocess
    p.mkdir(parents=True, exist_ok=False)
    f=p/'world.db'
    backup(a.database, f)
    with sqlite3.connect(f) as c:
     c.row_factory=sqlite3.Row
     c.execute('begin immediate');day,raw=c.execute('select day,payload from integration_checkpoint').fetchone();assert (day>=308 if scheduled else day=={'continue':303,'nextday':304,'cross-day':305,'mission-progress':306,'308':307}[a.profile])
     (board,tracker,ledger,npcs,stats),_=load_historical_board(c,day)
     e=historical_popsim_snapshot(c,day,Economy)
     actor,_,t,ch,h=historical_aevum_snapshot(c,day)
     def balances():return procurement_balances(c,(113,114),policy="raw")
     before=balances();advance_native_day(simulation,c,day+1);day+=1;assert balances()==before
     tick=t+48 if scheduled else day*48+{'mission-progress':2,'308':3}.get(a.profile,0)
     if clocked:c.execute("update integration_clock set day=?,tick=?",(day,tick))
     report=historical_daily_need_projection(board,tracker,ledger,npcs,stats,before,day,Asset,Profession,ContractTickReport,check_board)
     assert board.next_id==2 and not board.live()
     persist_historical_board(c,day,(board,tracker,ledger,npcs,stats),mode='replace')
     expired=expire_reservations(e,day*48,preserve_order=True);assert len(expired)==(2 if a.profile=='continue' else 0)
     assert available(e,'food:113')==(before['113']['food'] if scheduled else {'continue':12,'nextday':11,'cross-day':9,'mission-progress':8,'308':7}[a.profile])
     persist_historical_popsim(c,day,e,mode='replace')
     if aeon:
      _,snap,rng=historical_aeon_snapshot(c)
      x=historical_aeon_worker(a.aeon_worker,snap,rng,tick)
      if scheduled:print('mission results',x['results'])
      else:assert not x['results']
      persist_historical_aeon(c,tick,x)
     initial=dict(ch['needs']);apply_daily_need_cycle(ch,apply_awake_need_drift,apply_sleep_need_recovery,awake_hours=16,sleep_hours=8);persist_historical_aevum(c,tick,ch,day=day)
     with tempfile.TemporaryDirectory() as tmp:
      blob,h=c.execute('select memory,sha256 from integration_actor_memory where actor_id=645').fetchone();mf=Path(tmp)/'m.json';n=restore_memory(NAc,(blob,h),mf);learning=n.get_links_for_event('procurement:C-0001')[0].predicted_value
     result=dict(day=day,balances=before,contracts=len(board.contracts),next_id=board.next_id,live=len(board.live()),expired_reservations=expired,available=available(e,'food:113'),initial_needs=initial,final_needs=ch['needs'],memory=learning,report=asdict(report))
     s=json.loads(raw);s['day']=day
     if clocked:s[f'day{day-1}_projection']=s['current_projection']
     elif a.profile=='cross-day':s['previous_projection']=s['current_projection']
     s['current_projection']={'day':day,'economic_projection':before,'plan_status':'invalidated','memory_status':'historical; decay disabled','location_status':'requires refresh'}
     if not early:s['current_projection']['actors']={str(i):c.execute('select current_location_id from actors where id=?',(i,)).fetchone()[0] for i in (142,645,106,209)}
     s['continuation_test' if early else f'continuation_day{day}']=result
     persist_checkpoint_payload(c,s,day=day,default=str)
     assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
     assert not c.execute('pragma foreign_key_check').fetchall()
     if clocked:verify_projection_registry(c,s)
     c.commit()
     print(json.dumps(result,default=str,indent=2));(p/'results.json').write_text(json.dumps(result,default=str,indent=2))

# Restore checkpoint
def restore_checkpoint_main():
    import sys as _sys
    from pathlib import Path as _Path
    from rpg_world.characters import score_named_actions
    from rpg_world.characters import restore_memory
    from rpg_world.state import sha, verify_checkpoint, digest,historical_popsim_snapshot,historical_aevum_snapshot,historical_aeon_snapshot
    from rpg_world.upstream import historical_aeon_worker
    from rpg_world.economy import load_historical_board, procurement_balances
    from rpg_world.upstream import plan_source
    from contextlib import closing
    import sys,sqlite3,pickle,hashlib,json,tempfile
    from pathlib import Path
    import argparse
    PROFILES = {'306-action-results': {'available': 8, 'memory': {'meal:645': 0.72649592}, 'tick_offset': 1, 'default_db': None}, '307-action': {'available': 7, 'memory': {'meal:645': 0.7647864912}, 'tick_offset': None, 'default_db': None}, '308-action': {'available': 6, 'memory': {'meal:645': 0.797716382432}, 'tick_offset': None, 'default_db': None}, 'cross-day-results': {'available': 9, 'memory': {'meal:645': 0.681972}, 'tick_offset': 0, 'default_db': None}, 'feed-recovery-results': {'available': 11, 'memory': {'procurement:C-0001': 0.57, 'meal:645': 0.57}, 'tick_offset': 0, 'default_db': 'b.db'}, 'investigate-action': {'available': 8, 'memory': {'meal:645': 0.72649592}, 'tick_offset': None, 'default_db': None}, 'nextday-results': {'available': 10, 'memory': {'procurement:C-0001': 0.57, 'meal:645': 0.6302}, 'tick_offset': 0, 'default_db': 'meal.db'}, 'scarcity': {'available': None, 'memory': {'meal:645': 0.9181626761272063}, 'tick_offset': None, 'default_db': None}, 'scheduler-results': {'available': None, 'memory': {'meal:645': 0.9048403210781468}, 'tick_offset': None, 'default_db': None}}
    PROFILES.update({'purchase-close': {'available': None, 'memory': {'meal:645': .9296199014693974}, 'tick_offset': None, 'default_db': None}, 'unified-five-restore': {'available': 10, 'memory': {'procurement:C-0001': .57}, 'tick_offset': 0, 'default_db': '../unified_motivation/world.db'}})
    PROFILES['all-restore-results'] = {'available': 10, 'memory': {'procurement:C-0001': .57}, 'tick_offset': 0, 'default_db': '../unified_reservation_restore/world.db'}
    PROFILES['feedback-results'] = dict(PROFILES['nextday-results'], default_db='../unified_nextday/meal.db')
    parser=argparse.ArgumentParser(description="Historical checkpoint verification; trusted databases only (pickle).")
    parser.add_argument('profile', choices=[*PROFILES,'reserve-board-reload'])
    parser.add_argument('--legacy-root', type=Path)
    parser.add_argument('--sources', type=Path, help='Reviewed source root for reserve-board-reload')
    parser.add_argument('--provenance', type=Path, help='Declared checkout provenance JSON for reserve-board-reload')
    parser.add_argument('--db', type=Path)
    parser.add_argument('--aeon-worker', type=Path, help='Historical Aeon RNG worker for purchase-close')
    parser.add_argument('--output', type=Path, required=True)
    args=parser.parse_args()
    if not __debug__:parser.error('Assertions must be enabled')
    if args.profile=='reserve-board-reload':
     if not all((args.sources,args.provenance,args.db)):
      parser.error('reserve-board-reload requires --sources, --provenance and --db')
     sources=args.sources.resolve(strict=True)
     checkout,declared=plan_source(sources,'questless-*','src',json.loads(args.provenance.read_text()))
     dbpath=args.db.resolve(strict=True)
     output=args.output.resolve();output.mkdir(parents=True,exist_ok=False)
     with closing(sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)) as c:
      before=digest(c)
      (output/'source-manifest.json').write_text(json.dumps(dict(source=declared,
          input_sql_digest=before,profile=args.profile,qualified=False),indent=2))
      sys.path.insert(0,str(checkout))
      from questless.sim.ledger import Asset
      from questless.contracts.model import Status
      day=c.execute('select day from integration_checkpoint').fetchone()[0]
      (board,tracker,ledger,npcs,stats),size=load_historical_board(c,day)
      ct=board.contracts['C-0001']
      assert ct.status==Status.FULFILLED and board.next_id==2 and day==ct.closed_tick
      ledger.check_conservation();assert not board.live()
      balances=procurement_balances(c,(113,114),policy='raw')
      for i in (113,114):
       assert ledger.balance(str(i),Asset.COIN)==balances[str(i)]['coin']
       assert ledger.balance(str(i),Asset.FOOD)==balances[str(i)]['food']
      assert digest(c)==before
      assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
      assert not c.execute('pragma foreign_key_check').fetchall()
      result=dict(day=day,closed_tick=ct.closed_tick,contract='C-0001',status='fulfilled',
          next_id=board.next_id,live_contracts=False,balances=balances,
          snapshot_bytes=size,sql_digest=before,qualified=False)
     (output/'results.json').write_text(json.dumps(result,indent=2))
     print(json.dumps(result,indent=2));sys.exit(0)
    if args.legacy_root is None:parser.error('--legacy-root required for this profile')
    profile=PROFILES[args.profile]
    r=args.legacy_root
    p=r/args.profile
    sys.path[:0]=[str(next((r/'quest_bridge/src').iterdir())/'src'),str(r/'replan/popsim-main/src'),str(r/'retest/src/Maxim-main/src'),str(r/'retest/src/Caerness-master'),str(r/'retest/src/Aevum-main/src')]
    from questless.sim.ledger import Asset
    from questless.contracts.model import Status
    from popsim.resources import Economy
    from popsim.primitives import available
    from maxim.decisions.nac import NAc
    from engine import simulation
    from aevum.character.decision import score_self_directed_action
    f=args.db or (p/profile['default_db'] if profile['default_db'] else None)
    if f is None or not f.is_file(): parser.error('existing database required')
    with sqlite3.connect(f.resolve().as_uri() + "?mode=ro", uri=True) as c:
     before=sha('\n'.join(c.iterdump()).encode());day,payload,mem=verify_checkpoint(c,simulation.current_day(c))
     (board,tracker,ledger,npcs,stats),_=load_historical_board(c,day);ledger.check_conservation();assert board.contracts['C-0001'].status==Status.FULFILLED
     e=historical_popsim_snapshot(c,day,Economy);balances={}
     for i in (113,114):
      cash,owner,loc=c.execute('select cash,owner_actor_id,location_id from civilian_enterprises where id=?',(i,)).fetchone();stock=c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0];assert cash==ledger.balance(str(i),Asset.COIN) and stock==ledger.balance(str(i),Asset.FOOD);balances[i]=dict(cash=cash,stock=stock,owner=owner,location=loc)
     assert e.holdings['food:113']['quantity']==balances[113]['stock'];assert available(e,'food:113')==(balances[113]['stock'] if profile['available'] is None else profile['available']);assert e.positions['645']['node']==str(balances[113]['location'])
     if args.profile == 'purchase-close':
      for i in (113,114):
       assert e.holdings[f'food:{i}']['quantity']==balances[i]['stock']
       assert e.positions[str(balances[i]['owner'])]['node']==str(balances[i]['location'])
      atick,snap,rng=historical_aeon_snapshot(c,expected_tick=c.execute('select tick from integration_clock').fetchone()[0])
      worker=args.aeon_worker or r/'unified_aeon_rng/worker.py'
      x=historical_aeon_worker(worker,snap,rng,atick);assert not x['results'];assert x['snapshot']==snap;assert x['rng']==rng
     memories={}
     with tempfile.TemporaryDirectory() as tmp:
      for actor,blob,h in c.execute('select actor_id,memory,sha256 from integration_actor_memory'):
       path=Path(tmp)/f'{actor}.json';n=restore_memory(NAc,(blob,h),path);memories[actor]=h
       if actor==645:
        if args.profile == 'feedback-results': meal=n.get_links_for_event('meal:645')[0].predicted_value
        for event,expected in profile['memory'].items():assert abs(n.get_links_for_event(event)[0].predicted_value-expected)<1e-8
     assert 645 in memories;assert before==sha('\n'.join(c.iterdump()).encode());assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
     if args.profile == 'all-restore-results':
      result=dict(day=day,balances=balances,available=available(e,'food:113'),memory_owners=list(memories),next_contract=board.next_id,sql_hash=before,restored=['Caerness','Questless','PopSim','Maxim'],aevum='imported only; no persisted motivations',new_contract=False)
     else:
      expected_tick=c.execute('select tick from integration_clock').fetchone()[0] if profile['tick_offset'] is None else day*48+profile['tick_offset']
      actor,ad,at,ch,ah=historical_aevum_snapshot(c,day,expected_tick=expected_tick)
      assert actor==balances[113]['owner']
      if args.profile == 'feedback-results':
       import copy
       acts=[{'name':'prepare','action_type':'prepare','satisfies':{'hunger':23}},{'name':'alternative','action_type':'alternative','satisfies':{'hunger':23}}]
       def evaluate(expectation):
        character=copy.deepcopy(ch)
        character['activity_preferences'].update(prepare=expectation*100,alternative=60)
        scores=score_named_actions(score_self_directed_action, character, lambda: {'day':day,'hour':0}, acts)
        return dict(expectation=expectation,scores=scores,selected=max(scores,key=scores.get))
       result=dict(day=day,actor=actor,baseline=evaluate(.5),after_first=evaluate(.57),restored=evaluate(meal),sql_hash=before)
       assert result['baseline']['selected']=='alternative' and result['restored']['selected']=='prepare',result
      else:
       acts=[{'name':'contract','action_type':'train','satisfies':{'hunger':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
       scores=score_named_actions(score_self_directed_action, ch, lambda: {'day':day,'hour':0}, acts)
       result=dict(scores=scores,actor=actor,day=day,balances=balances,available=available(e,'food:113'),memory_owners=list(memories),next_contract=board.next_id,sql_hash=before,restored=['Caerness','Questless','PopSim','Maxim','Aevum'],aevum='restored and scored',new_contract=False)
     assert before==sha('\n'.join(c.iterdump()).encode())
     print(json.dumps(result,indent=2));args.output.write_text(json.dumps(result,indent=2))

if __name__ == "__main__":
    dispatch({
        'cross_refresh': cross_refresh_main,
        'daily_progression': daily_progression_main,
        'restore_checkpoint': restore_checkpoint_main,
    })
