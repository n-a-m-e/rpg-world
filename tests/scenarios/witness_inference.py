import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from rpg_world.state import (record_integration_receipt,persist_checkpoint_payload,backup,sha,verify_projection_registry,
    advance_historical_subday,historical_aevum_snapshot,persist_historical_aevum,database_integrity_report)
from rpg_world.environment import current_actor_location,note_local_actor
from rpg_world.runtime import perceived_state
from rpg_world.information import (anonymous_native_account,note_anonymous_observation,identity_reliability as reliability,
    publish_identity_allegation,claim_belief_envelopes,unverified_policy_vote,completed_anonymous_mission,
    mission_identity_review,anonymous_report_inference,observed_anonymous_report,infer_known_facts,observe_testimony)
from rpg_world.upstream import compare_identity_accounts,identity_transmission_series
import argparse, sys, os, json, sqlite3, hashlib, subprocess
from pathlib import Path
from datetime import datetime,timedelta
from types import SimpleNamespace as N

def revisit(c, prior, branch, simulation, ecology, note_perception, stale_belief):
    def loc(actor):
        return current_actor_location(c,actor)
    def name(location):
        return c.execute('select name from locations where id=?',(location,)).fetchone()[0]
    day=simulation.current_day(c); target=loc(645); origin=loc(142)
    memory={}
    note_perception(memory,'645','Sable Pike',str(prior),name(prior),'unknown','last co-location',139,139)
    def stale():
        return stale_belief(memory,[('645','Sable Pike')],lambda _:str(loc(645)))
    before=stale(); plan=None
    if branch=='visit':
        plan=ecology.start_travel(c,'actor',142,target,metadata={'experiment':'witness revisit'})
    for _ in range(19):
        simulation.advance_connection(c,1)
    now=simulation.current_day(c); surprise=None
    surprise=note_local_actor(c,note_perception,memory,142,645,label='Sable Pike',attitude='unknown',evidence='co-location',tick=now,day=now)
    eid=simulation.log_event(c,simulation.SimEvent(now,'investigator_location_knowledge','Investigator location knowledge',json.dumps(memory),source_actor_id=142,visibility='private'))
    return dict(start=day,end=now,origin=origin,target=target,observer_end=loc(142),subject_end=loc(645),stale_before=before,stale_after=stale(),surprise=surprise,memory=memory,event=eid,plan=plan,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))


def run_revisit(args,p):
    from engine import db,simulation,ecology
    from onesim.tom import note_perception,stale_belief
    with sqlite3.connect(args.prior_database.resolve().as_uri()+'?mode=ro',uri=True) as old:
        rows=dict(old.execute('select id,current_location_id from actors where id in (142,645)'))
        if rows[142]!=rows[645]: raise ValueError('historical co-location not established')
    out={}; previous=os.environ.get('CAERNESS_DB_PATH')
    try:
        for branch in ('visit','remote'):
            dest=p/(branch+'.db');backup(args.database,dest)
            os.environ['CAERNESS_DB_PATH']=str(dest)
            with db.connect() as c:
                out[branch]=revisit(c,rows[645],branch,simulation,ecology,note_perception,stale_belief)
                if out[branch]['integrity']!='ok' or out[branch]['fk']: raise ValueError('database integrity failure')
    finally:
        if previous is None: os.environ.pop('CAERNESS_DB_PATH',None)
        else: os.environ['CAERNESS_DB_PATH']=previous
    (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))


def investigation_attempt(c, BoundedPlanner, PerceivedState, expand, initial, request, new_person):
    """Execute the historical observation attempt in the caller's transaction."""
    day,tick=c.execute('select day,tick from integration_clock').fetchone()
    s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
    cp=s['current_projection']; inf=cp['witness_inference']
    assert inf['inferred']==['followup'] and not inf['identity_verified']
    verify_projection_registry(c,s)
    actor=142
    loc=c.execute('select current_location_id from actors where id=?',(actor,)).fetchone()[0]
    person=new_person(str(actor))
    vals={'position':str(loc),'anonymous_report':inf['anonymous_key']}
    routine=dict(person['routine'],conditional_steps=[request('observe')])
    person=dict(person,routine=routine)
    v=perceived_state(PerceivedState,actor,tick,person,vals,[],source='campaign evidence',budget=3,
        commitment={'due':tick+48,'fulfilled':True})
    plan=BoundedPlanner().choose(v,horizon=1)
    print(plan['selected'])
    assert plan['selected']['steps']==[request('observe')]
    state,err=expand(v,initial(v),request('observe'),1)
    assert state is not None,err
    # An attempt cannot resolve identity without fresh physical evidence.
    result=dict(actor=actor,day=day,start_tick=tick,end_tick=tick+state['elapsed'],action='observe',source_claim=inf['claim'],identity_verified=False,outcome='unresolved: no new physical evidence',condition_source='PopSim defaults, not authoritative',trajectory=state['trajectory'])
    assert advance_historical_subday(c,day,tick,state['elapsed'])==result['end_tick']
    cp['action_tick']=result['end_tick']; cp['plan_status']='invalidated'; cp['investigation_attempt']=result
    persist_checkpoint_payload(c,s,sort_keys=True)
    record_integration_receipt(c,f'investigate:{actor}:{tick}',day,'observe')
    verify_projection_registry(c,s)
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    return result


def run_attempt(args,p):
    from popsim.planning import BoundedPlanner,PerceivedState,expand,initial,request
    from popsim.people import new_person
    from contextlib import closing
    f=p/'world.db'; backup(args.database,f)
    with closing(sqlite3.connect(f)) as c, c:
        c.execute('begin immediate')
        result=investigation_attempt(c,BoundedPlanner,PerceivedState,expand,initial,request,new_person)
    result['restore']=json.loads(subprocess.check_output([sys.executable,str(args.restore_worker.resolve()),str(f)]))
    (p/'results.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))


def anonymous_witness(c,tick,build_witness_subject_account,CreatureIdentity):
    """Historical native fallback: no invented lighting, tiles or recognition history."""
    return anonymous_native_account(c,142,645,tick,build_witness_subject_account,CreatureIdentity,seed=1947)


def record_native_witness(c,build_witness_subject_account,transmitted_subject_account,CreatureIdentity):
    day,tick=c.execute('select day,tick from integration_clock').fetchone()
    s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
    account,loc=anonymous_witness(c,tick,build_witness_subject_account,CreatureIdentity)
    report=transmitted_subject_account(account,channel='rumor',source_eid=142,confidence=1.,propagation_depth=1)
    assert account['identity_confidence']==0
    result=dict(day=day,tick=tick,observer=142,location=loc,account=account,transmission=report,
                identity_claim_permitted=False,missing=['tile coordinates','lighting','verified recognition history'])
    s['current_projection']['native_witness']=result
    verify_projection_registry(c,s)
    persist_checkpoint_payload(c,s,sort_keys=True)
    record_integration_receipt(c,'native-witness:306:142:14689',day,'witness')
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    return result


def close_observation(c,build_witness_subject_account,CreatureIdentity,awake_drift,note_perception):
    day,tick=c.execute('select day,tick from integration_clock').fetchone()
    s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
    cp=s['current_projection'];attempt=cp['investigation_attempt']
    assert attempt['end_tick']==tick
    actor,_,at,ch,_=historical_aevum_snapshot(c,day,expected_tick=tick)
    assert actor==142
    before=dict(ch['needs'])
    elapsed=tick-attempt['start_tick']
    assert elapsed>0
    awake_drift(ch,elapsed/2)
    persist_historical_aevum(c,tick,ch)
    account,loc=anonymous_witness(c,tick,build_witness_subject_account,CreatureIdentity)
    key,_=note_anonymous_observation(c,note_perception,cp['investigation'],142,645,loc,tick,day,account)
    result=dict(day=day,tick=tick,account=account,anonymous_key=key,identity_verified=False,
                needs_before=before,needs_after=ch['needs'],awake_assumption=True)
    cp['investigation_followup']=result
    verify_projection_registry(c,s)
    persist_checkpoint_payload(c,s,sort_keys=True)
    record_integration_receipt(c,f'followup:142:{tick}',day,'witness')
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    return result


def run_observation(args,p):
    from contextlib import closing
    from game.identity_evidence import build_witness_subject_account
    from game.components import CreatureIdentity
    if args.profile=='native-account':
        from game.identity_evidence import transmitted_subject_account
    else:
        from aevum.axiom.resolution import apply_awake_need_drift
        from onesim.tom import note_perception
    f=p/'world.db';backup(args.database,f)
    with closing(sqlite3.connect(f)) as c,c:
        c.execute('begin immediate')
        result=record_native_witness(c,build_witness_subject_account,transmitted_subject_account,CreatureIdentity) if args.profile=='native-account' else close_observation(c,build_witness_subject_account,CreatureIdentity,apply_awake_need_drift,note_perception)
    with closing(sqlite3.connect(f)) as c:
        s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
        assert s['current_projection']['native_witness' if args.profile=='native-account' else 'investigation_followup']==result
        verify_projection_registry(c,s)
        assert c.execute('pragma integrity_check').fetchone()[0]=='ok' and not c.execute('pragma foreign_key_check').fetchall()
    result['restore']=json.loads(subprocess.check_output([sys.executable,str(args.restore_worker.resolve()),str(f)]))
    (p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))


def policy_gate(c,vote_worker):
    """Anonymous evidence alone cannot authorize an identity-specific sanction."""
    day,tick=c.execute('select day,tick from integration_clock').fetchone()
    s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
    cp=s['current_projection']
    assert not cp['followup_inference']['identity_verified']
    ids=[142,645,140]
    votes=['no','no','yes']
    vote=unverified_policy_vote(c,vote_worker,ids,votes,cp['followup_inference']['identity_verified'])
    result=dict(day=day,tick=tick,claim=cp['followup_inference']['claim'],identity_verified=False,
                votes=dict(zip(map(str,ids),votes)),native_tally=vote,sanction_applied=False)
    cp['policy_evidence_gate']=result
    verify_projection_registry(c,s)
    persist_checkpoint_payload(c,s,sort_keys=True)
    record_integration_receipt(c,f'policy-evidence:{tick}',day,'policy_evidence_gate')
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    return result


def mission_policy(c,simulation,build_demo_world,Fact,FactInferenceRule,MysteryGraph,vote_worker):
    """A completed anonymous intelligence mission still cannot identify a culprit."""
    day,tick=c.execute('select day,tick from integration_clock').fetchone()
    s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
    old=s['day306_projection']['followup_inference']
    completed_anonymous_mission(c,tick,1,old['claim'],old['identity_verified'])
    assert day==simulation.current_day(c)
    api=N(build_demo_world=build_demo_world,Fact=Fact,FactInferenceRule=FactInferenceRule,MysteryGraph=MysteryGraph)
    inferred=mission_identity_review(api,tick)
    ids=[142,645,140];votes=['no','no','yes']
    vote=unverified_policy_vote(c,vote_worker,ids,votes,old['identity_verified'])
    result=dict(day=day,tick=tick,mission=1,claim=old['claim'],inferred=inferred,identity_verified=False,
                votes=dict(zip(map(str,ids),votes)),tally=vote,sanction_applied=False)
    s['current_projection']['mission_policy']=result
    verify_projection_registry(c,s)
    record_integration_receipt(c,'mission-policy:1',day,'mission_policy')
    persist_checkpoint_payload(c,s,sort_keys=True)
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    return result


def run_policy_gate(args,p):
    from contextlib import closing
    f=p/'world.db'
    backup(args.database,f)
    def vote(ids,votes):
        cmd=[sys.executable,str(args.vote_worker.resolve()),'vote',*map(str,ids),*votes]
        if args.worker_source_root:cmd.extend(['--source-root',str(args.worker_source_root.resolve())])
        return json.loads(subprocess.check_output(cmd))
    if args.profile=='mission-policy':
        from engine import simulation
        from emergent_rpg.world.demo import build_demo_world
        from emergent_rpg.domain.models import Fact,FactInferenceRule
        from emergent_rpg.engine.mystery import MysteryGraph
    with closing(sqlite3.connect(f)) as c,c:
        c.execute('begin immediate')
        result=mission_policy(c,simulation,build_demo_world,Fact,FactInferenceRule,MysteryGraph,vote) if args.profile=='mission-policy' else policy_gate(c,vote)
    result['restore']=json.loads(subprocess.check_output([sys.executable,str(args.restore_worker.resolve()),str(f)]))
    (p/'results.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))


EVIDENCE_PROFILES=('evidence-worker','witness-chain','injury-mystery')
WITNESS_ACTORS=(99,143,144,145,146,147)


def recognized_accounts(transmit,similarity,conflict):
    """Native identity degradation probe; these are authored experimental allegations."""
    appearance={'build':'slender','complexion':'pale','eye_color':'green',
        'hair':{'color':'black','length':'long','texture':'straight','style':'braid'},
        'worn_items':[{'slot':'outer','label':'cloak','color':'blue','item_id':'secret-1','emblem':'oak'}]}
    original={'identification':'recognized','suspect_eid':140,'presented_name':'Witness-known person',
        'identity_confidence':.9,'description':appearance,'observation':{'quality':.9}}
    conflicting={**original,'suspect_eid':142,'presented_name':'Other person',
        'description':{**appearance,'build':'broad','complexion':'dark','eye_color':'brown','hair':{'color':'red'}}}
    reports=identity_transmission_series(transmit,original,99,.9,range(1,5),corruptions={4:'actor_blur'})
    return dict(original=original,conflicting=conflicting,reports=reports,
                **compare_identity_accounts(original,conflicting,similarity,conflict))


def evidence_integrity(c):
    return database_integrity_report(c)


def witness_envelopes(c,belief,cid):
    return claim_belief_envelopes(c,belief,cid,WITNESS_ACTORS)


def witness_chain(c,physical,belief):
    """Only testimony and subjective belief, not verified identity or objective truth."""
    assert physical['original']['suspect_eid']==140
    assert physical['conflicting']['suspect_eid'] not in (None,140)
    assert len(physical['reports'])==4
    cid=belief.ensure_claim(c,'test:witness:identity','The observed person was actor 140')
    def grant(actor,account,polarity='supports'):
        publish_identity_allegation(c,belief,cid,actor,account,140,polarity=polarity)
    grant(99,physical['original'])
    for actor,report in zip(WITNESS_ACTORS[1:5],physical['reports']):
        if report['suspect_eid'] is not None:grant(actor,report)
    grant(147,physical['original'])
    grant(147,physical['conflicting'],'contradicts')
    return dict(physical=physical,beliefs=witness_envelopes(c,belief,cid),**evidence_integrity(c))


def injury_mystery(c,branch,physical,simulation,belief,build_demo_world,Fact,FactInferenceRule,MysteryGraph):
    """A medical record establishes an injury, never the alleged cause."""
    assert branch in ('testimony_only','medical_record')
    day=simulation.current_day(c)
    injury=c.execute('select id,label,onset_day,severity from health_conditions where actor_id=645').fetchone()
    assert injury is not None
    assert len(physical['reports'])==4
    first=physical['reports'][0]
    assert first['suspect_eid']==140, 'First report does not identify alleged responsible person'
    cid=belief.ensure_claim(c,'injury:645:140:responsibility','Teren caused Sable’s injury')
    _,observed=publish_identity_allegation(c,belief,cid,142,first,140,evidence_kind='testimony',
        summary='Witness alleges Teren caused injury',source_actor=99)
    stance=observed.as_dict()
    facts={'allegation':'Witness alleges responsibility',
           'record':f'Native health condition {injury[0]} records injury onset day {injury[2]}',
           'confirmed':'Injury independently documented; cause remains unknown'}
    api=N(build_demo_world=build_demo_world,Fact=Fact,FactInferenceRule=FactInferenceRule,MysteryGraph=MysteryGraph)
    known={'allegation'}
    if branch=='medical_record':known.add('record')
    inferred=[x.fact_id for x in infer_known_facts(api,facts,{'verify':({'allegation','record'},'confirmed')},
        known,1,source=lambda k:'scenario' if k=='allegation' else 'health record')]
    assert inferred==(['confirmed'] if branch=='medical_record' else []), 'Unexpected medical inference'
    if inferred:
        documented=belief.ensure_claim(c,'injury:645:documented',facts['confirmed'])
        observe_testimony(c,belief,documented,142,evidence_kind='observation',summary=facts['record'],reliability=1)
    eid=simulation.log_event(c,simulation.SimEvent(day,'injury_investigation','Injury investigation',
        json.dumps({'condition_id':injury[0],'inferred':inferred,'responsibility':stance}),
        source_actor_id=142,visibility='private'))
    assert simulation.current_day(c)==day
    assert list(c.execute('select id,label,onset_day,severity from health_conditions where actor_id=645').fetchone())==list(injury)
    return dict(day=day,injury=list(injury),inferred=inferred,responsibility=stance,event=eid,**evidence_integrity(c))


def run_legacy_evidence(args,p):
    from contextlib import closing
    from engine import db,belief
    if args.transmit_worker:
        # The witness-chain archive omits its historical worker. An explicit,
        # reviewed substitute can be supplied, without assuming equivalence.
        cmd=[sys.executable,str(args.transmit_worker.resolve(strict=True))]
        env={**os.environ,'PYTHONPATH':str(args.witness_source.resolve(strict=True))}
    else:
        cmd=[sys.executable,__file__,'--profile','evidence-worker','--source',str(args.witness_source.resolve(strict=True))]
        env=os.environ.copy()
    physical=json.loads(subprocess.check_output(cmd,env=env))
    if args.profile=='injury-mystery':
        from engine import simulation
        from emergent_rpg.world.demo import build_demo_world
        from emergent_rpg.domain.models import Fact,FactInferenceRule
        from emergent_rpg.engine.mystery import MysteryGraph
        branches=('testimony_only','medical_record')
    else:branches=('witness',)
    out={};previous=os.environ.get('CAERNESS_DB_PATH')
    try:
        for branch in branches:
            f=p/(branch+'.db');backup(args.database,f)
            os.environ['CAERNESS_DB_PATH']=str(f.resolve())
            with closing(db.connect()) as c,c:
                c.execute('pragma foreign_keys=on');c.execute('begin immediate')
                result=(witness_chain(c,physical,belief) if branch=='witness' else
                    injury_mystery(c,branch,physical,simulation,belief,build_demo_world,Fact,FactInferenceRule,MysteryGraph))
            with closing(db.connect()) as c:
                evidence_integrity(c)
                if branch=='witness':
                    cid=result['beliefs']['99'][0]['claim_id']
                    assert witness_envelopes(c,belief,cid)==result['beliefs']
                else:
                    assert simulation.current_day(c)==result['day']
                    assert list(c.execute('select id,label,onset_day,severity from health_conditions where actor_id=645').fetchone())==result['injury']
            out[branch]=result
    finally:
        if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=previous
    result=out['witness'] if args.profile=='witness-chain' else out
    (p/'results.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))


def main():
    parser=argparse.ArgumentParser(description='Anonymous witness inference scenarios')
    parser.add_argument('--source', type=Path, action='append', required=True, help='Trusted upstream import directory; repeat for each engine')
    parser.add_argument('--database', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--profile', choices=['native','followup','revisit','attempt','policy-gate','mission-policy','native-account','observation-close',*EVIDENCE_PROFILES], default='followup')
    parser.add_argument('--transmit-worker', type=Path, help='Trusted historical transmission worker')
    parser.add_argument('--restore-worker', type=Path)
    parser.add_argument('--prior-database', type=Path)
    parser.add_argument('--vote-worker', type=Path)
    parser.add_argument('--worker-source-root',type=Path)
    parser.add_argument('--witness-source',type=Path,help='Trusted BAKERRRR source for isolated evidence worker')
    args=parser.parse_args()
    if sys.flags.optimize: parser.error('Assertions must be enabled')
    if args.profile=='evidence-worker':
        if len(args.source)!=1:parser.error('evidence-worker requires one isolated BAKERRRR source directory')
        sys.path.insert(0,str(args.source[0].resolve(strict=True)))
        from game.identity_evidence import transmitted_subject_account,description_match_score,subject_account_conflict_read
        print(json.dumps(recognized_accounts(transmitted_subject_account,description_match_score,subject_account_conflict_read)))
        return
    if not args.database or not args.output:parser.error('--database and --output required')
    if args.profile in EVIDENCE_PROFILES and not args.witness_source:parser.error('--witness-source required')
    if args.profile in ('policy-gate','mission-policy') and (args.vote_worker is None or not args.vote_worker.is_file()): parser.error('Existing --vote-worker required')
    if args.profile=='revisit' and args.prior_database is None: parser.error('--prior-database required for revisit')
    if args.profile not in ('revisit',*EVIDENCE_PROFILES) and args.restore_worker is None: parser.error('--restore-worker required')
    p=args.output.resolve(); p.mkdir(parents=True, exist_ok=False)
    sys.path[:0]=[str(x.resolve()) for x in args.source]
    if args.profile in EVIDENCE_PROFILES:return run_legacy_evidence(args,p)
    if args.profile=='revisit': return run_revisit(args,p)
    if args.profile=='attempt': return run_attempt(args,p)
    if args.profile in ('native-account','observation-close'):return run_observation(args,p)
    if args.profile in ('policy-gate','mission-policy'): return run_policy_gate(args,p)
    from engine import db,simulation,belief
    from onesim.tom import note_perception
    from rumor_engine import Rumor
    
    from emergent_rpg.world.demo import build_demo_world
    from emergent_rpg.domain.models import Fact,FactInferenceRule
    from emergent_rpg.engine.mystery import MysteryGraph
    f=p/'world.db';assert not f.exists()
    backup(args.database, f)
    os.environ['CAERNESS_DB_PATH']=str(f)
    with db.connect() as c:
     c.execute('begin immediate');day,tick=c.execute('select day,tick from integration_clock').fetchone();s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);cp=s['current_projection'];w=cp['native_witness' if args.profile=='native' else 'investigation_followup']
     if args.profile=='followup':w=dict(w,observer=142,location=c.execute('select current_location_id from actors where id=142').fetchone()[0])
     assert (day,tick)==(w['day'],w['tick']);a=w['account'];assert a['suspect_eid'] is None
     key,name=note_anonymous_observation(c,note_perception,cp['investigation'],w['observer'],645,w['location'],tick,day,a)
     if args.profile=='followup' and args.transmit_worker is None:raise ValueError('--transmit-worker required for followup')
     quality=w['transmission']['transmission']['carried_quality'] if args.profile=='native' else json.loads(subprocess.check_output([sys.executable,str(args.transmit_worker),json.dumps(a)]))['transmission']['carried_quality']
     rumor,cid,stance=observed_anonymous_report(c,belief,Rumor,w['observer'],key,name,quality,tick)
     api=N(build_demo_world=build_demo_world,Fact=Fact,FactInferenceRule=FactInferenceRule,MysteryGraph=MysteryGraph)
     inferred=anonymous_report_inference(api,rumor.content,tick,historical_unused_culprit_rule=True)
     result=dict(day=day,tick=tick,anonymous_key=key,prior_named_belief_unchanged=True,rumor_confidence=rumor.confidence_level,claim=cid,belief=stance,inferred=inferred,identity_verified=False,action_executed=False);cp['witness_inference' if args.profile=='native' else 'followup_inference']=result;persist_checkpoint_payload(c,s,sort_keys=True);record_integration_receipt(c,key if args.profile=='native' else 'inference:'+key,day,'witness_inference');c.commit()
    with sqlite3.connect(f) as c:
     s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);assert s['current_projection']['witness_inference' if args.profile=='native' else 'followup_inference']==result;verify_projection_registry(c,s);assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
    result['restore']=json.loads(subprocess.check_output([sys.executable,str(args.restore_worker),str(f)]));(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))

if __name__ == "__main__":
    main()
