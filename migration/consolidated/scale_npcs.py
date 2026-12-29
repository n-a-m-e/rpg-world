"""Historical NPC scaling and autonomous social/economic campaign profiles."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import random
import sqlite3
import sys
from types import SimpleNamespace as N

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from rpg_world.state import backup
from rpg_world.characters import historical_social_scores,observe_historical_social_response,native_social_request,apply_tracked_decision,tracked_social_outcomes,select_active_actors
from rpg_world.information import carry_rumor,publish_rumor_claim
from migration.consolidated.economic_feedback import accept_caravan
from rpg_world.supply import eligible_caravan_contracts as eligible_contracts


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


def main():
    parser=argparse.ArgumentParser(description=__doc__)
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


if __name__=='__main__':
    main()
