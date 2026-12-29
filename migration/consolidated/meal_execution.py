"""Historical meal execution profiles; trusted disposable databases only."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from rpg_world.characters import (learning_clock, score_named_actions,preparation_scores,
    colocated_kin,resolve_family_activity,learn_historical_activity,observe_result)
from rpg_world.runtime import perceived_state
from rpg_world.economy import dispatch_trade,native_offer_trade
from rpg_world.state import historical_aevum_snapshot,historical_aeon_snapshot,persist_historical_aeon,persist_historical_aevum
from rpg_world.characters import restore_memory
from rpg_world.characters import persist_memory
from rpg_world.state import record_integration_receipt, has_integration_receipt, persist_checkpoint_payload, backup, sha, verify_projection_registry, verify_checkpoint
import argparse, os, sys, sqlite3, json, pickle, hashlib, tempfile
from pathlib import Path
from dataclasses import asdict

def meal_scores(score_action, character, day, tick, profile):
 hour=0 if profile in ('306','feedback') else (tick%48)/2
 names=('prepare','alternative') if profile=='feedback' else ('prepare',)
 return preparation_scores(score_action,character,day,hour,names=names)

def family_duty(c, score, resolve, record_recent, aeon_worker, *, crash=False):
    """Reproduce the historical family action in the caller's transaction."""
    receipt='family:15036'
    if has_integration_receipt(c,receipt):
        return None
    day,tick=c.execute('select day,tick from integration_clock').fetchone()
    assert tick==15036
    actor,day,tick,ch,_=historical_aevum_snapshot(c,day,expected_tick=tick)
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
    c.execute('update integration_clock set tick=?',(nt,))
    persist_historical_aevum(c,nt,ch)
    if crash: os._exit(81)
    _,snap,rng=historical_aeon_snapshot(c,expected_tick=tick)
    x=aeon_worker(dict(snapshot=snap,rng=rng,tick=nt))
    assert not x['results']
    persist_historical_aeon(c,nt,x)
    result=dict(actor=actor,kin=[list(k) for k in kin],location=loc,scores=scores,before=before,
                after=ch['needs'],tick_before=tick,tick_after=nt,outcome=out)
    s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
    s['family_action']=result
    s['current_projection'].update(action_tick=nt,plan_status='invalidated')
    verify_projection_registry(c,s)
    persist_checkpoint_payload(c,s)
    record_integration_receipt(c,receipt,day,'family_duty')
    return result


def family_feedback(c,note_perception,NAc,Valence):
    """Learn from completed family activity, not from assumed reciprocal consent."""
    day,tick=c.execute('select day,tick from integration_clock').fetchone()
    s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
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
    old,h=c.execute('select memory,sha256 from integration_actor_memory where actor_id=?',(a,)).fetchone()
    with tempfile.TemporaryDirectory() as tmp:
        m=Path(tmp)/'memory.json'
        n=restore_memory(NAc,(old,h),m)
        clock=json.loads(old)['saved_at']+10800
        v=learn_historical_activity(n,m,signature='family:140',outcome='duty_completed',valence=Valence.POSITIVE,
                                    clock=clock,delay=10800,stamp_link=True)
        persist_memory(c,a,m.read_bytes(),historical=True,mode='update')
    result=dict(day=day,tick=tick,perceptions=perceptions,expectation=v,actor=a,spouse=b,location=loc)
    s['family_social_feedback']=result
    verify_projection_registry(c,s)
    persist_checkpoint_payload(c,s)
    record_integration_receipt(c,'family_feedback:15042',day,'family_feedback')
    return result


def run_family(a,f,output):
    from contextlib import closing
    import subprocess
    if a.profile=='family':
        from aevum.character.decision import score_self_directed_action,record_recent_action
        from aevum.axiom.resolution import resolve_self_directed_action
        def worker(payload):
            return json.loads(subprocess.check_output([sys.executable,str(a.aeon_worker.resolve())],input=json.dumps(payload),text=True))
    else:
        from onesim.tom import note_perception
        from maxim.decisions.nac import NAc,Valence
    if a.initialize_from:
        backup(a.initialize_from,f)
    with closing(sqlite3.connect(f)) as c,c:
        c.row_factory=sqlite3.Row
        c.execute('begin immediate')
        result=family_duty(c,score_self_directed_action,resolve_self_directed_action,record_recent_action,worker,crash=a.crash) if a.profile=='family' else family_feedback(c,note_perception,NAc,Valence)
        assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
        assert not c.execute('pragma foreign_key_check').fetchall()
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
    d,s,blob=verify_checkpoint(c,simulation.current_day(c))
    seller,buyer,offer=s['trade_fixture']
    loc=lambda x:c.execute('select current_location_id from actors where id=?',(x,)).fetchone()[0]
    assert loc(142)==loc(645)==s['location']
    n=restore_memory(NAc,(blob,sha(blob)),p/'input.json')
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
    persist_checkpoint_payload(c,s,memory=m.read_bytes(),checkpoint_id=1)
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    return dict(branch=branch,day=d,scores=scores,before=before,after=after,initial=initial,final=final,contract=cid,expectation=v)


def reload_planned_purchase(c,result,simulation,NAc,p):
    d,s,blob=verify_checkpoint(c,simulation.current_day(c))
    assert d==result['day'] and s['planner']['balances']==result['final']
    n=restore_memory(NAc,(blob,sha(blob)),p/'reload.json')
    assert abs(n.get_links_for_event('purchase:294')[0].predicted_value-(result['expectation'] or .57))<1e-9
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    result['reload']=True


def unified_meal(c,simulation,health,agriculture,NAc,Valence,BoundedPlanner,PerceivedState,expand,initial,new_person,goal,p):
    d,s,blob=verify_checkpoint(c,simulation.current_day(c))
    seller,buyer,_=s['trade_fixture']
    person,view,cash,stock=actor142_food_context(c,d,s,health,new_person,goal,PerceivedState)
    v=view();plan=BoundedPlanner().choose(v)['selected']['steps'];assert plan[0]['recipe']=='prepare',plan
    before=stock(buyer);state,err=expand(v,initial(v),plan[0],3);assert state is not None,err
    record_integration_receipt(c,'meal:301:142',d,'prepare')
    agriculture._stock_upsert(c,buyer,5,2,-1,d);assert stock(buyer)==state['food']==before-1
    person['condition'].update({k:state[k] for k in person['condition'] if k in state})
    after=BoundedPlanner().choose(view())['selected']['steps']
    f=p/'memory.json';n=restore_memory(NAc,(blob,sha(blob)),f)
    learn=observe_result(n,'meal:142','prepared',Valence.POSITIVE).predicted_value
    n.save(str(f),overwrite=True)
    result=dict(day=d,stock_before=before,stock_after=stock(buyer),supplier_stock=stock(seller),
                cash=[cash(seller),cash(buyer)],plan=plan,after=after,condition=person['condition'],learning=learn)
    s['meal']=result;s.pop('current_projection',None)
    persist_checkpoint_payload(c,s,memory=f.read_bytes(),checkpoint_id=1)
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    return result


def reload_unified_meal(c,result,simulation,NAc,p):
    _,s,blob=verify_checkpoint(c,simulation.current_day(c))
    assert s['meal']==result
    n=restore_memory(NAc,(blob,sha(blob)),p/'memory.json')
    assert n.get_links_for_event('meal:142')[0].predicted_value==result['learning']
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()


def initialize_motivation(c):
    day=c.execute('select day from integration_checkpoint').fetchone()[0]
    actor=c.execute('select owner_actor_id from civilian_enterprises where id=113').fetchone()[0]
    assert actor==645
    ch={'needs':{'hunger':80,'family_responsibility':50,'fatigue':60},'traits':{'rule_obedience':0},
        'activity_preferences':{'train':57,'family_duty':50},'recent_actions':[]}
    blob=json.dumps(ch,sort_keys=True)
    c.execute('create table integration_aevum(actor_id integer primary key references actors(id),day integer,tick integer,snapshot text,sha256 text)')
    c.execute('insert into integration_aevum values(?,?,?,?,?)',(actor,day,day*48,blob,sha(blob)))


def project_motivation(c,score,awake_drift,sleep_recovery):
    day=c.execute('select day from integration_checkpoint').fetchone()[0]
    actor,day,tick,ch,_=historical_aevum_snapshot(c,day,expected_tick=day*48)
    acts=[{'name':'contract','action_type':'train','satisfies':{'hunger':40}},
          {'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
    def scores(hour):return score_named_actions(score,ch,lambda:{'day':day,'hour':hour},acts)
    initial=scores(0);before=dict(ch['needs'])
    awake_drift(ch,4);awake=dict(ch['needs']);sleep_recovery(ch,8);after=dict(ch['needs'])
    assert after['fatigue']==0 and after['hunger']==96
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    return dict(actor=actor,day=day,tick=tick,initial=before,awake=awake,after=after,initial_scores=initial,
                projected_scores=scores(12),projection_only=True)


def run_unified_food(a):
    from contextlib import closing
    import subprocess
    from rpg_world.state import digest
    p=a.output.resolve()
    sys.path[:0]=[str(x.resolve(strict=True)) for x in a.source]
    if a.profile=='motivation':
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
            c.execute('begin immediate');initialize_motivation(c)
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
    previous=os.environ.get('CAERNESS_DB_PATH')
    try:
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
    finally:
        if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=previous
    (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--profile', choices=['feed','recovery','305','feedback','306','307','308','scarcity','purchase','purchase-close','family','family-feedback','plan','unified-meal','motivation'], default='308')
 parser.add_argument('--database', type=Path, required=True)
 parser.add_argument('--source', type=Path, action='append', required=True, help='Pinned upstream import directory; repeat for each dependency')
 parser.add_argument('--initialize-from', type=Path)
 parser.add_argument('--output', type=Path, required=True)
 parser.add_argument('--aeon-worker', type=Path)
 parser.add_argument('--crash', action='store_true')
 parser.add_argument('--motivation-restore',action='store_true',help=argparse.SUPPRESS)
 a=parser.parse_args()
 if sys.flags.optimize: parser.error('Assertions must be enabled')
 if a.profile in ('plan','unified-meal','motivation'):
  if a.initialize_from or a.crash:parser.error('Profile uses a read-only --database and a new --output directory')
  if a.motivation_restore and a.profile!='motivation':parser.error('Invalid restore mode')
  return run_unified_food(a)
 if a.motivation_restore:parser.error('Motivation profile required')
 if a.crash and a.profile in ('feed','purchase','family-feedback'): parser.error('Historical profile has no crash injection')
 if a.profile in ('308','scarcity','purchase','purchase-close','family') and (not a.aeon_worker or not a.aeon_worker.is_file()): parser.error('Existing Aeon worker required')
 if any(not x.is_dir() for x in a.source): parser.error('Source directories must exist')
 f=a.database.resolve(); output=a.output.resolve()
 if output.exists() or output==f: parser.error('Output must be a new separate file')
 if a.initialize_from:
  if f.exists() or not a.initialize_from.is_file() or output==a.initialize_from.resolve(): parser.error('Initialization requires an existing source and new destination')
 else:
  if not f.is_file(): parser.error('Database must exist')
 sys.path[:0]=[str(x.resolve()) for x in a.source]
 if a.profile=='family-feedback' and not a.initialize_from: parser.error('family-feedback requires a separate initialized database')
 if a.profile in ('family','family-feedback'): return run_family(a,f,output)
 feedback=a.profile=='feedback'
 learned=a.profile in ('306','307','308','scarcity','purchase','purchase-close')
 day=308 if a.profile in ('scarcity','purchase','purchase-close') else 304 if a.profile in ('feed','recovery') else 305 if feedback else int(a.profile)
 receipt=f'{"learned-meal" if learned or feedback else "meal"}:{day}:645'
 if a.profile=='purchase-close': receipt='purchase-close:24'
 if a.profile=='purchase': receipt='scarcity-purchase:15034'
 from engine import simulation,agriculture
 from questless.sim.ledger import Asset
 from popsim.resources import Economy
 from popsim.planning import BoundedPlanner,PerceivedState,expand,initial
 from popsim.people import new_person,goal
 from maxim.decisions.nac import NAc,Valence
 from aevum.character.decision import score_self_directed_action,record_recent_action
 if a.initialize_from:
  backup(a.initialize_from, f)
 with sqlite3.connect(f) as c:
  c.row_factory=sqlite3.Row;c.execute('begin immediate');
  if a.profile not in ('feed','scarcity') and has_integration_receipt(c,receipt): print('duplicate no-op');sys.exit(0)
  d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();assert d==simulation.current_day(c);assert (d>=day if a.profile in ('scarcity','purchase','purchase-close') else d==day)
  stock=lambda:c.execute('select sum(quantity) from commercial_stock where enterprise_id=113 and good_id=2').fetchone()[0]
  _,b,h=c.execute('select * from integration_questless').fetchone();assert sha(b)==h;board,tracker,ledger,npcs,stats=pickle.loads(b)
  _,b,h=c.execute('select * from integration_popsim').fetchone();assert sha(b.encode())==h;e=Economy(**json.loads(b))
  actor,_,tick,b,h=c.execute('select * from integration_aevum').fetchone();assert sha(b.encode())==h;ch=json.loads(b);assert actor==645
  if learned or feedback or a.profile=='purchase':
   with tempfile.TemporaryDirectory() as tmp:
    blob,h=c.execute('select memory,sha256 from integration_actor_memory where actor_id=645').fetchone();mf=Path(tmp)/'m.json';n=restore_memory(NAc,(blob,h),mf);expectation=n.get_links_for_event('meal:645')[0].predicted_value
  if a.profile=='purchase':
   from engine import merchant
   before=stock();assert before==0
   cash,loc=c.execute('select cash,location_id from civilian_enterprises where id=113').fetchone()
   sid,qty,sloc=c.execute('select id,quantity,location_id from commercial_stock where enterprise_id=114 and good_id=2').fetchone();assert loc==sloc
   person=new_person('645');person['condition'].update(nourishment=100-ch['needs']['hunger'],rest=100-ch['needs']['fatigue']);vals={'cash':cash,'food':before,'raw':0,'position':'bakery','shop_stock':qty,'household_food':0,'social_partners':[],'worker':False}
   v=perceived_state(PerceivedState,'645',tick,person,vals,[goal('645','nourishment','pressure',30,70)],source='Caerness projection',budget=3,commitment={'due':32,'fulfilled':True})
   plan=BoundedPlanner().choose(v)['selected']['steps'];print(plan,flush=True);assert plan[0]['recipe']=='purchase';state,err=expand(v,initial(v),plan[0],3);assert state is not None,err
   cid=native_offer_trade(c,merchant,114,113,sid,2,4)
   ledger.transfer('113','114',Asset.COIN,4,tick=d,reason='scarcity purchase');ledger.transfer('114','113',Asset.FOOD,2,tick=d,reason='scarcity purchase');ledger.check_conservation()
   e.holdings['food:113']['quantity']=stock();assert stock()==state['food']==ledger.balance('113',Asset.FOOD)==2
   ch['needs']['hunger']=100-state['nourishment'];ch['needs']['fatigue']=100-state['rest'];record_recent_action(ch,{'day':d,'hour':(tick%48)/2},'purchase',0.5)
   c.execute('update integration_clock set tick=?',(tick+1,));c.execute('update integration_aevum set tick=?',(tick+1,))
  else:
   if learned or feedback:
    if a.profile=='purchase-close':
     for i in (113,114):
      cash,owner,loc=c.execute('select cash,owner_actor_id,location_id from civilian_enterprises where id=?',(i,)).fetchone()
      qty=c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0]
      assert qty==ledger.balance(str(i),Asset.FOOD) and cash==ledger.balance(str(i),Asset.COIN)
      e.holdings[f'food:{i}']=dict(id=f'food:{i}',owner=str(owner),resource='food',quantity=qty,location=str(loc),carrier=None)
      e.positions[str(owner)]={'node':str(loc)}
    import copy
    profile=copy.deepcopy(ch);profile['activity_preferences'].update(prepare=expectation*100)
    if feedback: profile['activity_preferences']['alternative']=60
    scores=meal_scores(score_self_directed_action,profile,d,tick,a.profile);assert max(scores,key=scores.get)=='prepare',scores
   before=stock();assert before==ledger.balance('113',Asset.FOOD)==e.holdings['food:113']['quantity'];person=new_person('645');person['condition'].update(nourishment=100-ch['needs']['hunger'],rest=100-ch['needs']['fatigue']);vals={'cash':12 if a.profile=='purchase-close' else 16,'food':before,'raw':0,'position':'bakery','shop_stock':4 if a.profile=='purchase-close' else 0,'household_food':0,'social_partners':[],'worker':False};v=perceived_state(PerceivedState,'645',tick,person,vals,[goal('645','nourishment','pressure',30,70)],source='Caerness projection',budget=3,commitment={'due':32,'fulfilled':True});plan=BoundedPlanner().choose(v)['selected']['steps'];print(plan,flush=True);assert plan[0]['recipe']=='prepare';state,err=expand(v,initial(v),plan[0],3);assert state is not None,err
   agriculture._stock_upsert(c,113,5,2,-1,d);ledger.consume('113',Asset.FOOD,1,tick=d,reason='meal:645');ledger.check_conservation();
   if a.crash: os._exit(77)
   e.holdings['food:113']['quantity']=stock();assert stock()==state['food']==ledger.balance('113',Asset.FOOD)==before-1
   ch['needs']['hunger']=100-state['nourishment'];ch['needs']['fatigue']=100-state['rest']
   if learned:
    record_recent_action(ch,{'day':d,'hour':(0 if a.profile=='306' else (tick%48)/2)},'prepare',0.5)
    if a.profile!='306': c.execute('update integration_clock set tick=?',(tick+1,))
    c.execute('update integration_aevum set tick=?',(tick+1,))
  if a.profile in ('308','scarcity','purchase','purchase-close'):
   import subprocess
   _,snap,rng=historical_aeon_snapshot(c,expected_tick=tick)
   x=json.loads(subprocess.check_output([sys.executable,str(a.aeon_worker.resolve())],input=json.dumps(dict(snapshot=snap,rng=rng,tick=tick+1)),text=True))
   if a.profile in ('scarcity','purchase','purchase-close'): print('mission results',x['results'])
   else: assert not x['results']
   persist_historical_aeon(c,tick+1,x)
  for table,obj in [('integration_popsim',asdict(e)),('integration_aevum',ch)]:
   b=json.dumps(obj,sort_keys=True);c.execute(f'update {table} set snapshot=?,sha256=?',(b,sha(b.encode())))
  b=pickle.dumps((board,tracker,ledger,npcs,stats),protocol=4);c.execute('update integration_questless set snapshot=?,sha256=?',(b,sha(b)))
  if a.profile=='purchase':
   s=json.loads(raw);balances={str(i):{'coin':c.execute('select cash from civilian_enterprises where id=?',(i,)).fetchone()[0],'food':c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0]} for i in (113,114)}
   result=dict(day=d,tick=tick+1,plan=plan,balances=balances,contract=cid,needs=ch['needs']);s['current_projection']['economic_projection']=balances;s['current_projection']['action_tick']=tick+1;s['current_projection']['plan_status']='invalidated';s['scarcity_purchase']=result
   verify_projection_registry(c,s)
  else:
   with tempfile.TemporaryDirectory() as tmp:
    b,h=c.execute('select memory,sha256 from integration_actor_memory where actor_id=645').fetchone();assert sha(b)==h;mf=Path(tmp)/'m.json';mf.write_bytes(b)
    clock=None if a.profile=='feed' else json.loads(b)['saved_at']+(1800 if learned or feedback else 86400)
    n=NAc();n.load(str(mf),apply_decay=False)
    learn=learn_historical_activity(n,mf,signature='meal:645',outcome='prepared',valence=Valence.POSITIVE,
                                    clock=clock,stamp_link=a.profile!='feed')
    b=mf.read_bytes();persist_memory(c,645,b,historical=True,mode='update')
   result=dict(day=d,actor=actor,stock_before=before,stock_after=stock(),needs=ch['needs'],plan=plan,learning=learn)
   s=json.loads(raw)
   if learned:
    result=dict(expectation_before=expectation,scores=scores,**result)
    s['current_projection']['economic_projection']['113']['food']=stock();s['current_projection']['action_tick']=tick+1;s['current_projection']['plan_status']='invalidated'
    s[f'meal_{tick}' if a.profile in ('scarcity','purchase-close') else f'meal_day{day}']=result
    verify_projection_registry(c,s)
    if a.profile=='purchase-close': s['purchase_close']={'contract':24,'completed_steps':['purchase','prepare'],'tick':tick+1}
    if a.profile=='scarcity': receipt=f'learned-meal:{d}:{tick}:645'
   else:
    if feedback: result=dict(expectation_before=expectation,scores=scores,**result)
    s['current_projection']={'day':d,'status':'meal committed; other projections require refresh','supplier_food':stock()};s['feed']=result
  persist_checkpoint_payload(c,s);record_integration_receipt(c,receipt,d,'purchase' if a.profile=='purchase' else 'prepare');assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();c.commit();print(json.dumps(result));output.write_text(json.dumps(result,indent=2))

if __name__ == "__main__":
 main()
