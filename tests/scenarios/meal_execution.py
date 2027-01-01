"""Historical meal execution profiles; trusted disposable databases only."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from rpg_world.characters import actor_memory_record, persist_memory
from rpg_world.characters import (score_named_actions,
    colocated_kin,observe_memory_snapshot,observe_result)
from rpg_world.runtime import perceived_state
from rpg_world.economy import dispatch_trade
from tests.scenarios import preserve_database_path
from rpg_world.state import assert_database_integrity, advance_subday_clock, actor_mind, persist_actor_mind, dump, exploration_time
from rpg_world.information import read_espionage_state, advance_espionage
from rpg_world.upstream import run_worker
from rpg_world.characters import restore_memory
from rpg_world.state import backup, sha
from tests.scenarios import record_integration_receipt, has_integration_receipt, persist_checkpoint_payload, checkpoint_payload
import argparse, os, sys, sqlite3, json, tempfile
from pathlib import Path

def resolve_family_activity(resolve,recent,character,day,tick,*,require_same_day=False,quantized_duration=True):
    """Resolve native family activity; caller owns clock persistence and receipts."""
    world={'day':day,'hour':tick%48//2}
    outcome=resolve(world,character,{'action':'family','action_type':'family_duty',
                                    'action_data':{'satisfies':{'family_responsibility':40}}})
    duration=outcome['duration_hours'];n=int(duration*2)
    if n<=0:raise ValueError('Family activity must advance time')
    if require_same_day:assert world['day']==day and world['hour']==(tick+n)%48/2
    recent(character,{'day':day,'hour':tick%48/2},'family_duty',n/2 if quantized_duration else duration)
    return outcome,n


def family_duty(c, score, resolve, record_recent, aeon_worker, *, crash=False):
    """Reproduce the historical family action in the caller's transaction."""
    receipt='family:15036'
    if has_integration_receipt(c,receipt):
        return None
    day,tick=exploration_time(c)
    assert tick==15036
    actor=645
    ch=actor_mind(c,actor)
    before=ch['needs'].copy()
    name,loc=c.execute('select name,current_location_id from actors where id=?',(actor,)).fetchone()
    ch['name']=name
    kin=colocated_kin(c,actor,active_only=False,include_names=True)
    assert kin
    acts=[{'name':'contract','action_type':'train','satisfies':{'hunger':40}},
          {'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
    scores=score_named_actions(score,ch,lambda:{'day':day,'hour':tick%48/2},acts)
    assert max(scores,key=scores.get)=='family'
    out,duration=resolve_family_activity(resolve,record_recent,ch,day,tick,require_same_day=True,quantized_duration=False)
    nt=tick+duration
    assert advance_subday_clock(c,duration,expected_tick=tick)==nt
    persist_actor_mind(c,actor,ch)
    if crash: os._exit(81)
    read_espionage_state(c,expected_tick=tick)
    def progress(mode,payload):
        result=aeon_worker(mode,payload)
        assert not result['results']
        return result
    advance_espionage(c,progress,nt,7)
    result=dict(actor=actor,kin=[list(k) for k in kin],location=loc,scores=scores,before=before,
                after=ch['needs'],tick_before=tick,tick_after=nt,outcome=out)
    s=checkpoint_payload(c)
    s['family_action']=result
    s['current_projection'].update(action_tick=nt,plan_status='invalidated')
    persist_checkpoint_payload(c,s)
    record_integration_receipt(c,receipt,day,'family_duty')
    return result


def family_feedback(c,note_perception,NAc,Valence):
    """Learn from completed family activity, not from assumed reciprocal consent."""
    day,tick=exploration_time(c)
    s=checkpoint_payload(c)
    a,b=645,140
    loc=c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
    assert loc==c.execute('select current_location_id from actors where id=?',(b,)).fetchone()[0]
    assert s['family_action']['tick_after']==tick
    name=c.execute('select name from locations where id=?',(loc,)).fetchone()[0]
    perceptions={}
    for x,y in ((a,b),(b,a)):
        mem={}
        note_perception(mem,str(y),c.execute('select name from actors where id=?',(y,)).fetchone()[0],
                        str(loc),name,'unknown','co-location proxy',day,day)
        perceptions[str(x)]=mem
    old,h=c.execute('select memory,sha256 from explore_memory where actor=?',(a,)).fetchone()
    with tempfile.TemporaryDirectory() as tmp:
        m=Path(tmp)/'memory.json'
        n=restore_memory(NAc,(old,h),m)
        clock=json.loads(old)['saved_at']+10800
        v=observe_memory_snapshot(n,m,clock,event_type='social',signature='family:140',outcome='duty_completed',
                                  valence=Valence.POSITIVE,delay=10800).predicted_value
        persist_memory(c,a,m.read_bytes())
    result=dict(day=day,tick=tick,perceptions=perceptions,expectation=v,actor=a,spouse=b,location=loc)
    s['family_social_feedback']=result
    persist_checkpoint_payload(c,s)
    record_integration_receipt(c,'family_feedback:15042',day,'family_feedback')
    return result


def run_family(a,f,output):
    from contextlib import closing
    import subprocess
    if a.profile=='family':
        from aevum.character.decision import score_self_directed_action,record_recent_action
        from aevum.axiom.resolution import resolve_self_directed_action
        def worker(mode,payload):
            return run_worker(a.source_root.resolve(strict=True),mode,payload)
    else:
        from onesim.tom import note_perception
        from maxim.decisions.nac import NAc,Valence
    if a.initialize_from:
        backup(a.initialize_from,f)
    with closing(sqlite3.connect(f)) as c,c:
        c.row_factory=sqlite3.Row
        c.execute('begin immediate')
        result=family_duty(c,score_self_directed_action,resolve_self_directed_action,record_recent_action,worker,crash=a.crash) if a.profile=='family' else family_feedback(c,note_perception,NAc,Valence)
        assert_database_integrity(c)
    if result is None:
        print('duplicate no-op')
        return
    output.write_text(json.dumps(result,indent=2))
    print(json.dumps(result))


def actor142_food_context(c,day,s,health,new_person,goal,PerceivedState,*,raw=0):
    """The original planner fixture mapped newly purchased grain to ready food."""
    seller,buyer,_=s['trade_fixture']
    def stock(x):
        return c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(x,)).fetchone()[0]
    def cash(x):
        return c.execute('select cash from civilian_enterprises where id=?',(x,)).fetchone()[0]
    person=new_person('142')
    person['condition'].update(nourishment=35,rest=100,health=round(health.build_health_packet(c,142)['functional_capacity']))
    def view():
        vals={'cash':cash(buyer),'food':max(0,stock(buyer)-raw),'raw':raw,'position':'bakery',
              'shop_stock':stock(seller),'household_food':0,'social_partners':[],'worker':False}
        return perceived_state(PerceivedState,'142',day,person,vals,[goal('142','nourishment','pressure',30,70)],
            source='Caerness projection',budget=3,commitment={'due':32,'fulfilled':True})
    return person,view,cash,stock


def planned_purchase(c,branch,simulation,merchant,health,NAc,Valence,score,
                     BoundedPlanner,PerceivedState,new_person,goal,p):
    d=simulation.current_day(c);s=checkpoint_payload(c);blob,h=actor_memory_record(c,142)
    seller,buyer,offer=s['trade_fixture']
    loc=lambda x:c.execute('select current_location_id from actors where id=?',(x,)).fetchone()[0]
    assert loc(142)==loc(645)==s['location']
    n=restore_memory(NAc,(blob,h),p/'input.json')
    raw=c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(buyer,)).fetchone()[0]
    _,view,cash,stock=actor142_food_context(c,d,s,health,new_person,goal,PerceivedState,raw=raw)
    if branch=='unavailable':
        c.execute('update commercial_stock set quantity=0 where enterprise_id=? and good_id=2',(seller,))
    initial=[cash(seller),cash(buyer),stock(seller),stock(buyer)]
    char={'needs':{'hunger':80,'family_responsibility':50},'traits':{'rule_obedience':0},
          'activity_preferences':{'train':57,'family_duty':50},'recent_actions':[]}
    acts=[{'name':'procure','action_type':'train','satisfies':{'hunger':40}},
          {'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
    scores=score_named_actions(score,char,lambda:{'day':d,'hour':10},acts)
    assert max(scores,key=scores.get)=='procure'
    def plan():return BoundedPlanner().choose(view())['selected']['steps']
    before=plan();cid=None;v=None
    if before[0]['recipe']=='purchase':
        record_integration_receipt(c,'planned-purchase:294',d,'purchase')
        cid=dispatch_trade(c,merchant,buyer,offer,2)
        v=observe_result(n,'purchase:294','fulfilled',Valence.POSITIVE).predicted_value
    after=plan();final=[cash(seller),cash(buyer),stock(seller),stock(buyer)]
    assert sum(initial[:2])==sum(final[:2]) and sum(initial[2:])==sum(final[2:])
    m=p/(branch+'.json');n.save(str(m),overwrite=True)
    s['planner']=dict(day=d,actor=142,before=before,after=after,balances=final,contract=cid)
    persist_memory(c,142,m.read_bytes());persist_checkpoint_payload(c,s)
    assert_database_integrity(c)
    return dict(branch=branch,day=d,scores=scores,before=before,after=after,initial=initial,final=final,contract=cid,expectation=v)


def reload_planned_purchase(c,result,simulation,NAc,p):
    d=simulation.current_day(c);s=checkpoint_payload(c);blob,h=actor_memory_record(c,142)
    assert d==result['day'] and s['planner']['balances']==result['final']
    n=restore_memory(NAc,(blob,h),p/'reload.json')
    assert abs(n.get_links_for_event('purchase:294')[0].predicted_value-(result['expectation'] or .57))<1e-9
    assert_database_integrity(c)
    result['reload']=True


def unified_meal(c,simulation,health,agriculture,NAc,Valence,BoundedPlanner,PerceivedState,expand,initial,new_person,goal,p):
    d=simulation.current_day(c);s=checkpoint_payload(c);blob,h=actor_memory_record(c,142)
    seller,buyer,_=s['trade_fixture']
    person,view,cash,stock=actor142_food_context(c,d,s,health,new_person,goal,PerceivedState)
    v=view();plan=BoundedPlanner().choose(v)['selected']['steps'];assert plan[0]['recipe']=='prepare',plan
    before=stock(buyer);state,err=expand(v,initial(v),plan[0],3);assert state is not None,err
    record_integration_receipt(c,'meal:301:142',d,'prepare')
    agriculture._stock_upsert(c,buyer,5,2,-1,d);assert stock(buyer)==state['food']==before-1
    person['condition'].update({k:state[k] for k in person['condition'] if k in state})
    after=BoundedPlanner().choose(view())['selected']['steps']
    f=p/'memory.json';n=restore_memory(NAc,(blob,h),f)
    learn=observe_result(n,'meal:142','prepared',Valence.POSITIVE).predicted_value
    n.save(str(f),overwrite=True)
    result=dict(day=d,stock_before=before,stock_after=stock(buyer),supplier_stock=stock(seller),
                cash=[cash(seller),cash(buyer)],plan=plan,after=after,condition=person['condition'],learning=learn)
    s['meal']=result;s.pop('current_projection',None)
    persist_memory(c,142,f.read_bytes());persist_checkpoint_payload(c,s)
    assert_database_integrity(c)
    return result


def reload_unified_meal(c,result,simulation,NAc,p):
    d=simulation.current_day(c);s=checkpoint_payload(c);blob,h=actor_memory_record(c,142)
    assert s['meal']==result
    n=restore_memory(NAc,(blob,h),p/'memory.json')
    assert n.get_links_for_event('meal:142')[0].predicted_value==result['learning']
    assert_database_integrity(c)


def initialize_motivation(c,current_day):
    day=current_day(c)
    actor=c.execute('select owner_actor_id from civilian_enterprises where id=113').fetchone()[0]
    assert actor==645
    ch={'needs':{'hunger':80,'family_responsibility':50,'fatigue':60},'traits':{'rule_obedience':0},
        'activity_preferences':{'train':57,'family_duty':50},'recent_actions':[]}
    c.execute('create table if not exists explore_clock(id integer primary key check(id=1),tick integer not null)')
    c.execute('insert or ignore into explore_clock values(1,?)',(day*48,))
    assert c.execute('select tick from explore_clock').fetchone()[0]==day*48
    c.execute('create table if not exists explore_minds(actor integer primary key references actors(id),payload text not null)')
    c.execute('insert into explore_minds values(?,?)',(actor,dump(ch)))


def project_motivation(c,score,awake_drift,sleep_recovery):
    day,tick=exploration_time(c)
    actor=645
    assert tick==day*48
    ch=actor_mind(c,actor)
    acts=[{'name':'contract','action_type':'train','satisfies':{'hunger':40}},
          {'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
    def scores(hour):return score_named_actions(score,ch,lambda:{'day':day,'hour':hour},acts)
    initial=scores(0);before=dict(ch['needs'])
    awake_drift(ch,4);awake=dict(ch['needs']);sleep_recovery(ch,8);after=dict(ch['needs'])
    assert after['fatigue']==0 and after['hunger']==96
    assert_database_integrity(c)
    return dict(actor=actor,day=day,tick=tick,initial=before,awake=awake,after=after,initial_scores=initial,
                projected_scores=scores(12),projection_only=True)


def run_unified_food(a):
    from contextlib import closing
    import subprocess
    from rpg_world.state import digest
    p=a.output.resolve()
    sys.path[:0]=[str(x.resolve(strict=True)) for x in a.source]
    if a.profile=='motivation':
        from engine import simulation
        from aevum.character.decision import score_self_directed_action
        from aevum.axiom.resolution import apply_awake_need_drift,apply_sleep_need_recovery
        f=p/'world.db'
        if a.motivation_restore:
            with closing(sqlite3.connect(f.resolve(strict=True).as_uri()+'?mode=ro',uri=True)) as c:
                before=digest(c)
                result=project_motivation(c,score_self_directed_action,apply_awake_need_drift,apply_sleep_need_recovery)
                assert digest(c)==before
            (p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));return
        p.mkdir(parents=True,exist_ok=False);backup(a.database,f)
        with closing(sqlite3.connect(f)) as c,c:
            c.execute('begin immediate');initialize_motivation(c,simulation.current_day)
            assert not c.execute('pragma foreign_key_check').fetchall()
        cmd=[sys.executable,__file__,'--profile','motivation','--database',str(a.database.resolve()),'--output',str(p),'--motivation-restore']
        for src in a.source:cmd.extend(['--source',str(src.resolve())])
        subprocess.run(cmd,check=True);return
    from engine import db,simulation,health
    from maxim.decisions.nac import NAc,Valence
    from popsim.planning import BoundedPlanner,PerceivedState
    from popsim.people import new_person,goal
    if a.profile=='plan':
        from engine import merchant
        from aevum.character.decision import score_self_directed_action
    else:
        from engine import agriculture
        from popsim.planning import expand,initial
    p.mkdir(parents=True,exist_ok=False)
    with preserve_database_path():
        if a.profile=='plan':
            out=[]
            for branch in ('available','unavailable'):
                f=p/(branch+'.db');backup(a.database,f);os.environ['CAERNESS_DB_PATH']=str(f)
                with closing(db.connect()) as c,c:
                    c.execute('begin immediate')
                    r=planned_purchase(c,branch,simulation,merchant,health,NAc,Valence,score_self_directed_action,
                        BoundedPlanner,PerceivedState,new_person,goal,p)
                    assert bool(r['contract'])==(branch=='available')
                    if branch=='available':assert r['after'][0]['recipe']=='prepare'
                with closing(db.connect()) as c:reload_planned_purchase(c,r,simulation,NAc,p)
                out.append(r);print(r,flush=True)
        else:
            f=p/'world.db';backup(a.database,f);os.environ['CAERNESS_DB_PATH']=str(f)
            with closing(db.connect()) as c,c:
                c.execute('begin immediate')
                out=unified_meal(c,simulation,health,agriculture,NAc,Valence,BoundedPlanner,PerceivedState,expand,initial,new_person,goal,p)
            with closing(db.connect()) as c:reload_unified_meal(c,out,simulation,NAc,p)
    (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--profile', choices=['family','family-feedback','plan','unified-meal','motivation'], default='unified-meal')
 parser.add_argument('--database', type=Path, required=True)
 parser.add_argument('--source', type=Path, action='append', required=True, help='Pinned upstream import directory; repeat for each dependency')
 parser.add_argument('--initialize-from', type=Path)
 parser.add_argument('--output', type=Path, required=True)
 parser.add_argument('--source-root', type=Path, help='Reviewed upstream checkout root for isolated Aeon execution')
 parser.add_argument('--crash', action='store_true')
 parser.add_argument('--motivation-restore',action='store_true',help=argparse.SUPPRESS)
 a=parser.parse_args()
 if sys.flags.optimize: parser.error('Assertions must be enabled')
 if a.profile in ('plan','unified-meal','motivation'):
  if a.initialize_from or a.crash:parser.error('Profile uses a read-only --database and a new --output directory')
  if a.motivation_restore and a.profile!='motivation':parser.error('Invalid restore mode')
  return run_unified_food(a)
 if a.motivation_restore:parser.error('Motivation profile required')
 if a.crash and a.profile=='family-feedback': parser.error('Family feedback has no crash injection')
 if a.profile=='family' and (not a.source_root or not a.source_root.is_dir()): parser.error('Existing upstream source root required')
 if any(not x.is_dir() for x in a.source): parser.error('Source directories must exist')
 f=a.database.resolve(); output=a.output.resolve()
 if output.exists() or output==f: parser.error('Output must be a new separate file')
 if a.initialize_from:
  if f.exists() or not a.initialize_from.is_file() or output==a.initialize_from.resolve(): parser.error('Initialization requires an existing source and new destination')
 else:
  if not f.is_file(): parser.error('Database must exist')
 sys.path[:0]=[str(x.resolve()) for x in a.source]
 if a.profile=='family-feedback' and not a.initialize_from: parser.error('family-feedback requires a separate initialized database')
 return run_family(a,f,output)

if __name__ == "__main__":
 main()
