"""Historical manor drama, causal investigation and follow-up feedback scenarios."""
import argparse
from contextlib import closing
import json
import os
import random
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from rpg_world.state import backup
from rpg_world.characters import historical_drama_recognition,social_character,social_tradeoff,observe_result
from rpg_world.story import (manor_report_projection,manor_policy_snapshot,apply_manor_policy,
    apply_mediation_relationship_effects,present_joint_invitation)
from rpg_world.information import observe_testimony,carry_rumor
from rpg_world.runtime import perceived_state,selected_recipe_names
from rpg_world.environment import advance_travel_until_terminal,current_actor_location
from rpg_world.upstream import load_story_recognizer


def worker_call(worker,source_root,mode,value):
    return json.loads(subprocess.check_output([
        sys.executable,str(worker.resolve()),mode,str(value),
        '--source-root',str(source_root.resolve())]))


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


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=['stack','causal','feedback','rivalry','political','cooperation','invitation'],required=True)
    parser.add_argument('--source',type=Path,action='append',required=True,help='Trusted pinned engine import directory; repeat as needed')
    parser.add_argument('--database',type=Path,help='Trusted source database (except political, which uses branch databases)')
    parser.add_argument('--prior-directory',type=Path,help='Trusted political branch databases/results and memory files, or rivalry/invitation memory directory')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--worker-source-root',type=Path,help='Pinned upstream sources for the isolated exploration worker')
    parser.add_argument('--worker',type=Path,default=Path(__file__).with_name('exploration_worker.py'))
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
        recognizer=load_story_recognizer(args.recognizer,legacy=True)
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


if __name__=='__main__':
    main()
