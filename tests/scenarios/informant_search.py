"""Historical informant selection, learning and search replanning scenarios."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from rpg_world.characters import (observe_historical_search as learn,social_character,social_tradeoff,
    social_option_scores,local_informant_scores,observe_result)
from rpg_world.information import publish_location_lead,observed_injury_inference,observe_testimony,search_replan
from rpg_world.environment import (current_actor_location as location,actor_present_at,
    start_report_guided_travel,advance_until_actor_location,note_local_actor)
from rpg_world.state import backup, sha, verify_checkpoint
from contextlib import closing
import argparse
import subprocess
import json
import os
import sqlite3
import sys
from pathlib import Path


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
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


if __name__ == '__main__':
    main()
