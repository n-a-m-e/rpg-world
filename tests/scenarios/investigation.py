"""Investigation verification scenarios."""
import sys
from pathlib import Path

# Permit isolated execution from outside the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.scenarios import dispatch, scenario_command, scenario_path, exploration_command
import sys as _sys
from pathlib import Path as _Path
from rpg_world.state import (record_integration_receipt,persist_checkpoint_payload,backup,sha,verify_projection_registry,
    advance_historical_subday,historical_aevum_snapshot,persist_historical_aevum,database_integrity_report)
from rpg_world.environment import current_actor_location,note_local_actor
from rpg_world.runtime import perceived_state
from rpg_world.information import (anonymous_native_account,note_anonymous_observation,identity_reliability as reliability,
    publish_identity_allegation,claim_belief_envelopes,unverified_policy_vote,completed_anonymous_mission,
    mission_identity_review,anonymous_report_inference,observed_anonymous_report,infer_known_facts,observe_testimony)
from rpg_world.upstream import compare_identity_accounts,identity_transmission_series
import argparse, os, json, sqlite3, hashlib, subprocess
from datetime import datetime,timedelta
from types import SimpleNamespace as N
from rpg_world.characters import (observe_historical_search as learn,social_character,social_tradeoff,
    social_option_scores,local_informant_scores,observe_result)
from rpg_world.information import publish_location_lead, observed_injury_inference, search_replan
from rpg_world.environment import current_actor_location as location, actor_present_at, start_report_guided_travel, advance_until_actor_location
from rpg_world.state import verify_checkpoint
from contextlib import closing
from rpg_world.characters import disclosure_scores, observe_historical_search

# Witness inference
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
        cmd=[*scenario_command('witness_inference'),'--profile','evidence-worker','--source',str(args.witness_source.resolve(strict=True))]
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


def witness_inference_main():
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

# Informant search
def copy_database(source, dest):
    backup(source, dest)
    os.environ['CAERNESS_DB_PATH'] = str(dest)


def location_name(c,loc):
    return c.execute('select name from locations where id=?',(loc,)).fetchone()[0]


def testimony(c,belief,Rumor,source,lead):
    """Historical authored location lead; never query the target for routing."""
    return publish_location_lead(c,belief,Rumor,source,142,lead,f'Sable is in {location_name(c,lead)}',
        claim_key=f'sable-location:{lead}')


def checked(c,result):
    result.update(integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
    assert result['integrity']=='ok' and not result['fk']
    return result


def search_lead(c,branch,memory,simulation,ecology,belief,Rumor,note_perception):
    day=simulation.current_day(c);origin=location(c,142)
    assert int(memory['645']['where'])==origin
    def local_presence(here):
        return actor_present_at(c,645,here)
    found=local_presence(origin)
    trace=[{'day':day,'search':origin,'found':found}]
    plan=None
    if not found and branch!='none':
        lead=5 if branch=='accurate' else 51
        assert location(c,99)==origin
        rumor,_,state=testimony(c,belief,Rumor,99,lead)
        trace.append({'report':rumor.content,'belief':state})
        plan=start_report_guided_travel(c,ecology,142,lead,state['stance'],metadata={'experiment':'reported lead'})
    for _ in range(19):
        simulation.advance_connection(c,1)
    now=simulation.current_day(c);here=location(c,142);found=local_presence(here)
    surprise=note_local_actor(c,note_perception,memory,142,645,label='Sable Pike',attitude='unknown',evidence='co-location',tick=now,day=now)
    trace.append({'day':now,'search':here,'found':found})
    eid=simulation.log_event(c,simulation.SimEvent(now,'investigator_search','Investigator search',
        json.dumps({'trace':trace,'memory':memory}),source_actor_id=142,visibility='private'))
    return checked(c,dict(trace=trace,plan=plan,found=found,memory=memory,surprise=surprise,event=eid))


def confront(c,skill,n,simulation,ecology,relationships,worker,Valence):
    ecology.start_travel(c,'actor',142,12,metadata={'experiment':'return to informant'})
    advance_until_actor_location(c,simulation,142,12,max_days=10)
    assert location(c,142)==location(c,199)==12
    social=worker(skill);full=social['resolution'][0]=='full_success'
    day=simulation.current_day(c)
    eid=simulation.log_event(c,simulation.SimEvent(day,'informant_dispute','Dispute over failed lead',
        json.dumps(social),source_actor_id=142,visibility='private'))
    relationships.record_relationship_effect(c,142,199,day,source_kind='mediation',source_id=eid,
        summary='Experimental dispute outcome',stance_delta=8 if full else -8,trust_delta=5 if full else -5)
    rel=c.execute('select stance,trust from relationships where actor_a_id=142 and actor_b_id=199').fetchone()
    v=observe_result(n,'dispute:199','resolution',Valence.POSITIVE if full else Valence.NEGATIVE).predicted_value
    return checked(c,dict(day=day,location=location(c,142),social=social,relationship=list(rel),expectation=v))


def dispute_followup(c,n,simulation,score):
    day=simulation.current_day(c)
    vals={k:n.get_links_for_event(k)[0].predicted_value for k in ('lead:199','dispute:199')}
    scores=social_option_scores(score,lambda:{'day':day,'hour':10},
        [('ask',vals['lead:199'],False),('reconcile',vals['dispute:199'],False),('family',.5,True)],
        connection=57,family=50)
    result=dict(day=day,values=vals,scores=scores,choice=max(scores,key=scores.get))
    result['event']=simulation.log_event(c,simulation.SimEvent(day,'dispute_followup','Follow-up activity selected',
        json.dumps(result),source_actor_id=142,visibility='private'))
    return checked(c,result)


def unified_search(c,n,memory,simulation,ecology,belief,Rumor,note_perception,score,Valence,
                   build_demo_world,Fact,FactInferenceRule,MysteryGraph,memory_path):
    """Native search, observed injury, specialist memory and checkpoint in one transaction."""
    c.execute('create table integration_checkpoint (id integer primary key, day integer, payload text not null, memory blob not null, sha256 text not null)')
    day=lambda:simulation.current_day(c)
    trace=[];start=day()
    assert location(c,142)==location(c,198)==12
    def event(kind,data):
        eid=simulation.log_event(c,simulation.SimEvent(day(),kind,kind,json.dumps(data),
            source_actor_id=142,visibility='private'))
        trace.append(dict(day=day(),event=eid,kind=kind,data=data))
    scores,_=local_informant_scores(c,score,lambda:{'day':day(),'hour':10},142,(198,199),n,connection=57)
    assert set(scores)=={198,199}
    source=max(scores,key=scores.get)
    event('source_selection',{'scores':scores,'source':source})
    lead={198:5,199:51}[source]
    _,cid,state=testimony(c,belief,Rumor,source,lead)
    assert state['stance']=='accepts'
    event('lead_received',{'claim':cid,'destination':lead,'belief':state})
    ecology.start_travel(c,'actor',142,lead,metadata={'experiment':'unified'})
    assert advance_until_actor_location(c,simulation,142,lead,max_days=60) is not None
    assert location(c,142)==lead
    found=actor_present_at(c,645,lead)
    assert found
    note_local_actor(c,note_perception,memory,142,645,label='Sable Pike',attitude='unknown',evidence='co-location',tick=day(),day=day())
    v=learn(n,source,found,Valence)
    event('search_result',{'found':found,'location':lead,'expectation':v})
    injury,inferred,record=observed_injury_inference(c,142,645,build_demo_world,Fact,FactInferenceRule,MysteryGraph,
        tick=1,presence_statement='Sable located')
    k=belief.ensure_claim(c,'injury:645:documented','Injury documented; responsibility unresolved')
    observe_testimony(c,belief,k,142,evidence_kind='observation',summary=record,reliability=1)
    event('medical_inference',{'condition':injury[0],'inferred':inferred})
    n.save(str(memory_path),overwrite=True);blob=memory_path.read_bytes()
    payload=dict(day=day(),actor=142,location=location(c,142),subject=645,subject_location=lead,
                 memory=memory,inferred=inferred,trace=trace,expectation=v,source=source)
    c.execute('insert into integration_checkpoint values(1,?,?,?,?)',(day(),json.dumps(payload),blob,sha(blob)))
    checked(c,{})
    return start


def reload_unified_search(c,start,simulation,NAc,path):
    d,s,blob=verify_checkpoint(c,simulation.current_day(c))
    assert d==s['day'] and location(c,142)==s['location']
    path.write_bytes(blob)
    m=NAc();m.load(str(path),apply_decay=False)
    assert m.get_links_for_event(f'lead:{s["source"]}')[0].predicted_value==s['expectation']
    return checked(c,dict(start=start,end=d,checkpoint=s,reload=True))


def run_followups(args,r,p):
    from engine import db,simulation
    profile=args.profile
    if profile in ('lead','confront','checkpoint'):
        from engine import ecology
    if profile in ('lead','checkpoint'):
        from engine import belief
        from rumor_engine import Rumor
        from onesim.tom import note_perception
    if profile!='lead':
        from maxim.decisions.nac import NAc,Valence
    if profile in ('dispute-followup','checkpoint'):
        from aevum.character.decision import score_self_directed_action
    if profile=='confront':
        from engine import relationships
    previous=os.environ.get('CAERNESS_DB_PATH')
    try:
        if profile=='lead':
            source=args.database or r/'witness_revisit/remote.db'
            prior=args.prior_results or r/'witness_revisit/results.json'
            raw=prior.read_text();out={}
            for branch in ('accurate','misleading','none'):
                copy_database(source,p/(branch+'.db'))
                with closing(db.connect()) as c,c:
                    c.execute('begin immediate')
                    out[branch]=search_lead(c,branch,json.loads(raw)['remote']['memory'],simulation,ecology,belief,Rumor,note_perception)
        elif profile in ('confront','dispute-followup'):
            out={}
            for skill in (1,4):
                if profile=='confront':
                    fixture=args.database or r/'source_choice/199.db'
                    mem=args.memory or r/'source_choice/199.json'
                else:
                    prior=args.prior_dir or r/'confront'
                    fixture=prior/f'{skill}.db';mem=prior/f'{skill}.json'
                copy_database(fixture,p/f'{skill}.db')
                n=NAc();n.load(str(mem.resolve(strict=True)),apply_decay=False)
                with closing(db.connect()) as c,c:
                    c.execute('begin immediate')
                    if profile=='confront':
                        def worker(skill):
                            return json.loads(subprocess.check_output([sys.executable,str(args.worker.resolve()),'social',str(skill)]))
                        out[skill]=confront(c,skill,n,simulation,ecology,relationships,worker,Valence)
                        n.save(str(p/f'{skill}.json'),overwrite=True)
                    else:
                        out[skill]=dispute_followup(c,n,simulation,score_self_directed_action)
        else:
            from emergent_rpg.world.demo import build_demo_world
            from emergent_rpg.domain.models import Fact,FactInferenceRule
            from emergent_rpg.engine.mystery import MysteryGraph
            copy_database(args.database or r/'search_replan/False.db',p/'world.db')
            n=NAc();n.load(str((args.memory or r/'search_replan/False.json').resolve(strict=True)),apply_decay=False)
            memory=json.loads((args.prior_results or r/'deception/results.json').read_text())['90']['memory']
            with closing(db.connect()) as c,c:
                c.execute('begin immediate')
                start=unified_search(c,n,memory,simulation,ecology,belief,Rumor,note_perception,score_self_directed_action,
                    Valence,build_demo_world,Fact,FactInferenceRule,MysteryGraph,p/'memory.json')
            with closing(db.connect()) as c:
                out=reload_unified_search(c,start,simulation,NAc,p/'restored.json')
    finally:
        if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=previous
    (p/'results.json').write_text(json.dumps(out,indent=2))
    print(json.dumps(out,indent=2))


def informant_search_main():
    parser = argparse.ArgumentParser(description='Historical informant selection, learning and search replanning scenarios.')
    parser.add_argument('--profile', choices=['learning','choice','replan','lead','confront','dispute-followup','checkpoint'], default='choice')
    parser.add_argument('--source', type=Path, action='append', required=True)
    parser.add_argument('--fixtures', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--database',type=Path)
    parser.add_argument('--prior-results',type=Path)
    parser.add_argument('--memory',type=Path)
    parser.add_argument('--prior-dir',type=Path)
    parser.add_argument('--worker',type=Path,help='Trusted native social worker (historical social CLI)')
    args = parser.parse_args()
    if sys.flags.optimize:parser.error('Assertions must be enabled')
    if args.profile=='confront' and not (args.worker and args.worker.is_file()):parser.error('Existing --worker required')
    p = args.output.resolve()
    r = args.fixtures.resolve()
    p.mkdir(parents=True, exist_ok=False)
    sys.path[:0] = [str(x.resolve()) for x in args.source]
    if args.profile in ('lead','confront','dispute-followup','checkpoint'):return run_followups(args,r,p)
    from maxim.decisions.nac import NAc, Valence
    from aevum.character.decision import score_self_directed_action
    if args.profile != 'learning':
        from engine import db, simulation, ecology, belief
        from rumor_engine import Rumor
    if args.profile == 'learning':
        # Learn only from verified search outcomes, not from authoritative remote location.
        results=json.loads((r/'search_lead/results.json').read_text());out={}
        for branch in ['accurate','misleading','none']:
         n=NAc();trace=[]
         for count in range(1,6):
          if branch!='none':
           v=learn(n,99,results[branch]['found'],Valence)
          else:v=.5
          char=social_character(57,50,v)
          scores=social_tradeoff(score_self_directed_action,256,char,'ask_same','other_priority');trace.append(dict(count=count,value=v,scores=scores,choice=max(scores,key=scores.get)))
         if branch!='none':
          n.save(str(p/f'{branch}.json'),overwrite=True);m=NAc();m.load(str(p/f'{branch}.json'),apply_decay=False);assert m.get_links_for_event('lead:99')[0].predicted_value==v
         out[branch]=trace
    elif args.profile == 'choice':
        out={}
        for preferred in [198,199]:
         dest=p/f'{preferred}.db'
         copy_database(r/'search_replan/False.db', dest)
         with db.connect() as c:
          day=lambda:simulation.current_day(c)
          loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
          n=NAc();n.load(str(r/'search_replan/False.json'),apply_decay=False)
          # controlled prior experience, not newly executed historical searches
          for a in [198,199]:learn(n,a,a==preferred,Valence)
          scores,priors=local_informant_scores(c,score_self_directed_action,lambda:{'day':day(),'hour':10},142,(198,199),n,
              connection=57,action_name=lambda a:f'ask:{a}')
          assert set(scores)=={198,199}
          chosen=max(scores,key=scores.get);lead={198:5,199:51}[chosen]
          rumor,cid,state=publish_location_lead(c,belief,Rumor,chosen,142,lead,f'Sable is in location {lead}',claim_key=f'sable-location:{lead}');assert state['stance']=='accepts'
          ecology.start_travel(c,'actor',142,lead,metadata={'experiment':'source choice'})
          arrival=None;found=None;updated=None
          for _ in range(19):
           simulation.advance_connection(c,1)
           if arrival is None and loc(142)==lead:
            arrival=day();found=actor_present_at(c,645,lead);updated=learn(n,chosen,found,Valence)
          assert arrival is not None
          n.save(str(p/f'{preferred}.json'),overwrite=True);m=NAc();m.load(str(p/f'{preferred}.json'),apply_decay=False);assert m.get_links_for_event(f'lead:{chosen}')[0].predicted_value==updated
          result=dict(priors=priors,scores=scores,chosen=chosen,lead=lead,arrival=arrival,found=found,updated=updated,day=day(),belief=state,reload=True)
          result['event']=simulation.log_event(c,simulation.SimEvent(day(),'investigator_search','Selected informant',json.dumps(result),source_actor_id=142,visibility='private'));result['integrity']=c.execute('pragma integrity_check').fetchone()[0];result['fk']=len(c.execute('pragma foreign_key_check').fetchall());out[preferred]=result
    elif args.profile == 'replan':
        out={}
        for available in [False,True]:
         dest=p/f'{available}.db'
         copy_database(r/'deception/90.db', dest)
         with db.connect() as c:
          loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
          day=lambda:simulation.current_day(c)
          n=NAc();n.load(str(r/'deception/90.json'),apply_decay=False)
          def travel(lead):
           ecology.start_travel(c,'actor',142,lead,metadata={'experiment':'search replan'})
           arrival=advance_until_actor_location(c,simulation,142,lead,max_days=60)
           if arrival is None:raise RuntimeError('not arrived')
           return arrival
          arrival=travel(12);assert not actor_present_at(c,645,loc(142));v=learn(n,99,False,Valence)
          from types import SimpleNamespace
          adapter=SimpleNamespace(score_action=lambda ch,w,act:score_self_directed_action(ch,w,act)['score'])
          # Configured local urgency, not a learned preference; preserve the historical need envelope.
          plan=search_replan(adapter,c,142,social_character(57,50,v),lambda:{'day':day(),'hour':10},v,
              (198,) if available else (),return_target=51,ask_character=social_character(65,None,.5))
          scores={x['choice']:x['score'] for x in plan['candidates']};choice=plan['selected']['choice'];found=False;confidence=None
          if choice=='ask_local':
           rumor,cid,state=publish_location_lead(c,belief,Rumor,198,142,5,'Sable is in Mornlight Isles',claim_key='sable-location:5');confidence=state
           if state['stance']=='accepts':travel(5);found=actor_present_at(c,645,loc(142));learn(n,198,found,Valence)
          elif choice=='return':travel(51)
          n.save(str(p/f'{available}.json'),overwrite=True)
          result=dict(arrival=arrival,expectation=v,scores=scores,choice=choice,found=found,day=day(),location=loc(142),belief=confidence)
          result['event']=simulation.log_event(c,simulation.SimEvent(day(),'investigator_search','Replanned search',json.dumps(result),source_actor_id=142,visibility='private'));result['integrity']=c.execute('pragma integrity_check').fetchone()[0];result['fk']=len(c.execute('pragma foreign_key_check').fetchall());out[str(available)]=result
    (p/'results.json').write_text(json.dumps(out,indent=2))
    print(json.dumps(out,indent=2))

# Deception journey
def deception_journey_main():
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
    dispatch({
        'witness_inference': witness_inference_main,
        'informant_search': informant_search_main,
        'deception_journey': deception_journey_main,
    })
