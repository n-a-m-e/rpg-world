"""Expedition verification scenarios."""
import sys
from pathlib import Path

# Permit isolated execution from outside the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.scenarios import dispatch, scenario_command, preserve_database_path
import argparse
from collections import Counter
import json
import os
import sqlite3
import subprocess
from contextlib import closing
from types import SimpleNamespace as N
from rpg_world.state import assert_database_integrity, exploration_time
from rpg_world.state import backup, digest, sha
from tests.scenarios import verify_checkpoint, persist_checkpoint_payload, record_integration_receipt
from rpg_world.characters import roll_in_state,loom_state as role_state
from rpg_world.environment import expedition_role_checks
from rpg_world.information import loom_verification_preview,observe_testimony

# Loom checks
def role_checks(actors,evaluate_action,make_context):
    roles={'navigation':{140:8,645:0},'guard':{140:0,645:8}}
    return expedition_role_checks(N(evaluate_action=evaluate_action,make_context=make_context),
                                  actors,roles,15,5,full_context=True)['checks']


def expedition(c,actors,memory_dir,p,simulation,NAc,Valence,evaluate_action,make_context):
    checks=role_checks(actors,evaluate_action,make_context)
    success=all(x['degree']=='success' for x in checks.values())
    mem={}
    if len(actors)==2:
        for actor,partner in [(140,645),(645,140)]:
            n=NAc();n.load(str(memory_dir/f'full-{actor}.json'),apply_decay=False)
            link=n.observe(event_type='tool',event_signature=f'cooperate:{partner}',outcome_type='result',
                outcome_signature='expedition',outcome_valence=Valence.POSITIVE if success else Valence.NEGATIVE,delta_seconds=1.)
            mem[actor]=link.predicted_value
            n.save(str(p/f'team-{actor}.json'),overwrite=True)
    simulation.advance_connection(c,7)
    integrity(c)
    return dict(checks=checks,success=success,memory=mem,day=simulation.current_day(c),
                integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))


def skill_sweep(evaluate_action,make_context,trials=2000):
    state=role_state([140,645])
    def check(actor,bonus,seed):
        return roll_in_state(state,actor,bonus,15,seed,evaluate_action,make_context)['degree']=='success'
    counts=Counter();patterns=Counter()
    for i in range(trials):
        a,b=2*i,2*i+1
        # Short-circuit and common random numbers are part of the historical probe.
        team=check(140,8,a) and check(645,8,b)
        nav=check(140,8,a) and check(140,0,b)
        guard=check(645,0,a) and check(645,8,b)
        for k,v in [('team',team),('navigator',nav),('guard',guard)]:counts[k]+=v
        patterns[str((team,nav,guard))]+=1
    return dict(trials=trials,success=dict(counts),patterns=dict(patterns))


def run_expedition(a,evaluate_action,make_context):
    sys.path[:0]=[str(x.resolve(strict=True)) for x in (a.caerness_source,a.maxim_source)]
    from engine import db,simulation
    from maxim.decisions.nac import NAc,Valence
    p=a.output.resolve();p.mkdir(parents=True,exist_ok=False)
    out={}
    with preserve_database_path():
        for name,actors in [('team',[140,645]),('navigator',[140]),('guard',[645])]:
            f=p/(name+'.db');backup(a.database,f)
            os.environ['CAERNESS_DB_PATH']=str(f)
            with closing(db.connect()) as c,c:
                c.execute('begin immediate')
                out[name]=expedition(c,actors,a.prior_directory,p,simulation,NAc,Valence,evaluate_action,make_context)
    (p/'results.json').write_text(json.dumps(out,indent=2))
    print(json.dumps(out,indent=2))


def resolve(c, actor, key, bonus, dc, evaluate_action, make_context):
    day,tick=exploration_time(c)
    return loom_verification_preview(c,actor,key,bonus,dc,day=day,tick=tick,
                                    api=N(evaluate_action=evaluate_action,make_context=make_context))


def historical_check(evaluate_action, make_context):
    state=role_state([142])
    return roll_in_state(state,142,8,15,5,evaluate_action,make_context)


def identity_review(c, report, depth, simulation, belief, evaluate_action, make_context):
    day,s,blob=verify_checkpoint(c,simulation.current_day(c))
    def loc(actor): return c.execute('select current_location_id from actors where id=?',(actor,)).fetchone()[0]
    assert loc(142)==loc(645)==s['location']
    confidence=report['reports'][depth-1]['identity_confidence']
    v=historical_check(evaluate_action,make_context)
    accepted=None
    if confidence>0 and v['degree']=='success':
        cid=belief.ensure_claim(c,'injury:645:140:responsibility','Teren caused Sable’s injury')
        e,observed=observe_testimony(c,belief,cid,142,evidence_kind='testimony',summary='Transmitted witness allegation; identity confidence only',reliability=confidence,source_actor=99)
        accepted=observed.as_dict()
    result=dict(day=day,depth=depth,confidence=confidence,check=v['degree'],roll=v['roll'],belief=accepted,location=loc(142),cause_proven=False)
    result['event']=simulation.log_event(c,simulation.SimEvent(day,'identity_review','Identity review',json.dumps(result),source_actor_id=142,visibility='private'))
    s['identity_review']=result
    record_integration_receipt(c,f'identity_review:{day}',day,'identity_review')
    persist_checkpoint_payload(c,s,checkpoint_id=1)
    return result,s,sha(blob)


def evidence_profile(a,evaluate_action,make_context):
    if not (a.caerness_source and a.report_worker and a.report_source):
        raise ValueError('evidence requires --caerness-source, --report-worker and --report-source')
    sys.path.insert(0,str(a.caerness_source.resolve()))
    from engine import db,simulation,belief
    report=json.loads(subprocess.check_output([sys.executable,str(a.report_worker.resolve())],env={**os.environ,'PYTHONPATH':str(a.report_source.resolve())}))
    a.output.mkdir(parents=True,exist_ok=False)
    results=[]
    with preserve_database_path():
        for depth in (1,4):
            f=a.output/f'{depth}.db'; backup(a.database,f)
            os.environ['CAERNESS_DB_PATH']=str(f.resolve())
            with closing(db.connect()) as c,c:
                c.execute('begin immediate')
                result,s,h=identity_review(c,report,depth,simulation,belief,evaluate_action,make_context)
                integrity(c)
            with closing(db.connect()) as c:
                integrity(c)
                assert json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])==s
                assert c.execute('select sha256 from integration_checkpoint').fetchone()[0]==h
            result['reload']=True; results.append(result)
    (a.output/'results.json').write_text(json.dumps(results,indent=2)); print(json.dumps(results,indent=2))


def integrity(c):
    assert_database_integrity(c)


def verify(c, resolve):
    rows=[json.loads(x[0]) for x in c.execute('select payload from integration_loom_checks order by key')]
    assert rows
    for x in rows:
        q=x['request']; assert resolve(c,q['actor'],q['key'],q['bonus'],q['dc'])==x
    integrity(c)
    return rows


def apply(c, resolve):
    day,tick=exploration_time(c)
    actor,raw=c.execute('select actor,payload from integration_objective_decisions where tick=?',(tick,)).fetchone()
    mid=json.loads(raw)['selected']
    o=json.loads(c.execute('select payload from integration_map_objectives where map_id=? and actor=?',(mid,actor)).fetchone()[0])
    assert o['status']=='pending'
    assert c.execute('select stance from actor_beliefs where actor_id=? and claim_id=?',(actor,o['claim'])).fetchone()==('accepts',)
    key=f'verification:{actor}:{mid}:{tick}'
    x=resolve(c,actor,key,3,12)
    x.update(objective=mid,claim=o['claim'],coordinates=o['coordinates'],effect='preview only')
    b=json.dumps(x,sort_keys=True)
    c.execute('insert or ignore into integration_loom_checks values(?,?)',(key,b))
    assert c.execute('select payload from integration_loom_checks where key=?',(key,)).fetchone()[0]==b
    return x


def social_preview_actor(c,recognizer):
    """Choose a currently eligible mediation actor from native relationships."""
    from rpg_world.story import relationship_projection, social_interaction_candidates
    _,tick=exploration_time(c)
    candidates=social_interaction_candidates(c,relationship_projection(c,recognizer),tick)
    actor=next((x['actor'] for x in candidates if x['kind']=='mediation'),None)
    if actor is None:raise ValueError('No current local mediation candidate')
    return actor


def loom_checks_main():
    p=argparse.ArgumentParser(description='Historical Loom preview and objective verification profiles.')
    p.add_argument('--profile',choices=['service','verification','evidence','expedition','skill-sweep'],required=True)
    p.add_argument('--loom-source',type=Path,required=True)
    p.add_argument('--recognizer',type=Path,help='Pinned Talktown recognizer for social previews')
    p.add_argument('--database',type=Path)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--restore-worker',type=Path)
    for name in ('caerness-source','report-worker','report-source'): p.add_argument('--'+name,type=Path)
    p.add_argument('--verify',action='store_true')
    p.add_argument('--maxim-source',type=Path)
    p.add_argument('--prior-directory',type=Path)
    a=p.parse_args()
    if sys.flags.optimize:p.error('Assertions must be enabled')
    if a.profile!='skill-sweep' and a.database is None:p.error('--database required')
    if a.profile=='service' and not a.recognizer:p.error('--recognizer required for service')
    if a.profile in ('expedition','skill-sweep') and a.verify:p.error('--verify unsupported for profile')
    if a.profile=='expedition' and not all((a.caerness_source,a.maxim_source,a.prior_directory)):p.error('expedition requires --caerness-source, --maxim-source and --prior-directory')
    sys.path.insert(0,str(a.loom_source.resolve()))
    from loom_engine.ruleset_ast import evaluate_action,make_context
    if a.profile=='expedition':return run_expedition(a,evaluate_action,make_context)
    if a.profile=='skill-sweep':
        a.output.mkdir(parents=True,exist_ok=False)
        out=skill_sweep(evaluate_action,make_context)
        (a.output/'results.json').write_text(json.dumps(out,indent=2))
        print(json.dumps(out,indent=2));return
    if a.profile=='evidence':
        if a.verify: p.error('--verify is not supported for evidence')
        return evidence_profile(a,evaluate_action,make_context)
    if not a.restore_worker: p.error('--restore-worker required')
    def run(c,*args): return resolve(c,*args,evaluate_action,make_context)
    f=a.output/'world.db'
    if a.verify:
        with closing(sqlite3.connect(f.resolve().as_uri()+'?mode='+('ro' if a.profile=='service' else 'rw'),uri=True)) as c:
            if a.profile=='service': print('fresh process',len(verify(c,run)))
            else:
                h=digest(c); print(apply(c,run)); assert digest(c)==h
        return
    a.output.mkdir(parents=True,exist_ok=False)
    backup(a.database,f)
    with closing(sqlite3.connect(f)) as c, c:
        if a.profile=='service':
            c.execute('create table integration_loom_checks(key text primary key,payload text not null)')
            from rpg_world.upstream import load_story_recognizer
            actor=social_preview_actor(c,load_story_recognizer(a.recognizer.resolve(strict=True))); rows=[]
            for key,actor,bonus,dc in [('social-preview',actor,4,15),('exploration-preview',142,3,12),('experiment-preview',645,2,10)]:
                x=run(c,actor,key,bonus,dc); c.execute('insert into integration_loom_checks values(?,?)',(key,json.dumps(x))); rows.append(x)
            assert verify(c,run); c.commit()
        else:
            c.execute('pragma foreign_keys=on'); h=digest(c); c.execute('begin immediate'); x=apply(c,run); c.rollback(); assert digest(c)==h
            c.execute('begin immediate'); assert apply(c,run)==x; c.commit(); h=digest(c); assert apply(c,run)==x and digest(c)==h; c.commit(); integrity(c)
            print(json.dumps(x,indent=2)); print('rollback, replay, duplicate, integrity passed')
    subprocess.run([*scenario_command('loom_checks'),*sys.argv[1:],'--verify'],check=True)
    subprocess.run([sys.executable,str(a.restore_worker),str(f)],check=True)
    if a.profile=='service':
        (a.output/'results.json').write_text(json.dumps(rows,indent=2)); print(json.dumps(rows,indent=2))

# Party value sweep
def party_value_sweep_main():
    import sys,json
    from pathlib import Path
    from rpg_world.characters import score_named_actions,expedition_action_values
    import argparse
    parser=argparse.ArgumentParser(description='Party value sweep using solo fallback')
    parser.add_argument('--skill-results', type=Path, required=True)
    parser.add_argument('--memory-dir', type=Path, required=True)
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args=parser.parse_args()
    r=args.source_root;sys.path[:0]=[str(r/'Maxim-main/src'),str(r/'Aevum-main/src')]
    from maxim.decisions.nac import NAc
    from aevum.character.decision import score_self_directed_action
    s=json.loads(args.skill_results.read_text()); probs={k:v/s['trials'] for k,v in s['success'].items()};out=[]
    for actor,partner,solo in [(140,645,'navigator'),(645,140,'guard')]:
     n=NAc();n.load(str(args.memory_dir/f'team-{actor}.json'),apply_decay=False);links=n.get_links_for_event(f'cooperate:{partner}');v=sum(x.predicted_value for x in links)/len(links)
     for reliability in [v,0.9,1.0]:
      for reward in [100,300,600]:
       for cost in [0,10,30]:
        # Reliability interpreted as probability companion participates; otherwise solo fallback.
        values=expedition_action_values(probs[solo],probs['team'],reliability,reward,cost)
        ev_s,ev_t=values['solo_ev'],values['team_ev']
        char={'needs':{'hunger':60,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':50,'family_duty':50},'recent_actions':[]}
        acts=values['actions']
        scores=score_named_actions(score_self_directed_action, char, lambda: {'day':138,'hour':10}, acts);out.append(dict(actor=actor,memory=v,reliability=reliability,reward=reward,cost=cost,solo_ev=ev_s,team_ev=ev_t,scores=scores,choice=max(scores,key=scores.get)))
    args.output.write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))

if __name__ == "__main__":
    dispatch({
        'loom_checks': loom_checks_main,
        'party_value_sweep': party_value_sweep_main,
    })
