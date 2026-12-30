"""Social verification scenarios."""
import sys
from pathlib import Path

# Permit isolated execution from outside the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.scenarios import dispatch, scenario_path, exploration_command
import argparse
from contextlib import closing
import json
import os
import random
import subprocess
from rpg_world.state import assert_database_integrity
from rpg_world.state import backup
from rpg_world.characters import social_character, social_tradeoff, observe_result
from tests.scenarios import historical_drama_recognition
from rpg_world.story import (manor_report_projection,manor_policy_snapshot,apply_manor_policy,
    apply_mediation_relationship_effects,present_joint_invitation)
from rpg_world.information import observe_testimony,carry_rumor
from rpg_world.runtime import perceived_state,selected_recipe_names
from rpg_world.environment import advance_travel_until_terminal,current_actor_location
from rpg_world.upstream import load_story_recognizer
from rpg_world.characters import historical_social_scores, observe_historical_social_response,apply_native_decision,resolved_social_outcomes,native_social_request
import sqlite3
from types import SimpleNamespace as N
from rpg_world.characters import apply_tracked_decision, tracked_social_outcomes, select_active_actors
from rpg_world.information import publish_rumor_claim
from tests.scenarios.economic_feedback import accept_caravan
from rpg_world.supply import eligible_caravan_contracts as eligible_contracts
import tempfile
from rpg_world.state import digest, sha
from rpg_world.characters import restore_memory, observe_memory_snapshot
from tests.scenarios import persist_fixture_memory

# Drama profiles
def worker_call(worker,source_root,mode,value):
    return json.loads(subprocess.check_output(exploration_command(worker,mode,str(value),
        '--source-root',str(source_root.resolve()))))


def manor_projection(headless,rent):
    w=headless(7,1379,3,fixed_rent=rent).w
    h,mood,report=manor_report_projection(w)
    return w,h,mood,report


def character_plan(mapping,route_available,BoundedPlanner,PerceivedState,new_person,goal):
    person=new_person('99')
    person['condition'].update(nourishment=35,rest=100)
    vals={'cash':16,'food':0,'raw':0,'position':'home','shop_stock':20,'household_food':0,'social_partners':[],'worker':False,'route:shop':{'from':'home','to':'bakery','metres':1000,'open':mapping['correct'] and route_available}}
    view=perceived_state(PerceivedState,'99',0,person,vals,[goal('99','nourishment','pressure',30,70)],
        source='fixture',budget=3,commitment={'due':32,'fulfilled':True})
    return selected_recipe_names(BoundedPlanner(),view)


def report_claim(c,belief,key,summary,report):
    claim=belief.ensure_claim(c,key,summary)
    observe_testimony(c,belief,claim,99,evidence_kind='observation',summary=str(report),reliability=.8)


def checked_result(c,result):
    result.update(integrity=c.execute('pragma integrity_check').fetchone()[0],
                  fk=len(c.execute('pragma foreign_key_check').fetchall()))
    if result['integrity']!='ok' or result['fk']:
        raise ValueError('database integrity failure')
    return result


def stack(c,label,manor_data,skill,simulation,relationships,belief,recognize,worker,plan):
    """Preserve the original deliberately independent skill and unrest fixture."""
    w,h,mood,report=manor_data
    day=simulation.current_day(c)
    def event(kind,data):
        return simulation.log_event(c,simulation.SimEvent(day,kind,kind,json.dumps(data,default=str),source_actor_id=99,visibility='private'))
    before=recognize(c)
    manor={'unrest':mood,'hungry':sum(x.hunger>.2 for x in h),'report':report,'events':len(w.events)}
    event('manor_projection',manor)
    spy=worker('spy',min(5,1+10*mood)); event('investigation_result',spy)
    if spy['rewards'].get('intel_gathered'):
        report_claim(c,belief,'manor-report:'+label,'Investigator obtained a manor report',report)
    m=worker('map',skill);event('map_created',m)
    steps=plan(m,True);event('character_plan',steps)
    social=worker('social',4 if spy['result']==1 else 1);eid=event('mediation',social)
    success=social['resolution'][0]=='full_success'
    relationships.record_relationship_effect(c,140,99,day,source_kind='mediation',source_id=eid,summary=social['resolution'][0],stance_delta=8 if success else -4,trust_delta=5 if success else -2)
    after=recognize(c);event('drama_recognition',after)
    return checked_result(c,dict(manor=manor,spy=spy,map=m,plan=steps,social=social,drama_before={k:len(v) for k,v in before.items()},drama_after={k:len(v) for k,v in after.items()}))


def causal(c,label,rent,headless,simulation,relationships,belief,ecology,recognize,worker,plan):
    """Only the reported grumbling triggers investigation and possible travel."""
    events=[]
    def event(kind,data,parent=None):
        day=simulation.current_day(c)
        eid=simulation.log_event(c,simulation.SimEvent(day,kind,kind,json.dumps({'parent':parent,'data':data},default=str),source_actor_id=99,visibility='private'))
        events.append({'id':eid,'kind':kind,'parent':parent,'data':data,'day':simulation.current_day(c)})
        return eid
    before=recognize(c)
    w,h,mood,report=manor_projection(headless,rent)
    eid=event('manor_report',{'unrest':mood,'report':report})
    if not any('grumbling' in x.lower() for x in report['lines']):
        event('no_investigation','report calm',eid);simulation.advance_connection(c,67)
    else:
        eid=event('investigation_order',{'reason':'reported grumbling'},eid)
        spy=worker('spy',2.5);simulation.advance_connection(c,7);eid=event('investigation_result',spy,eid)
        if spy['rewards'].get('intel_gathered'):
            report_claim(c,belief,'manor-investigation:'+label,'Investigator obtained manor report',report)
            m=worker('map',100);eid=event('map_created',m,eid)
            origin=current_actor_location(c,99)
            target=next((i for i, in c.execute('select id from locations where id!=? order by id',(origin,)) if ecology.find_route_path(c,origin,i)),None)
            steps=plan(m,target is not None);eid=event('character_plan',steps,eid)
            if steps and steps[0]=='travel' and target is not None:
                pid=ecology.start_travel(c,'actor',99,target);eid=event('travel_started',{'plan':pid,'origin':origin,'target':target},eid)
                status=advance_travel_until_terminal(c,simulation,pid,max_days=60)
                loc=current_actor_location(c,99)
                eid=event('travel_result',{'status':status,'location':loc},eid)
                if loc==target:
                    social=worker('social',4);eid=event('mediation',social,eid)
                    relationships.record_relationship_effect(c,140,99,simulation.current_day(c),source_kind='mediation',source_id=eid,summary=social['resolution'][0],stance_delta=8,trust_delta=5)
    after=recognize(c)
    event('drama_recognition',{k:{'before':len(before[k]),'after':len(after[k]),'new':[x for x in after[k] if x not in before[k]],'resolved':[x for x in before[k] if x not in after[k]]} for k in before},events[-1]['id'])
    return checked_result(c,dict(events=events))


def feedback(c,eng,n,memory_path,skill,simulation,lord_options,resolve_lord,Valence,worker,parent=195):
    """Historical mediation result, manor policy and subsequent learning."""
    w=eng.w;w.manor.fixed_rent=None
    def stats():return manor_policy_snapshot(w)
    events=[]
    def event(kind,data,parent):
        eid=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),kind,kind,json.dumps(dict(parent=parent,data=data)),source_actor_id=99,visibility='private'))
        events.append(dict(id=eid,kind=kind,data=data,parent=parent))
        return eid
    before=stats();social=worker('social',skill)
    success=social['resolution'][0]=='full_success';eid=event('followup_mediation',social,parent)
    opt=apply_manor_policy(w,lord_options,resolve_lord,'CONCEDE' if success else 'NO_ACTION')
    eid=event('manor_policy',dict(action=opt['action'],after=stats()),eid)
    link=observe_result(n,'manor_mediation','resolution',Valence.POSITIVE if success else Valence.NEGATIVE)
    n.save(str(memory_path),overwrite=True);eid=event('mediation_learning',dict(value=link.predicted_value),eid)
    eng.month();simulation.advance_connection(c,30);after=stats();event('manor_followup',after,eid)
    return checked_result(c,dict(before=before,after=after,events=events,day=simulation.current_day(c)))


def rivalry(c,n,simulation,relationships,recognize,worker,score):
    v=n.get_links_for_event('manor_mediation')[0].predicted_value
    day=simulation.current_day(c);before=recognize(c);pair=(437,486);assert pair in before
    scores=social_tradeoff(score,day,social_character(57,50,v));choice=max(scores,key=scores.get)
    social=None
    if choice=='mediate':
        social=worker('social',4)
        if social['resolution'][0]=='full_success':
            eid=simulation.log_event(c,simulation.SimEvent(day,'mediation','mediation',json.dumps(social),source_actor_id=99,visibility='private'))
            apply_mediation_relationship_effects(c,relationships,pair,day,eid,social['resolution'])
    after=recognize(c)
    return checked_result(c,dict(value=v,scores=scores,choice=choice,social=social,before=len(before),after=len(after),resolved=sorted(before-after),new=sorted(after-before)))


def political(c,label,prior,n,simulation,belief,Rumor,score):
    v=n.get_links_for_event('manor_mediation')[0].predicted_value
    day=simulation.current_day(c);events=[]
    def event(kind,data,parent):
        eid=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),kind,kind,json.dumps(dict(parent=parent,data=data)),source_actor_id=99,visibility='private'))
        events.append(dict(id=eid,kind=kind,data=data,parent=parent));return eid
    parent=prior['events'][-1]['id'];assert c.execute('select 1 from events where id=?',(parent,)).fetchone()
    ch=social_character(50,50,v);sweep=[]
    for need in range(40,71):
        ch['needs']['connection']=need
        ss=social_tradeoff(score,day,ch);sweep.append(dict(need=need,scores=ss,choice=max(ss,key=ss.get)))
    ch['needs']['connection']=50
    scores=social_tradeoff(score,day,ch);choice=max(scores,key=scores.get)
    eid=event('learned_followup_choice',dict(value=v,scores=scores,choice=choice),parent)
    policy=prior['events'][1]['data']['action'];random.seed(7)
    rumor=Rumor('The lord granted a rent concession' if policy=='CONCEDE' else 'The lord made no concession','99',(0,0),confidence_level=.9,rumor_id='policy:'+label)
    cid=belief.ensure_claim(c,'policy-report:'+label,rumor.content,authoritative_event_id=prior['events'][1]['id']);transmissions=[]
    for sender,recipient in [(99,140),(140,142),(142,143)]:
        simulation.advance_connection(c,1);rumor=carry_rumor(rumor,sender,recipient,1)
        e,b=observe_testimony(c,belief,cid,recipient,evidence_kind='testimony',summary=rumor.content,reliability=rumor.confidence_level);transmissions.append(dict(sender=sender,recipient=recipient,confidence=rumor.confidence_level,belief=str(b)))
        eid=event('policy_report_transmission',transmissions[-1],eid)
    return checked_result(c,dict(sweep=sweep,choice=choice,scores=scores,value=v,policy=policy,transmissions=transmissions,events=events,day=simulation.current_day(c)))


def cooperation(c,label,social,p,simulation,relationships,NAc,Valence,score):
    success=social['resolution'][0]=='full_success';day=simulation.current_day(c)
    eid=simulation.log_event(c,simulation.SimEvent(day,'mediation','adventurer dispute',json.dumps(social),source_actor_id=140,visibility='private'))
    decisions=[]
    for actor,partner in ((140,645),(645,140)):
        n=NAc();observe_result(n,f'cooperate:{partner}','settlement',Valence.POSITIVE if success else Valence.NEGATIVE)
        v=n.get_links_for_event(f'cooperate:{partner}')[0].predicted_value
        n.save(str(p/f'{label}-{actor}.json'),overwrite=True)
        if success:relationships.record_relationship_effect(c,actor,partner,day,source_kind='mediation',source_id=eid,summary='Full settlement',stance_delta=8,trust_delta=5)
        scores=social_tradeoff(score,day,social_character(57,50,v),action='cooperate')
        decisions.append(dict(actor=actor,value=v,scores=scores,choice=max(scores,key=scores.get)))
    simulation.advance_connection(c,7)
    return checked_result(c,dict(social=social,decisions=decisions,day=simulation.current_day(c)))


def invitation(c,family,p,memory_dir,simulation,opportunity,apply_player_response,NAc,Valence,score):
    day=simulation.current_day(c);n=NAc();n.load(str(memory_dir/'team-645.json'),apply_decay=False);v=n.get_links_for_event('cooperate:140')[0].predicted_value
    scores=social_tradeoff(score,day,social_character(57,family,v),action='accept',fallback='reject');choice=max(scores,key=scores.get)
    pid,iid=present_joint_invitation(c,opportunity,140,645,quantity=5,good='food',reward_share=.5,metadata={'experiment':'invitation'})
    response=apply_player_response(c,iid,645,choice,day);print(choice,response,flush=True)
    n=NAc();n.load(str(memory_dir/'team-140.json'),apply_decay=False)
    link=observe_result(n,'invite:645','response',Valence.POSITIVE if choice=='accept' else Valence.NEGATIVE)
    n.save(str(p/f'{family}.json'),overwrite=True)
    simulation.advance_connection(c,1)
    return checked_result(c,dict(family=family,scores=scores,choice=choice,response=str(response),proposal=dict(c.execute('select * from opportunity_proposals where id=?',(pid,)).fetchone()),interaction=dict(c.execute('select * from interactions where id=?',(iid,)).fetchone()),memory=link.predicted_value,day=simulation.current_day(c)))


def drama_profiles_main():
    parser=argparse.ArgumentParser(description='Historical manor drama, causal investigation and follow-up feedback scenarios.')
    parser.add_argument('--profile',choices=['stack','causal','feedback','rivalry','political','cooperation','invitation'],required=True)
    parser.add_argument('--source',type=Path,action='append',required=True,help='Trusted pinned engine import directory; repeat as needed')
    parser.add_argument('--database',type=Path,help='Trusted source database (except political, which uses branch databases)')
    parser.add_argument('--prior-directory',type=Path,help='Trusted political branch databases/results and memory files, or rivalry/invitation memory directory')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--worker-source-root',type=Path,help='Pinned upstream sources for the isolated exploration worker')
    parser.add_argument('--worker',type=Path,default=scenario_path('exploration_worker'))
    parser.add_argument('--recognizer',type=Path,help='Trusted Talktown drama.py')
    parser.add_argument('--memory',type=Path,help='Trusted campaign90/final-99.json for feedback')
    parser.add_argument('--parent-event',type=int,default=195)
    args=parser.parse_args()
    profile=args.profile
    if profile!='political' and args.database is None:parser.error('--database required')
    if profile in ('stack','causal','feedback','rivalry','cooperation') and args.worker_source_root is None:parser.error('--worker-source-root required')
    if profile=='feedback' and args.memory is None:parser.error('--memory required for feedback')
    if profile in ('stack','causal','rivalry') and args.recognizer is None:parser.error('--recognizer required')
    if profile in ('rivalry','political','invitation') and args.prior_directory is None:parser.error('--prior-directory required')
    p=args.output.resolve();p.mkdir(parents=True,exist_ok=False)
    prior=args.prior_directory.resolve() if args.prior_directory else None
    sys.path[:0]=[str(x.resolve()) for x in args.source]
    from engine import db,simulation
    worker=lambda mode,value:worker_call(args.worker,args.worker_source_root,mode,value)
    if profile in ('stack','causal','feedback'):
        from medsim.engine import headless
    if profile=='feedback':
        from medsim.actions import lord_options,resolve_lord
        from maxim.decisions.nac import NAc
        from maxim.decisions.causal_link import Valence
    if profile in ('stack','causal','rivalry'):
        from engine import relationships
        recognizer=load_story_recognizer(args.recognizer)
        recognize=lambda c:historical_drama_recognition(c,recognizer)
    if profile in ('stack','causal'):
        from engine import belief
        from popsim.planning import BoundedPlanner,PerceivedState
        from popsim.people import new_person,goal
        if profile=='causal':from engine import ecology
        plan=lambda m,route:character_plan(m,route,BoundedPlanner,PerceivedState,new_person,goal)
    if profile in ('rivalry','political','cooperation','invitation'):
        from maxim.decisions.nac import NAc
        from aevum.character.decision import score_self_directed_action
    if profile in ('cooperation','invitation'):
        from maxim.decisions.nac import Valence
    if profile=='cooperation':
        from engine import relationships
    if profile=='invitation':
        from engine import opportunity
        from engine.interactions import apply_player_response
    if profile=='political':
        from engine import belief
        from rumor_engine import Rumor
        previous_results=json.loads((prior/'results.json').read_text())
    results=[] if profile=='invitation' else {}
    previous=os.environ.get('CAERNESS_DB_PATH');rng=random.getstate()
    if profile in ('feedback','rivalry','political'):branches=(('experienced',4),('novice',1))
    elif profile=='cooperation':branches=(('full',4),('partial',1))
    elif profile=='invitation':branches=((20,20),(90,90))
    else:branches=(('low',.5),('high',2))
    try:
        for label,value in branches:
            if profile=='stack':manor_data=manor_projection(headless,value)
            dest=p/f'{label}.db';backup(prior/f'{label}.db' if profile=='political' else args.database,dest)
            os.environ['CAERNESS_DB_PATH']=str(dest)
            if profile=='feedback':
                eng=headless(7,1379,3,fixed_rent=2)
                n=NAc();n.load(str(args.memory.resolve()),apply_decay=False)
            elif profile in ('rivalry','political'):
                n=NAc();n.load(str(prior/f'{label}.json'),apply_decay=False)
            elif profile=='cooperation':
                social=worker('social',value)
            with closing(db.connect()) as c,c:
                if profile=='stack':
                    result=stack(c,label,manor_data,100 if label=='low' else 1,simulation,relationships,belief,recognize,worker,plan)
                elif profile=='causal':
                    result=causal(c,label,value,headless,simulation,relationships,belief,ecology,recognize,worker,plan)
                elif profile=='feedback':
                    result=feedback(c,eng,n,p/(label+'.json'),value,simulation,lord_options,resolve_lord,Valence,worker,args.parent_event)
                elif profile=='rivalry':
                    pairs=lambda c:{tuple(x) for x in historical_drama_recognition(c,recognizer,('_excavate_rivalries',))['_excavate_rivalries']}
                    result=rivalry(c,n,simulation,relationships,pairs,worker,score_self_directed_action)
                elif profile=='political':
                    result=political(c,label,previous_results[label],n,simulation,belief,Rumor,score_self_directed_action)
                elif profile=='cooperation':
                    result=cooperation(c,label,social,p,simulation,relationships,NAc,Valence,score_self_directed_action)
                else:
                    result=invitation(c,value,p,prior,simulation,opportunity,apply_player_response,NAc,Valence,score_self_directed_action)
            if profile=='invitation':results.append(result)
            else:results[label]=result
            print(label,result,flush=True)
    finally:
        random.setstate(rng)
        if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=previous
    (p/'results.json').write_text(json.dumps(results,indent=2))

# Social interaction
def social_interaction_main():
    import sys as _sys
    from pathlib import Path as _Path
    from rpg_world.characters import score_named_actions, observe_result
    from tests.scenarios import historical_drama_recognition
    from rpg_world.environment import actors_colocated
    from rpg_world.story import apply_mediation_relationship_effects
    from rpg_world.upstream import load_story_recognizer,run_worker
    from tests.scenarios import persist_fixture_memory
    from rpg_world.state import backup, sha
    from tests.scenarios import record_integration_receipt, persist_checkpoint_payload, verify_projection_registry, verify_checkpoint
    import sys, os, json, sqlite3, subprocess, hashlib
    from pathlib import Path
    from types import SimpleNamespace as N
    import argparse
    parser = argparse.ArgumentParser(description='Historical migration regression candidate; use trusted pinned sources and fixtures')
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixture', type=Path, required=True)
    parser.add_argument('--restore', type=Path)
    parser.add_argument('--profile', choices=['cross', 'social'], default='cross')
    a = parser.parse_args()
    r = a.source_root.resolve(strict=True)
    p = a.output.resolve()
    p.mkdir(parents=True, exist_ok=False)
    sys.path[:0] = [str(r / 'retest/src' / x) for x in ['Caerness-master', 'Maxim-main/src', 'Aevum-main/src']]
    from engine import db, simulation, relationships
    from maxim.decisions.nac import NAc, Valence
    from aevum.character.decision import score_self_directed_action
    recognizer=load_story_recognizer(r/'retest/src/talktown-master/drama.py')

    def recognize(c):
        result=historical_drama_recognition(c,recognizer,methods=('_excavate_rivalries',))
        return {tuple(pair) for pair in result['_excavate_rivalries']}

    fixture = a.fixture.resolve(strict=True)
    profile = a.profile
    restore = a.restore.resolve(strict=True) if a.restore else None
    if profile == 'cross' and restore is None:
        parser.error('cross requires --restore')
    results = []
    for skill in [1, 4]:
        dest = p / f'{skill}.db'
        dest.unlink(missing_ok=True)
        backup(fixture, dest)
        os.environ['CAERNESS_DB_PATH'] = str(dest)
        with db.connect() as c:
            c.execute('begin immediate')
            d, s, blob = verify_checkpoint(c, simulation.current_day(c))
            h = sha(blob)
            loc = lambda a: c.execute('select current_location_id from actors where id=?', (a,)).fetchone()[0]
            before = recognize(c)
            pairs = [x for x in sorted(before) if actors_colocated(c,x[0],x[1])]
            assert pairs
            pair = pairs[0]
            a, b = pair
            char = {'needs': {'connection': 65, 'family_responsibility': 50}, 'traits': {'rule_obedience': 0}, 'activity_preferences': {'socialize': 50, 'family_duty': 50}, 'recent_actions': []}
            acts = [{'name': 'resolve', 'action_type': 'socialize', 'satisfies': {'connection': 40}}, {'name': 'family', 'action_type': 'family_duty', 'satisfies': {'family_responsibility': 40}}]
            scores = score_named_actions(score_self_directed_action, char, lambda: {'day': d, 'hour': 10}, acts)
            assert max(scores, key=scores.get) == 'resolve'
            from tests.scenarios.movement import exploration_probe
            social = exploration_probe(r/'retest/src','social',str(skill))
            success = social['resolution'][0] == 'full_success'
            eid = simulation.log_event(c, simulation.SimEvent(d, 'rivalry_resolution', 'rivalry_resolution', json.dumps(social), source_actor_id=a, visibility='private'))
            record_integration_receipt(c,f'rivalry:{a}:{b}:{d}',d,'rivalry_resolution')
            apply_mediation_relationship_effects(c,relationships,pair,d,eid,social['resolution'])
            after = recognize(c)
            n = NAc()
            if profile == 'cross':
                old = c.execute('select memory from integration_actor_memory where actor_id=?', (a,)).fetchone()
                mp = p / f'{skill}.json'
                mp.write_bytes(old[0]) if old else None
                n.load(str(mp), apply_decay=False) if old else None
                v = observe_result(n,f'rivalry:{b}','resolution',Valence.POSITIVE if success else Valence.NEGATIVE).predicted_value
                n.save(str(p / f'{skill}.json'), overwrite=True)
                mem = (p / f'{skill}.json').read_bytes()
                c.execute('create table if not exists integration_actor_memory(actor_id integer primary key references actors(id), memory blob, sha256 text)')
                assert a != 142
                persist_fixture_memory(c,a,mem,mode='replace')
                result = dict(skill=skill, day=d, pair=pair, location=loc(a), scores=scores, social=social, before=len(before), after=len(after), resolved=sorted(before - after), expectation=v)
                s['current_projection']['political'] = {'rivalries': sorted(after), 'last_encounter': result}
            else:
                v = observe_result(n,f'rivalry:{b}','resolution',Valence.POSITIVE if success else Valence.NEGATIVE).predicted_value
                n.save(str(p / f'{skill}.json'), overwrite=True)
                mem = (p / f'{skill}.json').read_bytes()
                c.execute('create table if not exists integration_actor_memory(actor_id integer primary key references actors(id), memory blob, sha256 text)')
                assert a != 142
                persist_fixture_memory(c,a,mem,mode='insert')
                result = dict(skill=skill, day=d, pair=pair, location=loc(a), scores=scores, social=social, before=len(before), after=len(after), resolved=sorted(before - after), expectation=v)
                s['social'] = result
            persist_checkpoint_payload(c,s,checkpoint_id=1)
            c.commit()
        with db.connect() as c:
            assert c.execute('pragma integrity_check').fetchone()[0] == 'ok'
            assert not c.execute('pragma foreign_key_check').fetchall()
            m, h2 = c.execute('select memory,sha256 from integration_actor_memory where actor_id=?', (a,)).fetchone()
            assert sha(m) == h2
            assert c.execute('select sha256 from integration_checkpoint').fetchone()[0] == h
            assert recognize(c) == after
            result['reload'] = True
            if profile == 'cross':
                result['economic_restore'] = json.loads(subprocess.check_output([sys.executable, str(restore), str(dest)]))
                verify_projection_registry(c,s)
        results.append(result)
        print(json.dumps(result), flush=True)
    (p / 'results.json').write_text(json.dumps(results, indent=2))

# Social learning loop
def social_learning_loop_main():
 parser=argparse.ArgumentParser(description='Historical global and recipient-specific social learning scenarios.')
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

# Scale npcs
FIXED_ACTORS=(99,140,142,146,139,141,143,144,145,147)
TERMINAL="('accepted','rejected','declined','refused')"


def select_actor_ids(c,expand):
    return select_active_actors(c,FIXED_ACTORS,additional=90) if expand else list(FIXED_ACTORS)


def decision_options(c,api,actor):
    return native_social_request(c,api.mg,api.health,actor)


def apply_tracked(c,api,actor,rid,key,rationale,tracked):
    return apply_tracked_decision(c,api.mg,actor,rid,key,rationale,tracked)


def resolved(c,seen,tracked,*,recipient_column=False):
    return tracked_social_outcomes(c,seen,tracked,recipient_column=recipient_column)


def integrity(c,fk_key):
    r=dict(integrity=c.execute('pragma integrity_check').fetchone()[0],**{fk_key:len(c.execute('pragma foreign_key_check').fetchall())})
    if r['integrity']!='ok' or r[fk_key]:raise ValueError('database integrity failure')
    return r


def scaling(c,api,p,ids,cycles,branch):
    mem={i:api.NAc() for i in ids};seen=set();tracked={};out=[]
    api.mg.set_model_config(c,packet_dir=str(p/branch))
    for i in range(cycles):
        for actor in (ids if cycles==8 else random.Random(123+i).sample(ids,len(ids))):
            n=mem[actor]
            # Retain the historical global memory lookup, despite no use in scoring.
            links=n.get_links_for_event('socialize');v=links[0].predicted_value if links else .5
            rid,opts,h=decision_options(c,api,actor)
            scored,choice=historical_social_scores(api.score_self_directed_action,lambda:{'day':api.simulation.current_day(c),'hour':10},opts,h,n,recipient=True,learned=branch=='recipient',include_expectation=True)
            result=apply_tracked(c,api,actor,rid,choice['key'],'Aevum score with native utility tie break',tracked)
            out.append(dict(branch=branch,cycle=i,actor=actor,choice=choice,result=result))
        api.simulation.advance_connection(c,7)
        for x,actor,target in resolved(c,seen,tracked,recipient_column=True):
            observe_historical_social_response(mem[actor],api.Valence,x['status'],target)
            out.append(dict(branch=branch,cycle=i,actor=actor,outcome=dict(x)))
        print(branch,i,len(tracked),len(seen),flush=True)
    out.append(dict(branch=branch,**integrity(c,'foreign_keys')))
    for actor,n in mem.items():n.save(str(p/f'{branch}-{actor}.json'))
    return out


def campaign(c,api,p,q,*,days=90):
    ids=select_actor_ids(c,True);mem={i:api.NAc() for i in ids};minds={i:{} for i in ids}
    tracked={};seen=set();events=[];daily=[];pending=None;rumors={};decisions=delivered=0
    api.mg.set_model_config(c,packet_dir=str(p/'packets'));start=api.simulation.current_day(c)
    for tick in range(days):
        day=api.simulation.current_day(c);random.seed(123+tick)
        if tick in (14,49):q.shock('site_output',.4,25,'crop loss '+str(tick),'farms')
        q.step()
        if pending:
            cid,cost,qty,reward=pending
            if str(q.contract(cid).status)!='accepted':
                events.append([tick,'expired',cid]);pending=None
            elif q.player()['goods'].get('food',0)>=qty:
                q.deliver(cid);delivered+=qty;events.append([tick,'delivery',cid,qty,reward-cost])
                mem[99].observe('action','expedition','result',cid,api.Valence.POSITIVE if reward>cost else api.Valence.NEGATIVE,1.)
                pending=None
        if pending is None:
            for ct,_ in eligible_contracts(q):
                pending=accept_caravan(q,ct);events.append([tick,'contract',ct.id])
                rumors[99]=api.Rumor('Guild requests food shipment '+ct.id,'99',(0,0),confidence_level=.9,rumor_id=ct.id)
                break
        if tick%7==0:
            for actor in random.Random(123+tick).sample(ids,len(ids)):
                rid,opts,h=decision_options(c,api,actor)
                _,choice=historical_social_scores(api.score_self_directed_action,lambda:{'day':day,'hour':10},opts,h,mem[actor],recipient=True,learned=True,include_expectation=False,lexical_ties=True,allow_empty=True)
                if choice is None:continue
                apply_tracked(c,api,actor,rid,choice['key'],'Aevum with learned recipient preference',tracked);decisions+=1
        api.simulation.advance_connection(c,1)
        for x,actor,target in resolved(c,seen,tracked):
            observe_historical_social_response(mem[actor],api.Valence,x['status'],target)
            events.append([tick,'social',actor,target,x['status']])
            if x['status']=='accepted' and target in minds:
                api.note_perception(minds[actor],str(target),str(target),'interaction','Interaction','neutral','seen',0,day)
                if actor in rumors and target not in rumors:
                    ru=carry_rumor(rumors[actor],actor,target,1,mutation_chance=.2);rumors[target]=ru
                    publish_rumor_claim(c,api.belief,ru,'campaign:rumor:'+str(ru.rumor_id)+':'+str(target),target,evidence_kind='report')
                    events.append([tick,'rumor',actor,target,ru.content])

        daily.append({'day':tick+1,'hungry':q.summary()['hungry_npcs'],'delivered':delivered,'decisions':decisions,'resolved':len(seen),'rumor_holders':len(rumors)})
        if tick%15==14:print(daily[-1],flush=True)
        if tick==44:
            q.save(p/'mid.quest');hash0=q.summary()['state_hash'];q=api.Simulation.load(p/'mid.quest')
            assert q.summary()['state_hash']==hash0
            for i,n in mem.items():
                file=p/f'mid-{i}.json';n.save(str(file),overwrite=True);mem[i]=api.NAc();mem[i].load(str(file),apply_decay=False)
    q.save(p/'final.quest')
    result=dict(start=start,end=api.simulation.current_day(c),decisions=decisions,actors=len(ids),events=events,daily=daily,
                **integrity(c,'fk'),pending=pending,quest_summary=q.summary())
    return result,mem


def load_api(profile):
    from engine import db,simulation,health,model_gateway as mg
    from maxim.decisions.nac import NAc
    from maxim.decisions.causal_link import Valence
    from aevum.character.decision import score_self_directed_action
    if profile=='campaign':
        from engine import belief
        from questless import Simulation
        from rumor_engine import Rumor
        from onesim.tom import note_perception
    return N(**locals())


def scale_npcs_main():
    parser=argparse.ArgumentParser(description='Historical NPC scaling and autonomous social/economic campaign profiles.')
    parser.add_argument('--profile',choices=['scaling','campaign'],default='scaling')
    parser.add_argument('--cycles',type=int,choices=(3,8,12),help='8: historical ten-NPC fixed-order experiment; 3/12: scaling experiments')
    parser.add_argument('--experiment-root',type=Path)
    parser.add_argument('--maxim-src',type=Path)
    parser.add_argument('--aevum-src',type=Path)
    parser.add_argument('--source',type=Path,action='append',help='Trusted campaign import directories; repeat for each engine')
    parser.add_argument('--database',type=Path)
    parser.add_argument('--scenario',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args()
    if a.profile=='campaign':
        if not(a.source and a.database and a.scenario):parser.error('campaign requires --source, --database and --scenario')
        source=a.database;paths=a.source
    else:
        if not(a.cycles and a.experiment_root and a.maxim_src and a.aevum_src):parser.error('scaling requires --cycles, --experiment-root, --maxim-src and --aevum-src')
        source=a.experiment_root/'native_chain/injury.db';paths=[a.experiment_root/'newtests/Caerness-master',a.maxim_src,a.aevum_src]
    p=a.output.resolve();p.mkdir(parents=True,exist_ok=False)
    sys.path[:0]=[str(x.resolve()) for x in paths]
    api=load_api(a.profile)
    previous=os.environ.get('CAERNESS_DB_PATH');rng=random.getstate()
    try:
        if a.profile=='campaign':
            q=api.Simulation.from_scenario(a.scenario.resolve())
            dest=p/'campaign.db';backup(source,dest);os.environ['CAERNESS_DB_PATH']=str(dest)
            with closing(api.db.connect()) as c,c:out,mem=campaign(c,api,p,q)
            for i,n in mem.items():n.save(str(p/f'final-{i}.json'),overwrite=True)
        else:
            if a.cycles!=8:
                with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)) as c:ids=select_actor_ids(c,True)
            else:ids=list(FIXED_ACTORS)
            out=[]
            for branch in ('recipient','neutral'):
                dest=p/(branch+'.db');backup(source,dest);os.environ['CAERNESS_DB_PATH']=str(dest)
                with closing(api.db.connect()) as c,c:out.extend(scaling(c,api,p,ids,a.cycles,branch))
        (p/'results.json').write_text(json.dumps(out,indent=2,default=str) if a.profile=='campaign' else json.dumps(out,indent=2))
    finally:
        random.setstate(rng)
        if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=previous

# Outcome learning
def learn(c,receipt,profile,NAc,Valence):
    row=c.execute('select day,result from integration_receipts where event_key=?',(receipt,)).fetchone()
    expected={'exploration':'exploration','purchase':'purchase'}[profile]
    if not row or row[1]!=expected:
        raise ValueError('unsupported or uncommitted outcome')
    payload=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
    if profile=='exploration':
        x=payload['access_roundtrip']; tick=x['tick_after']
        assert receipt==f"access-roundtrip:{x['tick_before']}" and tick//48==row[0] and x['path'] and x['return_path']
        actor=x['actor']; key=f"exploration:site:{x['site']}"; outcome='roundtrip_completed'
    else:
        x=payload['scarcity_purchase']; tick=x['tick']; print('source',x)
        if receipt!=f'scarcity-purchase:{tick-1}': raise ValueError('unmapped receipt')
        key='procurement:food'; outcome='purchase_completed'
    if c.execute('select 1 from integration_learning where receipt=?',(receipt,)).fetchone(): return False
    if profile=='purchase':
        actor=c.execute('select owner_actor_id from civilian_enterprises where id=113').fetchone()[0]
    old=c.execute('select memory,sha256 from integration_actor_memory where actor_id=?',(actor,)).fetchone()
    if profile=='purchase' and old is None: raise ValueError('missing purchase memory')
    with tempfile.TemporaryDirectory() as tmp:
        m=Path(tmp)/'memory.json'; n=restore_memory(NAc,old,m)
        clock=tick*1800 if profile=='exploration' else json.loads(old[0])['saved_at']
        if old and profile=='exploration': clock=max(clock,json.loads(old[0])['saved_at'])
        v=observe_memory_snapshot(n,m,clock,event_type='tool',signature=key,outcome=outcome,
                                  valence=Valence.POSITIVE,delay=0.).predicted_value
        blob=m.read_bytes()
        if profile=='exploration':
            z=NAc(); z.load(str(m),apply_decay=False); assert z.get_links_for_event(key)[0].predicted_value==v
    h=persist_fixture_memory(c,actor,blob,mode='upsert' if profile=='exploration' else 'update')
    c.execute('insert into integration_learning values(?,?,?,?,?)',(receipt,actor,tick,v,h)); return True


def run(profile,source,dest,restore,NAc,Valence):
    backup(source,dest)
    with closing(sqlite3.connect(dest)) as c, c:
        if profile=='purchase':
            c.execute('create table integration_learning(receipt text primary key references integration_receipts(event_key),actor integer references actors(id),source_tick integer,expectation real,memory_hash text)'); c.commit()
            key='scarcity-purchase:15034'
        else:
            c.execute('pragma foreign_keys=on'); key='access-roundtrip:15042'
        before=digest(c); c.execute('begin immediate'); assert learn(c,key,profile,NAc,Valence); trial=digest(c); c.rollback(); assert digest(c)==before
        c.execute('begin immediate'); assert learn(c,key,profile,NAc,Valence); assert digest(c)==trial; c.commit()
        after=digest(c); assert not learn(c,key,profile,NAc,Valence); assert digest(c)==after
        if profile=='exploration':
            try: learn(c,'missing',profile,NAc,Valence)
            except ValueError: pass
            else: raise AssertionError('accepted missing receipt')
            assert digest(c)==after; print('clock',c.execute('select * from integration_clock').fetchall())
        print('learning',c.execute('select * from integration_learning').fetchall()); assert_database_integrity(c)
    subprocess.run([sys.executable,str(restore),str(dest)],check=True)

def outcome_learning_main():
    p=argparse.ArgumentParser(description='Receipt-gated historical exploration and purchase learning profiles.'); p.add_argument('profile',choices=['exploration','purchase']); p.add_argument('source',type=Path); p.add_argument('destination',type=Path); p.add_argument('--maxim-src',required=True,type=Path); p.add_argument('--restore',required=True,type=Path); a=p.parse_args()
    sys.path.insert(0,str(a.maxim_src)); from maxim.decisions.nac import NAc,Valence
    run(a.profile,a.source,a.destination,a.restore,NAc,Valence)

if __name__ == "__main__":
    dispatch({
        'drama_profiles': drama_profiles_main,
        'social_interaction': social_interaction_main,
        'social_learning_loop': social_learning_loop_main,
        'scale_npcs': scale_npcs_main,
        'outcome_learning': outcome_learning_main,
    })
