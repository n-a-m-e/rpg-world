"""Historical object perception and belief-gated objective decisions."""
import argparse,json,sqlite3,sys,subprocess
from pathlib import Path
from contextlib import closing
from types import SimpleNamespace as N
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from rpg_world.state import backup,digest,sha,historical_aevum_snapshot
from rpg_world.environment import visible_path_objects
from rpg_world.information import objective_actions,infer_map_verification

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

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('profile',choices=SCHEMAS); p.add_argument('source',type=Path); p.add_argument('destination',type=Path); p.add_argument('--engine-src',required=True,type=Path); p.add_argument('--restore',required=True,type=Path); p.add_argument('--verify',action='store_true'); a=p.parse_args()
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
        subprocess.run([sys.executable,__file__,a.profile,str(a.source),str(a.destination),'--engine-src',str(a.engine_src),'--restore',str(a.restore),'--verify'],check=True)
        subprocess.run([sys.executable,str(a.restore),str(a.destination)],check=True)
