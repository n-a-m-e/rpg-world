"""Knowledge verification scenarios."""
import sys
from pathlib import Path

# Permit isolated execution from outside the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.scenarios import dispatch, scenario_command, scenario_path, exploration_command
import argparse, ast, json, random, re, sqlite3, subprocess
from contextlib import closing
from datetime import datetime,timedelta
from types import SimpleNamespace as N
from unittest.mock import patch
from rpg_world.state import sha, digest, backup
from rpg_world.upstream import load_cartography_api as load_api,seeded_cartography
from rpg_world.environment import actors_colocated,current_actor_location
from rpg_world.information import carry_rumor,publish_rumor_claim
from rpg_world.state import historical_aevum_snapshot
from rpg_world.environment import visible_path_objects
from rpg_world.information import objective_actions,infer_map_verification
import sys as _sys
from pathlib import Path as _Path
from rpg_world.characters import weighted_expectation,report_preference_scores,native_decision_options,apply_native_decision,resolved_social_outcomes
from rpg_world.information import observe_testimony
import os

# Cartography
def create_map(ns,actor,room,x,y,skill,key):
 return seeded_cartography(ns,actor,room,x,y,skill,key,restore_rng=False)

def derive_received(c,actor,ns):
 out=[]
 for report,raw in c.execute('select id,payload from integration_map_reports where recipient=? order by id',(actor,)):
  d=json.loads(raw);b=c.execute('select stance,confidence from actor_beliefs where actor_id=? and claim_id=?',(actor,d['claim'])).fetchone()
  if not b or b[0]!='accepts':continue
  match=re.fullmatch(r'.+ reports room ([\d:]+) at local coordinates (\[\d+, \d+\])',d['content']);assert match
  room=match[1];xy=json.loads(match[2]);key=sha(f'{actor}:{report}:100')[:8];m=create_map(ns,actor,room,*xy,100,key)
  payload=dict(room=room,recorded=[m.gx,m.gy],confidence=b[1],direct_observation=False,claim=d['claim'],source_report=report,skill=100)
  out.append((m.id,actor,report,json.dumps(payload,sort_keys=True)))
 return out
def apply_received(c,ns):
 rows=derive_received(c,645,ns)
 for row in rows:c.execute('insert or ignore into integration_received_maps values(?,?,?,?)',row)
 return rows

def derive_interior(c,actor,ns,skill=100):
 rows=c.execute('select distinct k.room_id,k.receipt,k.tick,k.layout_hash,r.geometry,r.site_id from integration_object_knowledge k join integration_rooms r on r.room_id=k.room_id where k.actor_id=? order by k.room_id',(actor,)).fetchall();out=[]
 for rid,receipt,tick,h,g,site in rows:
  assert sha(c.execute('select notes from locations where id=?',(site,)).fetchone()[0])==h
  g=json.loads(g);key=sha(f'{actor}:{rid}:{receipt}:{skill}')[:8];m=create_map(ns,actor,rid,g['x'],g['y'],skill,key)
  payload=json.dumps(dict(id=m.id,room=rid,site=site,recorded=[m.gx,m.gy],skill=skill,value=m.value),sort_keys=True);out.append((m.id,actor,rid,receipt,tick,h,payload))
 return out
def apply_interior(c,ns):
 rows=derive_interior(c,142,ns);assert len(rows)==2;assert not derive_interior(c,645,ns);assert not derive_interior(c,140,ns)
 for row in rows:c.execute('insert or ignore into integration_interior_maps values(?,?,?,?,?,?,?)',row)
 assert c.execute('select * from integration_interior_maps order by room_id').fetchall()==rows
 return rows

def apply_reports(c,belief,Rumor,sender=142,recipient=645):
 """Transmit only maps actually held by the co-located historical sender."""
 day,tick=c.execute('select day,tick from integration_clock').fetchone()
 assert sender!=recipient and actors_colocated(c,sender,recipient)
 location=current_actor_location(c,sender)
 out=[]
 for mid,payload in c.execute('select id,payload from integration_interior_maps where actor=? order by id',(sender,)).fetchall():
  key=sha(f'{mid}:{sender}:{recipient}')[:32]
  old=c.execute('select payload from integration_map_reports where id=?',(key,)).fetchone()
  if old:
   out.append(json.loads(old[0]));continue
  m=json.loads(payload)
  content=f'Aven reports room {m["room"]} at local coordinates {m["recorded"]}'
  rumor=Rumor(content,str(sender),tuple(m['recorded']),rumor_id=mid,confidence_level=.9,
              timestamp_created=datetime(2000,1,1)+timedelta(minutes=tick*30))
  with patch('uuid.uuid4',return_value=key):
   received=carry_rumor(rumor,sender,recipient,None)
  cid,eid,observed=publish_rumor_claim(c,belief,received,'map-report:'+mid,recipient,evidence_kind='testimony',source_actor=sender,statement=content)
  stance=observed.as_dict()
  result=dict(id=key,map=mid,sender=sender,recipient=recipient,day=day,tick=tick,location=location,
              content=received.content,confidence=received.confidence_level,heard_by=sorted(received.heard_by),
              depth=received.spread_count,claim=cid,belief=stance,direct_observation=False)
  c.execute('insert into integration_map_reports values(?,?,?,?,?)',(key,mid,sender,recipient,json.dumps(result,sort_keys=True)))
  out.append(result)
 return out


def run_reports(f,belief,Rumor):
 with closing(sqlite3.connect(f)) as c,c:
  c.row_factory=sqlite3.Row
  c.execute('pragma foreign_keys=on')
  c.execute('create table integration_map_reports(id text primary key,map_id text references integration_interior_maps(id),sender integer references actors(id),recipient integer references actors(id),payload text)')
  c.commit();before=digest(c)
  c.execute('begin immediate');apply_reports(c,belief,Rumor);c.rollback();assert digest(c)==before
  print('rollback exact')
  c.execute('begin immediate');result=apply_reports(c,belief,Rumor);assert len(result)==2;c.commit()
  after=digest(c);assert apply_reports(c,belief,Rumor)==result and digest(c)==after
  assert not apply_reports(c,belief,Rumor,645,140)
  assert c.execute('select count(*) from integration_object_knowledge where actor_id=645').fetchone()[0]==0
  assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
  print(json.dumps(result,indent=2));print('duplicate, knowledge isolation, integrity passed')
  return result


def run_received(f,ns):
 with closing(sqlite3.connect(f)) as c, c:
  c.execute('pragma foreign_keys=on');c.execute('create table integration_received_maps(id text primary key,actor integer references actors(id),report text references integration_map_reports(id),payload text,unique(actor,report))');c.commit();before=digest(c);c.execute('begin immediate');rows=apply_received(c,ns);assert len(rows)==2;c.rollback();assert digest(c)==before;print('rollback exact');c.execute('begin immediate');assert apply_received(c,ns)==rows;c.commit();after=digest(c);assert apply_received(c,ns)==rows and digest(c)==after;assert not derive_received(c,140,ns);assert c.execute('select count(*) from integration_object_knowledge where actor_id=645').fetchone()[0]==0
  c.commit();c.execute('begin immediate');c.execute("update actor_beliefs set stance='rejects' where actor_id=645 and claim_id=908");assert len(derive_received(c,645,ns))==1;c.rollback();assert digest(c)==after;print('rejected belief excluded from new derivation')
  c.execute('begin immediate');rid,raw=c.execute('select id,payload from integration_map_reports order by id limit 1').fetchone();d=json.loads(raw);d['content']=re.sub(r'\[\d+, \d+\]','[99, 98]',d['content']);c.execute('update integration_map_reports set payload=? where id=?',(json.dumps(d),rid));assert any(json.loads(x[3])['recorded']==[99,98] for x in derive_received(c,645,ns));c.rollback();assert digest(c)==after;print('counterfactual inaccurate report copied without truth lookup');assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok';print(rows);print('integrity passed')

def run_interior(f,ns):
 with closing(sqlite3.connect(f)) as c, c:
  c.execute('pragma foreign_keys=on');c.execute('create table integration_interior_maps(id text primary key,actor integer references actors(id),room_id text references integration_rooms(room_id),receipt text references integration_receipts(event_key),tick integer,layout_hash text,payload text)');c.commit();before=digest(c);c.execute('begin immediate');print('trial',apply_interior(c,ns));c.rollback();assert digest(c)==before;print('rollback exact');c.execute('begin immediate');print('commit',apply_interior(c,ns));c.commit();after=digest(c);apply_interior(c,ns);assert digest(c)==after;print('duplicate no-op');print('low skill control',derive_interior(c,142,ns,1));assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok';print('integrity passed')

def cartography_main():
 p=argparse.ArgumentParser(description='Historical firsthand and received cartography; trusted Adventure sources only.')
 p.add_argument('profile',choices=['received','interior','reports'])
 p.add_argument('--database',type=Path,required=True)
 p.add_argument('--adventure-source',type=Path)
 p.add_argument('--caerness-source',type=Path)
 p.add_argument('--rumor-source',type=Path)
 p.add_argument('--restore-worker',type=Path,required=True)
 p.add_argument('--output',type=Path,required=True)
 p.add_argument('--verify',action='store_true')
 a=p.parse_args()
 if sys.flags.optimize:p.error('Assertions must be enabled')
 if a.profile=='reports':
  if not all((a.caerness_source,a.rumor_source)):p.error('reports requires --caerness-source and --rumor-source')
  sys.path[:0]=[str(x.resolve(strict=True)) for x in (a.caerness_source,a.rumor_source)]
  from engine import belief
  from rumor_engine import Rumor
  f=a.output/'world.db'
  if a.verify:
   with closing(sqlite3.connect(f)) as c,c:
    c.execute('begin immediate');before=digest(c);assert len(apply_reports(c,belief,Rumor))==2;assert digest(c)==before
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
   print('fresh process duplicate unchanged');return
  a.output.mkdir(parents=True,exist_ok=False);backup(a.database,f)
  run_reports(f,belief,Rumor)
  subprocess.run([*scenario_command('cartography'),*sys.argv[1:],'--verify'],check=True)
  subprocess.run([sys.executable,str(a.restore_worker),str(f)],check=True)
  return
 if a.adventure_source is None:p.error('--adventure-source required')
 ns=load_api(a.adventure_source.resolve()); f=a.output/'world.db'
 apply=apply_received if a.profile=='received' else apply_interior
 if a.verify:
  with closing(sqlite3.connect(f)) as c:
   before=digest(c); rows=apply(c); assert len(rows)==2 and digest(c)==before
  return
 a.output.mkdir(parents=True,exist_ok=False); backup(a.database,f)
 (run_received if a.profile=='received' else run_interior)(f,ns)
 subprocess.run([*scenario_command('cartography'),*sys.argv[1:],'--verify'],check=True)
 subprocess.run([sys.executable,str(a.restore_worker),str(f)],check=True)

# Objective knowledge
def derive_knowledge(c,split):
 s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])['access_roundtrip'];a=s['actor'];t=s['tick_before'];key=f'access-roundtrip:{t}';d,kind=c.execute('select day,result from integration_receipts where event_key=?',(key,)).fetchone();assert kind=='exploration';raw=c.execute('select notes from locations where id=?',(s['site'],)).fetchone()[0];h=sha(raw);rooms=c.execute('select room_id,geometry,layout_hash from integration_rooms where site_id=?',(s['site'],)).fetchall();assert all(q[2]==h for q in rooms);objects=c.execute('select object_id,room_id,kind,layout_hash from integration_objects where site_id=? order by object_id',(s['site'],)).fetchall();assert all(q[3]==h for q in objects);locs={q[0]:q[1] for q in objects}
 visible=visible_path_objects(split,{rid:json.loads(g) for rid,g,_ in rooms},locs,s['path']+s['return_path'])
 visited=set(visible['rooms']);seen=set(visible['objects'])
 return [(a,oid,key,d,s['tick_after'],rid,k,h) for oid,rid,k,_ in objects if oid in seen],visited,len(objects)
def apply_knowledge(c,split):
 rows,visited,total=derive_knowledge(c,split)
 for row in rows:c.execute('insert or ignore into integration_object_knowledge values(?,?,?,?,?,?,?,?)',row)
 assert c.execute('select * from integration_object_knowledge order by object_id').fetchall()==rows
 return len(rows),sorted(visited),total

def derive_decision(c,score_self_directed_action):
 day,tick=c.execute('select day,tick from integration_clock').fetchone();actor,_,_,ch,h=historical_aevum_snapshot(c,day,expected_tick=tick)
 objectives=[{**json.loads(payload),'map':mid,'actor':actor} for mid,payload in c.execute('select map_id,payload from integration_map_objectives where actor=? order by map_id',(actor,))]
 actions=objective_actions(c,actor,objectives,name=lambda o:o['map'],preserve_order=True)
 scores={a['name']:score_self_directed_action(ch,{'day':day,'hour':tick%48/2},a) for a in actions};selected=max(scores,key=lambda k:scores[k]['score']);return dict(actor=actor,day=day,tick=tick,snapshot_hash=h,scores=scores,selected=selected)
def apply_decision(c,score_self_directed_action):
 x=derive_decision(c,score_self_directed_action);b=json.dumps(x,sort_keys=True);c.execute('insert or ignore into integration_objective_decisions values(?,?,?)',(x['actor'],x['tick'],b));assert c.execute('select payload from integration_objective_decisions where actor=? and tick=?',(x['actor'],x['tick'])).fetchone()[0]==b;return x

def derive_map_objectives(c,api):
    """Accepted secondhand maps generate pending verification, not direct facts."""
    day,tick=c.execute('select day,tick from integration_clock').fetchone()
    out=[]
    for mid,actor,raw in c.execute('select id,actor,payload from integration_received_maps order by id'):
        d=json.loads(raw)
        b=c.execute('select stance,confidence from actor_beliefs where actor_id=? and claim_id=?',(actor,d['claim'])).fetchone()
        if not b or b[0]!='accepts':continue
        if c.execute('select count(*) from integration_object_knowledge where actor_id=?',(actor,)).fetchone()[0]:
            raise ValueError('direct knowledge requires room-specific reconciliation')
        assert infer_map_verification(api,f'Received map {mid}: {d["recorded"]}',tick)
        out.append((mid,actor,json.dumps(dict(day=day,tick=tick,room=d['room'],coordinates=d['recorded'],
                                              claim=d['claim'],status='pending',confidence=b[1]),sort_keys=True)))
    return out


def apply_map_objectives(c,api):
    rows=derive_map_objectives(c,api)
    for row in rows:c.execute('insert or ignore into integration_map_objectives values(?,?,?)',row)
    return rows


SCHEMAS={
 'knowledge':'create table integration_object_knowledge(actor_id integer references actors(id),object_id text references integration_objects(object_id),receipt text references integration_receipts(event_key),day integer,tick integer,room_id text references integration_rooms(room_id),kind text,layout_hash text,primary key(actor_id,object_id,receipt))',
 'objectives':'create table integration_map_objectives(map_id text primary key references integration_received_maps(id),actor integer references actors(id),payload text not null)',
 'decision':'create table integration_objective_decisions(actor integer references actors(id),tick integer,payload text not null,primary key(actor,tick))'}

def run(profile,source,dest,dependency,verify=False):
    apply={'knowledge':apply_knowledge,'decision':apply_decision,'objectives':apply_map_objectives}[profile]
    if not verify: backup(source,dest)
    with closing(sqlite3.connect(dest)) as c,c:
        c.execute('pragma foreign_keys=on')
        if verify:
            before=digest(c); rows=apply(c,dependency); assert digest(c)==before
            if profile=='objectives':assert len(rows)==2
            return
        c.execute(SCHEMAS[profile]); c.commit()
        before=digest(c); c.execute('begin immediate'); trial=apply(c,dependency); c.rollback(); assert digest(c)==before
        if profile=='objectives':assert len(trial)==2
        c.execute('begin immediate'); assert apply(c,dependency)==trial; c.commit()
        after=digest(c); assert apply(c,dependency)==trial and digest(c)==after; c.commit()
        if profile=='knowledge':
            assert not c.execute('select * from integration_object_knowledge where actor_id!=142').fetchall()
            print(c.execute('select kind,count(*) from integration_object_knowledge group by kind').fetchall())
        elif profile=='objectives':
            c.execute('begin immediate');c.execute("update actor_beliefs set stance='rejects' where actor_id=645 and claim_id=908")
            try:assert len(derive_map_objectives(c,dependency))==1
            finally:c.rollback()
            assert digest(c)==after
        else:
            c.execute('begin immediate'); c.execute("update actor_beliefs set stance='rejects' where actor_id=645 and claim_id in (908,909)")
            assert len(derive_decision(c,dependency)['scores'])==3; c.rollback(); assert digest(c)==after
        assert not c.execute('pragma foreign_key_check').fetchall(); assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
        print(trial)

def objective_knowledge_main():
    p=argparse.ArgumentParser(description='Historical object perception and belief-gated objective decisions.'); p.add_argument('profile',choices=SCHEMAS); p.add_argument('source',type=Path); p.add_argument('destination',type=Path); p.add_argument('--engine-src',required=True,type=Path); p.add_argument('--restore',required=True,type=Path); p.add_argument('--verify',action='store_true'); a=p.parse_args()
    if sys.flags.optimize:p.error('Assertions must be enabled')
    sys.path.insert(0,str(a.engine_src))
    if a.profile=='knowledge':
        from onesim.perception import split as dependency
    elif a.profile=='objectives':
        from emergent_rpg.world.demo import build_demo_world
        from emergent_rpg.domain.models import Fact,FactInferenceRule
        from emergent_rpg.engine.mystery import MysteryGraph
        dependency=N(build_demo_world=build_demo_world,Fact=Fact,FactInferenceRule=FactInferenceRule,MysteryGraph=MysteryGraph)
    else:
        from aevum.character.decision import score_self_directed_action as dependency
    run(a.profile,a.source,a.destination,dependency,a.verify)
    if not a.verify:
        subprocess.run([*scenario_command('objective_knowledge'),a.profile,str(a.source),str(a.destination),'--engine-src',str(a.engine_src),'--restore',str(a.restore),'--verify'],check=True)
        subprocess.run([sys.executable,str(a.restore),str(a.destination)],check=True)

# Rumor feedback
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


def rumor_feedback_main():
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

if __name__ == "__main__":
    dispatch({
        'cartography': cartography_main,
        'objective_knowledge': objective_knowledge_main,
        'rumor_feedback': rumor_feedback_main,
    })
