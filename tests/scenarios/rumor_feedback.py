import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from rpg_world.state import backup
from rpg_world.characters import weighted_expectation,report_preference_scores,native_decision_options,apply_native_decision,resolved_social_outcomes
from rpg_world.information import carry_rumor,observe_testimony
import sys,os,json,sqlite3,random
from pathlib import Path
import argparse
def rumor_scores(c,simulation,options,value,score_action):
    """Shared initial/feedback scoring; selection policy remains profile-specific."""
    char={'needs':{'connection':57,'fatigue':30},'traits':{'rule_obedience':0},'activity_preferences':{'rest':50},'recent_actions':[]}
    return report_preference_scores(score_action,lambda:{'day':simulation.current_day(c),'hour':10},options,value,character=char)


def initial_rumor_action(c,simulation,mg,n,score_action):
    """One native decision using the original mediator memory and neutral alternatives."""
    v=n.get_links_for_event('mediator:99')[0].predicted_value
    rid,opts=native_decision_options(c,mg,140)
    scores=rumor_scores(c,simulation,opts,lambda t:v if t==99 else .5,score_action)
    # Unlike feedback, equal scores and utilities keep the first option.
    choice=max(scores,key=lambda x:(x['score'],x['utility']))
    seen={x[0] for x in c.execute('select id from interactions')}
    day=simulation.current_day(c)
    result=apply_native_decision(c,mg,rid,choice['key'],'Aevum score using saved report memory')
    simulation.advance_connection(c,7)
    interactions=[dict(x) for x in c.execute('select id,proposer_actor_id,recipient_actor_id,status from interactions where proposer_actor_id=140') if x['id'] not in seen]
    out=dict(value=v,scores=scores,choice=choice,result=result,interactions=interactions,day_start=day,day_end=simulation.current_day(c),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
    if out['integrity']!='ok' or out['fk']: raise ValueError('database integrity failure')
    return out


def run_action(p,root,db,simulation,mg,NAc,score_action):
    prior=root/'rumor_branch'
    out={}
    previous=os.environ.get('CAERNESS_DB_PATH')
    try:
        for branch in ('correction','no_correction'):
            dest=p/(branch+'.db'); backup(prior/(branch+'.db'),dest)
            os.environ['CAERNESS_DB_PATH']=str(dest)
            with db.connect() as c:
                mg.set_model_config(c,packet_dir=str(p/branch))
                n=NAc(); n.load(str(prior/(branch+'-140.json')),apply_decay=False)
                out[branch]=initial_rumor_action(c,simulation,mg,n,score_action)
            print(branch,out[branch],flush=True)
    finally:
        if previous is None: os.environ.pop('CAERNESS_DB_PATH',None)
        else: os.environ['CAERNESS_DB_PATH']=previous
    (p/'results.json').write_text(json.dumps(out,indent=2))


def contradiction(c,belief,cid,kind,source,rel,summary):
    """Record corrective evidence and return actor 140's resulting belief."""
    _,observed=observe_testimony(c,belief,cid,140,evidence_kind=kind,summary=summary,polarity='contradicts',reliability=rel,source_actor=source)
    return observed.as_dict()


def initial_rumor_branch(c,label,p,simulation,belief,relationships,Rumor,NAc,Valence):
    day=simulation.current_day(c)
    cid=belief.ensure_claim(c,'test:mediation-failed','The mediation between 437 and 486 failed')
    rumor=Rumor('The mediation failed','437',(0,0),confidence_level=.9)
    states={}; memories={}; events=[]
    for sender,recipient in [(437,140),(140,142),(142,143)]:
        rumor=carry_rumor(rumor,sender,recipient,1)
        e,observed=observe_testimony(c,belief,cid,recipient,evidence_kind='testimony',summary=rumor.content,reliability=rumor.confidence_level,source_actor=sender)
        states[recipient]=[observed.as_dict()]
    if label=='correction':
        states[140].append(contradiction(c,belief,cid,'observation',99,1,'Actual encounter succeeded'))
        states[140].append(contradiction(c,belief,cid,'testimony',486,.95,'Independent participant confirms success'))
    for actor,history in states.items():
        stance=history[-1]['stance']; n=NAc()
        if stance!='uncertain':
            n.observe(event_type='social',event_signature='mediator:99',outcome_type='report',outcome_signature='mediation',outcome_valence=Valence.NEGATIVE if stance=='accepts' else Valence.POSITIVE,delta_seconds=1.)
            memories[actor]=n.get_links_for_event('mediator:99')[0].predicted_value
        n.save(str(p/f'{label}-{actor}.json'),overwrite=True)
        before=relationships.relationship_view(c,actor,99)
        eid=simulation.log_event(c,simulation.SimEvent(day,'report_response','report_response',json.dumps(history),source_actor_id=actor,visibility='private'))
        delta={'accepts':-4,'rejects':4,'uncertain':0}[stance]
        relationships.record_relationship_effect(c,actor,99,day,source_kind='report_response',source_id=eid,summary=stance,trust_delta=delta)
        events.append(dict(actor=actor,before=before,after=relationships.relationship_view(c,actor,99)))
    out=dict(states=states,memories=memories,relationships=events,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
    if out['integrity']!='ok' or out['fk']: raise ValueError('database integrity failure')
    return out


def run_branch(p,root,db,simulation,belief,relationships,Rumor,NAc,Valence):
    out={}; previous=os.environ.get('CAERNESS_DB_PATH'); rng=random.getstate()
    try:
        for label in ('correction','no_correction'):
            dest=p/(label+'.db'); backup(root/'retest'/'experienced.db',dest)
            os.environ['CAERNESS_DB_PATH']=str(dest); random.seed(7)
            with db.connect() as c:
                out[label]=initial_rumor_branch(c,label,p,simulation,belief,relationships,Rumor,NAc,Valence)
    finally:
        random.setstate(rng)
        if previous is None: os.environ.pop('CAERNESS_DB_PATH',None)
        else: os.environ['CAERNESS_DB_PATH']=previous
    (p/'results.json').write_text(json.dumps(out,indent=2))
    print(json.dumps(out))


def main():
    parser=argparse.ArgumentParser(description="Replay rumor transmission, initial action, feedback or delayed correction scenarios")
    parser.add_argument('--profile',choices=['branch','action','feedback','delayed'],default='delayed')
    parser.add_argument('--fixtures',type=Path,required=True,help='Historical fixture root (underscore directory names)')
    parser.add_argument('--sources',type=Path,required=True,help='Pinned upstream source root')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--rumor-source',type=Path,help='Trusted pinned Age of Scribes import directory for branch')
    a=parser.parse_args()
    if a.profile=='branch' and a.rumor_source is None: parser.error('--rumor-source required for branch')
    p=a.output.resolve(); root=a.fixtures.resolve(); r=a.sources.resolve()
    delayed=a.profile=='delayed'
    p.mkdir(parents=True,exist_ok=False)
    sys.path[:0]=[str(r/'Caerness-master'),str(r/'Maxim-main/src'),str(r/'Aevum-main/src')]
    from engine import db,simulation
    from maxim.decisions.nac import NAc
    if a.profile=='branch':
     sys.path.insert(0,str(a.rumor_source.resolve()))
     from engine import belief,relationships
     from rumor_engine import Rumor
     from maxim.decisions.nac import Valence
     run_branch(p,root,db,simulation,belief,relationships,Rumor,NAc,Valence)
     return
    from engine import model_gateway as mg
    from aevum.character.decision import score_self_directed_action
    if a.profile=='action':
     run_action(p,root,db,simulation,mg,NAc,score_self_directed_action)
     return
    from engine import belief,relationships
    from maxim.decisions.nac import Valence
    out={}
    for branch in (['delayed','control'] if delayed else ['correction','no_correction']):
     dest=p/(branch+'.db')
     source=root/'rumor_feedback'/'no_correction.db' if delayed else root/'rumor_action'/(branch+'.db')
     backup(source, dest)
     os.environ['CAERNESS_DB_PATH']=str(dest)
     n=NAc();n.load(str(root/'rumor_feedback'/'no_correction-memory.json' if delayed else root/'rumor_branch'/f'{branch}-140.json'),apply_decay=False)
     def value(target):
      signature='mediator:99' if target==99 else f'partner:{target}'
      if delayed:return weighted_expectation(n,signature)
      links=n.get_links_for_event(signature)
      return links[0].predicted_value if links else .5
     seen={x[0] for h in json.loads((root/'rumor_feedback/results.json').read_text())['no_correction']['history'] for x in h['learned']} if delayed else set(); history=[]; correction=[]
     with db.connect() as c:
      mg.set_model_config(c,packet_dir=str(p/branch))
      if branch=='delayed':
       cid=belief.ensure_claim(c,'test:mediation-failed','The mediation between 437 and 486 failed')
       for kind,source,rel in [('observation',99,1),('testimony',486,.95)]:
        correction.append(contradiction(c,belief,cid,kind,source,rel,'Delayed confirmation of successful mediation'))
       if correction[-1]['stance']=='rejects':
        n.observe('social','mediator:99','report','mediation',Valence.POSITIVE,1.)
        eid=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),'delayed_correction','delayed_correction',json.dumps(correction),source_actor_id=140,visibility='private'))
        relationships.record_relationship_effect(c,140,99,simulation.current_day(c),source_kind='report_response',source_id=eid,summary='Delayed correction',trust_delta=8)
      for cycle in range(4 if delayed else 6):
       learned=[]
       for x in c.execute('select id,recipient_actor_id,status from interactions where proposer_actor_id=140'):
        i,t,s=x
        if i in seen or s not in ('accepted','rejected','declined','refused'):continue
        seen.add(i);before=value(t);n.observe('social','mediator:99' if t==99 else f'partner:{t}','result','response',Valence.POSITIVE if s=='accepted' else Valence.NEGATIVE,1.);learned.append([i,t,s,before,value(t)])
       rid,opts=native_decision_options(c,mg,140)
       scores=[(o['score'],o['utility'],o['key']) for o in rumor_scores(c,simulation,opts,value,score_self_directed_action)]
       choice=max(scores);result=apply_native_decision(c,mg,rid,choice[2],'Learn from resolved interactions');history.append(dict(day=simulation.current_day(c),learned=learned,choice=choice,result=result));simulation.advance_connection(c,7)
      out[branch]=dict(correction=correction,values={t:value(t) for t in [99,142,645]},seen=sorted(seen),history=history,interactions=[dict(x) for x in c.execute('select id,recipient_actor_id,status from interactions where proposer_actor_id=140')],day=simulation.current_day(c),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
      if not delayed:
       for key in ('correction','values','seen'):out[branch].pop(key)
      n.save(str(p/f'{branch}-memory.json'),overwrite=True)
      print(branch,json.dumps(out[branch]),flush=True)
    (p/'results.json').write_text(json.dumps(out,indent=2))

if __name__=="__main__":
    main()
