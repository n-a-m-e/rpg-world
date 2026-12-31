"""Transactional exploration/investigation vertical slice using upstream kernels.
Run with the saved project archives unpacked under --sources. No independent engine saves
are authoritative; SQLite owns all facts, perceptions, maps, decisions and receipts.
"""
from __future__ import annotations
import math
import argparse, json, sys
from pathlib import Path
from types import SimpleNamespace as N

from .characters import CharacterOperations, advance_actor_minds
from .world import register_site_layout
from .upstream import source, run_worker,load_cartography_api,seeded_cartography,object_codes_from_source
from .state import dump, sha, digest, row, val, data, connect, backup, integrity, actor_location, actor_mind, schema_installed, advance_subday_clock, wake_subday_reviews

def navigation_mask(layout, denied_rooms):
    """Build the historical x/y walkability grid, excluding denied room indices."""
    import numpy as np
    mask = np.isin(np.array(layout['tiles']).T, [8,14,20,21,22,49,50,57,58,59]).astype(np.int16)
    for index in denied_rooms:
        g = layout['rooms'][index]
        mask[g['x']:g['x']+g['w'], g['y']:g['y']+g['h']] = 0
    return mask


def actor_navigation_mask(layout, rows, actor):
    """Apply only denied rooms belonging to the specified historical actor."""
    return navigation_mask(layout, (row['room'] for row in rows
        if row['actor'] == actor and not row['permitted']))


def public_room_mask(layout):
    return navigation_mask(layout, (i for i, room in enumerate(layout['rooms'])
        if room['room_type'] not in ('common_room', 'entry_hall', 'stairwell')))



def verified_public_room_mask(raw,expected):
    """Reject a layout revision before constructing a walkable public-space mask."""
    assert sha(raw)==expected
    return public_room_mask(json.loads(raw))


def validate_navigation_path(mask,start,path,*,destination=None,allow_diagonal=False):
    """Reject discontinuous or blocked movement before committing it."""
    old=tuple(start)
    for point in path:
        q=tuple(point)
        assert len(q)==2 and all(0<=x<y for x,y in zip(q,mask.shape))
        delta=[abs(i-j) for i,j in zip(q,old)]
        assert mask[q] and (max(delta) if allow_diagonal else sum(delta))==1
        old=q
    if destination is not None:
        assert old==tuple(destination)
    return old


SCHEMA="""
create table if not exists explore_clock(id integer primary key check(id=1),tick integer not null);
create table if not exists explore_sites(site integer primary key references locations(id),layout_hash text not null,policy text not null,route text not null);
create table if not exists explore_rooms(site integer references explore_sites(site),room integer,geometry text not null,primary key(site,room));
create table if not exists explore_objects(site integer references explore_sites(site),id text primary key,room integer,x integer,y integer,kind text,foreign key(site,room) references explore_rooms(site,room));
create table if not exists explore_minds(actor integer primary key references actors(id),payload text not null);
create table if not exists explore_position(actor integer primary key references actors(id),site integer references explore_sites(site),x integer,y integer);
create table if not exists explore_runs(id text primary key,source integer references actors(id),recipient integer references actors(id),site integer references explore_sites(site),request text not null,tick integer not null,result text);
create table if not exists explore_stages(run text references explore_runs(id),seq integer,stage text,payload text,primary key(run,seq));
create table if not exists explore_visits(run text references explore_runs(id),actor integer references actors(id),site integer,room integer,kind text,tick integer,observed text not null,primary key(run,actor,room,kind),foreign key(site,room) references explore_rooms(site,room));
create table if not exists explore_maps(id text primary key,run text references explore_runs(id),actor integer references actors(id),site integer,room integer,kind text,coords text,skill integer,report text,foreign key(site,room) references explore_rooms(site,room));
create table if not exists explore_reports(id text primary key,run text references explore_runs(id),map_id text references explore_maps(id),source integer references actors(id),recipient integer references actors(id),claim integer references information_claims(id),payload text);
create table if not exists explore_objectives(id text primary key,run text references explore_runs(id),map_id text references explore_maps(id),actor integer references actors(id),claim integer references information_claims(id),status text not null,payload text not null);
create table if not exists explore_checks(run text primary key references explore_runs(id),objective text references explore_objectives(id),payload text not null);
create table if not exists explore_memory(actor integer primary key references actors(id),memory blob not null,sha256 text not null);
create table if not exists explore_learning(run text primary key references explore_runs(id),actor integer references actors(id),source integer references actors(id),objective text references explore_objectives(id),value real,correct integer,evidence integer references claim_evidence(id));
"""
class RegionalNavigation:
    def route(self,c,origin,target,day):
        p=self.ecology.find_route_path(c,origin,target,day=day)
        if not p:return None
        current=origin;clock=day;legs=[]
        for rid in p:
            e=self.ecology.evaluate_route_leg(c,rid,current,day=clock)
            if not e['usable']:return None
            duration=max(1,math.ceil(e['days']));clock+=duration;current=e['target'];legs.append({'route':rid,'to':current,'days':duration})
        assert current==target
        return {'days':clock-day,'legs':legs}

def exploration_trace(c,run,source,recipient,site,request,tick,clock):
    """Open a run receipt and return common stage/result writers."""
    c.execute('insert into explore_runs values(?,?,?,?,?,?,null)',(run,source,recipient,site,dump(request),tick))
    def stage(name,payload):
        seq=val(c,'select count(*) from explore_stages where run=?',(run,))
        c.execute('insert into explore_stages values(?,?,?,?)',(run,seq,name,dump(payload)))
    def finish(status,**more):
        result=dict(run=run,status=status,tick_before=tick,tick_after=clock(c),**more)
        c.execute('update explore_runs set result=? where id=?',(dump(result),run));return result
    return stage,finish


def leave_interior(runtime,c,actor,site,parent,path,ticks):
    """Walk back, move to the native parent, clear interior state and advance time."""
    runtime.move(c,actor,site,path)
    runtime.api.ecology._move_subject(c,'actor',actor,parent)
    c.execute('delete from explore_position where actor=?',(actor,))
    if ticks:runtime.advance(c,ticks)


class Loop:
    def __init__(self,sources,*,exploration=True):
        self.sources=Path(sources).resolve()
        sys.path[:0]=[str(source(self.sources,'Caerness-*')),str(source(self.sources,'Aevum-*')/'src'),
            str(source(self.sources,'Maxim-*')/'src'),str(source(self.sources,'popsim-*')/'src'),
            str(source(self.sources,'one-sim-*')/'sim')]
        from engine import belief,ecology,simulation
        from aevum.character.decision import score_self_directed_action
        from aevum.axiom.resolution import apply_awake_need_drift
        from maxim.decisions.nac import NAc,Valence
        self.api=N(belief=belief,ecology=ecology,simulation=simulation,score_self_directed_action=score_self_directed_action,
            apply_awake_need_drift=apply_awake_need_drift,NAc=NAc,Valence=Valence)
        if exploration:self.enable_exploration()

    def enable_exploration(self):
        """Load optional navigation/cartography providers only for exploration."""
        if hasattr(self,'maps'):return
        def repo(q):return source(self.sources,q)
        sys.path[:0]=[str(repo('loom-engine-*')/'python'),str(repo('brileta-*')),
            str(repo('emergent-rpg-*')/'src'),str(repo('age-of-scribes-*')),str(repo('Adventure-*'))]
        from popsim.planning import travel
        from loom_engine.ruleset_ast import evaluate_action,make_context
        from brileta.util.pathfinding import _astar
        from emergent_rpg.world.demo import build_demo_world
        from emergent_rpg.domain.models import Fact,FactInferenceRule
        from emergent_rpg.engine.mystery import MysteryGraph
        from onesim.perception import split
        from rumor_engine import Rumor
        import items
        self.api.__dict__.update(travel=travel,evaluate_action=evaluate_action,make_context=make_context,_astar=_astar,
            build_demo_world=build_demo_world,Fact=Fact,FactInferenceRule=FactInferenceRule,MysteryGraph=MysteryGraph,
            split=split,Rumor=Rumor,items=items)
        self.maps=load_cartography_api(repo('Adventure-*'),filename='upstream Adventure',insert_path=False)
        self.object_codes=object_codes_from_source((repo('autonomous_world-*')/'game/settings.py').read_text())
    def witness_account(self,original,**parameters):
        return self.worker('witness',dict(operation='transmit',original=original,parameters=parameters))

    def compare_witness_accounts(self,original,other):
        return self.worker('witness',dict(operation='compare',original=original,other=other))

    def discover_materials(self,materials,known):
        return self.worker('discovery',dict(materials=materials,known=known))

    def worker(self,mode,v):
        return run_worker(self.sources,mode,v)
    def init(self,c,source=142,recipient=645):
        c.executescript(SCHEMA)
        if row(c,'select 1 from explore_clock'): return val(c,'select site from explore_sites')
        self.enable_exploration()
        parent=actor_location(c,source)
        assert actor_location(c,recipient)==parent
        day=self.api.simulation.current_day(c)
        layout=self.worker('layout',{'name':'Mornlight inn (reconstruction)','seed':42})
        raw=dump(layout)
        site=register_site_layout(c,parent,'Mornlight inn (reconstruction)',raw)
        route={'inn-road':{'from':str(parent),'to':str(site),'metres':100,'open':True}}
        c.execute('insert into explore_sites values(?,?,?,?)',(site,sha(raw),dump(dict(owner=None,hours=[0,23])),dump(route)))
        for i,g in validated_rooms(layout):
            c.execute('insert into explore_rooms values(?,?,?)',(site,i,dump(g)))
        for rid,x,y,kind in layout_objects(layout['tiles'],list(enumerate(layout['rooms'])),self.object_codes,strict=False):
            c.execute('insert into explore_objects values(?,?,?,?,?,?)',(site,f'{site}:0:{x}:{y}',rid,x,y,kind))
        c.execute('insert into explore_clock values(1,?)',(int(day)*48+18,))
        for actor in (source,recipient):
            # Explicit scenario fixture, not recovered character needs.
            mind={'needs':{'training_drive':85,'hunger':14,'fatigue':12,'family_responsibility':10},'traits':{'rule_obedience':0},'activity_preferences':{'train':20},'recent_actions':[]}
            c.execute('insert into explore_minds values(?,?)',(actor,dump(mind)))
        c.commit();return site
    def clock(self,c): return val(c,'select tick from explore_clock')
    def advance(self,c,n):
        advance_subday_clock(c,n)
        advance_actor_minds(c,n,self.api.apply_awake_need_drift)
    def layout(self,c,site):
        raw=val(c,'select notes from locations where id=?',(site,)); h=val(c,'select layout_hash from explore_sites where site=?',(site,))
        if sha(raw)!=h: raise ValueError('World layout changed; reproject and invalidate stale maps before moving.')
        return json.loads(raw)
    def mask(self,c,site,actor,layout):
        policy=data(c,'select policy from explore_sites where site=?',(site,))
        prop=property_projection(str(site),policy['owner'],policy['hours'],layout)
        rows=self.worker('access',dict(layout=layout,prop=prop,actor=actor,hour=self.clock(c)%48//2))
        return navigation_mask(layout, (rr['room'] for rr in rows if not rr['permitted'])), rows
    def path(self,mask,start,goal):
        if not mask[start] or not mask[goal]:return None
        route=[tuple(map(int,p)) for p in self.api._astar(mask,start,goal)]
        if start!=goal and not route:return None
        validate_navigation_path(mask,start,route,destination=goal,allow_diagonal=True)
        return [start]+route
    def find_room(self,mask,layout,target):
        # Physical navigation service searches reachable cells, not the reported coordinates.
        # The planner knows only the reported room and a route to the site.
        start=(layout['entry_x'],layout['entry_y']-1)
        g=layout['rooms'][target]
        cells=[(x,y) for x in range(g['x'],g['x']+g['w']) for y in range(g['y'],g['y']+g['h']) if mask[x,y]]
        paths=[p for q in cells if (p:=self.path(mask,start,q)) is not None]
        return min(paths,key=lambda p:(len(p),p)) if paths else None
    def move(self,c,actor,site,path):
        if actor_location(c,actor)!=site:
            raise ValueError('Cannot walk inside site before arrival')
        for x,y in path:
            c.execute('insert into explore_position values(?,?,?,?) on conflict(actor) do update set site=excluded.site,x=excluded.x,y=excluded.y',(actor,site,x,y))
    def perceive(self,c,run,actor,site,layout,path,kind):
        objs=list(c.execute('select id,room,kind from explore_objects where site=? order by id',(site,)))
        rooms=dict(enumerate(layout['rooms']))
        sight=visible_path_objects(self.api.split,rooms,{o[0]:o[1] for o in objs},path,room_key=str,per_room=True)
        seen={}
        for ri,visible in sight.items():
            g=layout['rooms'][ri]
            observation=dict(coords=[g['x'],g['y']],objects=[{'id':o[0],'kind':o[2]} for o in objs if o[0] in visible])
            record_path_knowledge(c,run,actor,site,ri,kind,self.clock(c),observation)
            seen[ri]=observation
        return seen
    def map(self,run,actor,room,xy,skill,kind):
        key=sha(f'{run}:{actor}:{room}:{kind}')[:8]
        m=seeded_cartography(self.maps,actor,str(room),xy[0],xy[1],skill,key)
        return m.id,[m.gx,m.gy]
    def create_claim(self,c,key,statement,**metadata):
        from .information import EvidenceOperations
        return EvidenceOperations.create_claim(self,c,key,statement,**metadata)

    def publish_evidence(self,c,claim,evidence,actor,observation):
        from .information import EvidenceOperations
        return EvidenceOperations.publish_evidence(self,c,claim,evidence,actor,observation)

    observe_outcome = CharacterOperations.observe_outcome
    load_memory = CharacterOperations.load_memory
    store_memory = CharacterOperations.store_memory
    memory = CharacterOperations.memory
    score_action = CharacterOperations.score_action

    def run(self,c,run,source,recipient,site,skill=100,dc=1,target=0,close=False,rest=False,defer=False,*,advance_clock=True):
        req=dict(source=source,recipient=recipient,site=site,skill=skill,dc=dc,target=target,close=close,rest=rest)
        if defer:req['defer']=True
        if not advance_clock:
            if not defer:raise ValueError('Clock-free survey must defer verification')
            req['advance_clock']=False
        old=row(c,'select request,result from explore_runs where id=?',(run,))
        if old:
            if old[0]!=dump(req):raise ValueError('Run identity reused with different parameters')
            return json.loads(old[1])
        self.enable_exploration()
        tick=self.clock(c);day=tick//48
        stage,finish=exploration_trace(c,run,source,recipient,site,req,tick,self.clock)
        parent=val(c,'select parent_location_id from locations where id=?',(site,))
        assert source!=recipient and all(actor_location(c,a)==parent for a in (source,recipient))
        layout=self.layout(c,site);stage('Autonomous World: persisted environment',dict(site=site,hash=val(c,'select layout_hash from explore_sites where site=?',(site,))))
        mask,permissions=self.mask(c,site,source,layout);stage('BAKERRRR: source access',permissions)
        path=self.find_room(mask,layout,target)
        if not path:return finish('source_blocked')
        back=self.path(mask,path[-1],path[0]);assert back
        stage('Brileta: source navigation',dict(path=path,return_path=back))
        self.api.ecology._move_subject(c,'actor',source,site);self.move(c,source,site,path);stage('Caerness: source movement',dict(actor=source,location=site,position=path[-1]))
        observed=self.perceive(c,run,source,site,layout,path,'firsthand');assert target in observed
        stage('One Sim: source perception',observed)
        mid,xy=self.map(run,source,target,observed[target]['coords'],skill,'firsthand')
        c.execute('insert into explore_maps values(?,?,?,?,?,?,?,?,?)',(mid,run,source,site,target,'firsthand',dump(xy),skill,None))
        stage('Adventure: firsthand cartography',dict(map=mid,coordinates=xy))
        leave_interior(self,c,source,site,parent,back,2 if advance_clock else 0)
        from .information import transmit_map_report,reconstruct_received_map
        rid,claim,br,confidence,prev=transmit_map_report(self,c,run,mid,source,recipient)
        stage('Age of Scribes: transmission',dict(report=rid,confidence=confidence,previous_learning=prev))
        stage('Caerness: belief formation',br)
        if br['stance']!='accepts':return finish('report_not_accepted',claim=claim,belief=br)
        received,coords=reconstruct_received_map(self,c,run,recipient,rid)
        stage('Adventure: secondhand cartography',dict(map=received,coords=coords,report=rid))
        from .information import map_verification_objective
        inferred=map_verification_objective(self,c,run,recipient,received)
        if inferred is None:raise ValueError('Expected verification inference')
        oid,objective=inferred;stage('Emergent RPG: persisted objective',objective)
        if defer:return finish('objective_created',objective=oid,claim=claim,source=source,recipient=recipient,report=rid)
        return self.verify_objective(c,run,source,recipient,site,oid,dc,close,rest,stage,finish)

    def verification_journey(self,c,parent,site):
        """Plan the local round trip using the pinned PopSim route kernel."""
        saved=row(c,'select route from explore_sites where site=?',(site,))
        if saved is None:return None
        travel=getattr(self.api,'travel',None)
        if travel is None:
            from popsim.planning import travel
        routes=json.loads(saved[0])
        outbound=travel(routes,str(parent),str(site))
        inbound=travel(routes,str(site),str(parent))
        if not outbound or not inbound:return None
        if any(type(trip[0]) is not int or trip[0]<=0 for trip in (outbound,inbound)):
            raise ValueError('Verification journey requires positive whole ticks')
        return dict(outbound=list(outbound),inbound=list(inbound),ticks=outbound[0]+inbound[0])

    def verify_objective(self,c,run,source,recipient,site,oid,dc,close,rest,stage,finish,*,advance_clock=True,journey=None):
        obj=row(c,'select actor,claim,status,payload from explore_objectives where id=?',(oid,))
        if obj is None or obj[0]!=recipient or obj[2]!='pending':
            raise ValueError('Expected pending objective for this investigator')
        objective=json.loads(obj[3]);claim=obj[1];coords=objective['coords'];target=objective['room'];rid=objective['report']
        assert objective['site']==site
        confidence=data(c,'select payload from explore_reports where id=?',(rid,))['confidence']
        from .information import accepts_claim,objective_decision
        if not accepts_claim(c,recipient,claim):
            return finish('belief_no_longer_accepts',objective=oid)
        prev=self.memory(c,recipient,source)
        parent=val(c,'select parent_location_id from locations where id=?',(site,))
        if actor_location(c,recipient)!=parent:
            return finish('investigator_not_at_origin',objective=oid)
        layout=self.layout(c,site)
        # The scheduler already persisted and scored its wider decision.
        # Standalone exploration alone needs its own four-action competition.
        decision=getattr(self,'_scheduled_decision',None)
        if decision is None:
            mind=actor_mind(c,recipient)
            if rest:mind['needs']['fatigue']=100
            decision=objective_decision(self,c,recipient,mind,[dict(map=oid,actor=recipient,claim=claim,status='pending')],
                                        name=lambda o:o['map'])
        elif decision['actor']!=recipient or decision['selected']!=oid:
            raise ValueError('Mismatched scheduler decision')
        scores,selected=decision['scores'],decision['selected']
        stage('Aevum: activity selection',dict(selected=selected,scores=scores))
        if selected!=oid:return finish('deferred',objective=oid,selected=selected)
        # PopSim only receives known settlement edges, not the hidden tile grid.
        current_journey=self.verification_journey(c,parent,site)
        if current_journey is None:return finish('no_known_route',objective=oid)
        if not advance_clock and current_journey!=journey:
            return finish('invalidated',objective=oid,reason='verification route changed before settlement')
        trip,return_trip=current_journey['outbound'],current_journey['inbound']
        stage('PopSim: known-route journey',dict(outbound=trip,inbound=return_trip))
        if advance_clock:self.advance(c,trip[0])
        # The policy can change after planning. Test-only intervention is provisional, restored before leaving.
        old_policy=val(c,'select policy from explore_sites where site=?',(site,))
        if close:c.execute('update explore_sites set policy=? where site=?',(dump(dict(owner=source,hours=[0,1])),site))
        try:mask2,permissions2=self.mask(c,site,recipient,layout)
        finally:
            if close:c.execute('update explore_sites set policy=? where site=?',(old_policy,site))
        stage('BAKERRRR: revalidate investigator access',permissions2)
        path2=self.find_room(mask2,layout,target)
        if not path2:
            if advance_clock:self.advance(c,return_trip[0])
            return finish('access_blocked',objective=oid)
        back2=self.path(mask2,path2[-1],path2[0]);assert back2
        self.api.ecology._move_subject(c,'actor',recipient,site);self.move(c,recipient,site,path2);stage('Brileta/Caerness: investigator movement',dict(path=path2,site=site,return_path=back2))
        assert actor_location(c,recipient)==site
        seed=int(sha(dump(dict(run=run,actor=recipient,tick=self.clock(c),objective=oid,site=site)))[:8],16)
        from .characters import capacity_check
        outcome=capacity_check(self.api,recipient,3,dc,seed,epoch=self.clock(c),world_seed=seed);passed=outcome['degree']=='success'
        ck=dict(seed=seed,roll=outcome['roll'],degree=outcome['degree'],dc=dc,location=site,tick=self.clock(c));c.execute('insert into explore_checks values(?,?,?)',(run,oid,dump(ck)));stage('Loom: on-site verification challenge',ck)
        if passed:
            observed2=self.perceive(c,run,recipient,site,layout,path2,'verification')
            from .information import verify_map_with_evidence
            eid,belief,actual,correct=verify_map_with_evidence(self,c,run,recipient,oid)
            br2=belief.as_dict()
            stage('One Sim/Caerness: verified knowledge',dict(observed=observed2,actual=actual,reported=coords,belief=br2,evidence=eid))
            # Corrected firsthand map is a separate artifact; the original report remains immutable.
            m2,coords2=self.map(run,recipient,target,actual,100,'verified')
            c.execute('insert into explore_maps values(?,?,?,?,?,?,?,?,?)',(m2,run,recipient,site,target,'firsthand_verified',dump(coords2),100,rid))
            v=self.memory(c,recipient,source,correct)
            c.execute('insert into explore_learning values(?,?,?,?,?,?,?)',(run,recipient,source,oid,v,int(correct),eid));stage('Maxim: source reliability feedback',dict(previous=prev,value=v,correct=correct))
        leave_interior(self,c,recipient,site,parent,back2,return_trip[0] if advance_clock else 0)
        if not passed:return finish('challenge_failed',objective=oid,check=ck)
        return finish('confirmed' if correct else 'contradicted',objective=oid,claim=claim,reported=coords,actual=actual,belief=br2,source_value=v,previous_source_value=prev,report_confidence=confidence,check=ck)

    def retry(self,c,run,oid,dc=12,close=False,rest=False,*,advance_clock=True,journey=None):
        req=dict(retry=oid,dc=dc,close=close,rest=rest)
        if not advance_clock:
            if journey is None or getattr(self,'_scheduled_decision',None) is None:
                raise ValueError('Clock-free verification requires a scheduled journey and decision')
            req.update(advance_clock=False,journey=journey)
        old=row(c,'select request,result from explore_runs where id=?',(run,))
        if old:
            if old[0]!=dump(req):raise ValueError('Run identity reused with different parameters')
            return json.loads(old[1])
        original=row(c,'select r.source,r.recipient,r.site from explore_runs r join explore_objectives o on o.run=r.id where o.id=?',(oid,))
        if not original:raise ValueError('Unknown objective')
        self.enable_exploration()
        source,recipient,site=original;tick=self.clock(c)
        stage,finish=exploration_trace(c,run,source,recipient,site,req,tick,self.clock)
        stage('Resume persisted objective',{'objective':oid})
        return self.verify_objective(c,run,source,recipient,site,oid,dc,close,rest,stage,finish,
            advance_clock=advance_clock,journey=journey)

def main():
    p=argparse.ArgumentParser();p.add_argument('--sources',required=True);p.add_argument('--db',required=True);sp=p.add_subparsers(dest='cmd',required=True)
    i=sp.add_parser('init');i.add_argument('--base',required=True)
    r=sp.add_parser('run');r.add_argument('id');r.add_argument('--skill',type=int,default=100);r.add_argument('--dc',type=int,default=12);r.add_argument('--room',type=int,default=0);r.add_argument('--close',action='store_true');r.add_argument('--rest',action='store_true')
    t=sp.add_parser('retry');t.add_argument('id');t.add_argument('objective');t.add_argument('--dc',type=int,default=12);t.add_argument('--close',action='store_true');t.add_argument('--rest',action='store_true')
    sp.add_parser('verify')
    a=p.parse_args();L=Loop(a.sources)
    if a.cmd!='init' and Path(a.db).exists():
        with connect(a.db) as c:
            if schema_installed(c,'sched_config'):
                p.error('Use the current scheduler CLI for this campaign; direct loop CLI is disabled.')
    if a.cmd=='init':
        backup(a.base,a.db)
        with connect(a.db) as c: print('site',L.init(c));integrity(c)
    elif a.cmd=='run':
        with connect(a.db) as c:
            c.execute('begin immediate');site=val(c,'select site from explore_sites');print(dump(L.run(c,a.id,142,645,site,a.skill,a.dc,a.room,a.close,a.rest)));integrity(c)
    elif a.cmd=='retry':
        with connect(a.db) as c:
            c.execute('begin immediate');print(dump(L.retry(c,a.id,a.objective,a.dc,a.close,a.rest)));integrity(c)
    else:
        with connect(a.db) as c:
            integrity(c);print(dump({'digest':digest(c),'runs':[json.loads(r[0]) for r in c.execute('select result from explore_runs order by tick,id')]}))



def start_expedition(c,ecology,actors,target,metadata):
    """Start native travel plans without independently advancing the world clock."""
    if not c.in_transaction:raise ValueError('Expedition requires an active transaction')
    if not actors or len(set(actors))!=len(actors):raise ValueError('Invalid expedition roster')
    for actor in actors:
        origin=actor_location(c,actor)
        if not ecology.find_route_path(c,origin,target):raise ValueError('No expedition route')
    return {actor:ecology.start_travel(c,'actor',actor,target,metadata=metadata) for actor in actors}


def expedition_progress(c,plans,*,target=None):
    """Read actual travel progress; never manufacture arrival."""
    rows=[]
    for actor,pid in plans.items():
        record=row(c,'select * from travel_plans where id=?',(pid,))
        assert record is not None
        record=dict(record);assert record['subject_id']==actor
        if record['status']=='arrived':
            assert record['current_location_id']==current_actor_location(c,actor)
            if target is not None:assert record['current_location_id']==target
        rows.append(record)
    return {'plans':rows,'arrived':bool(rows) and all(r['status']=='arrived' for r in rows)}


def expedition_role_checks(api,actors,roles,dc,seed,*,full_context=False):
    """Recovered complementary expedition roles using native Loom checks."""
    from .characters import capacity_check,roll_in_state,loom_state
    if not actors:raise ValueError('Empty expedition')
    checks={}
    state=loom_state(actors) if full_context else None
    for role,bonuses in roles.items():
        actor=max(actors,key=lambda a:bonuses[a])
        result=(roll_in_state(state,actor,bonuses[actor],dc,seed,api.evaluate_action,api.make_context)
                if full_context else capacity_check(api,actor,bonuses[actor],dc,seed))
        checks[role]={'actor':actor,'roll':result['roll'],'degree':result['degree']}
    return dict(checks=checks,success=all(x['degree']=='success' for x in checks.values()))


def visible_path_objects(split,rooms,objects,path,*,room_key=lambda r:r,per_room=False):
    """Recover One Sim sight-limited object discovery from actual traversed cells.

    rooms maps room IDs to geometry; objects maps object IDs to room IDs.
    Caller supplies the validated layout and actual movement trace.
    """
    visited=sorted({r for xy in path for r in rooms_containing(rooms.items(),*xy)})
    locs={o:room_key(r) for o,r in objects.items()}
    table={'sight':{room_key(r):[] for r in rooms},'earshot':{}}
    sight={r:set(split(list(locs),room_key(r),locs,table)[0]) for r in visited}
    return sight if per_room else dict(rooms=visited,objects=sorted({o for objects in sight.values() for o in objects}))


def record_path_knowledge(c,run,actor,site,room,kind,tick,observation):
    """Persist observed objects and coordinates in the canonical visit record."""
    if not c.in_transaction:raise ValueError('Observation requires an active transaction')
    payload=dump(observation)
    old=row(c,'select site,tick,observed from explore_visits where run=? and actor=? and room=? and kind=?',(run,actor,room,kind))
    if old:
        if tuple(old)!=(site,tick,payload):raise ValueError('Observation identity reused with different evidence')
    else:
        c.execute('insert into explore_visits values(?,?,?,?,?,?,?)',(run,actor,site,room,kind,tick,payload))
        wake_subday_reviews(c,(actor,))
    return observation


def known_objects(c,actor,site):
    """Project actor-specific object knowledge without reading hidden world objects."""
    known={}
    for room,tick,raw in c.execute('select room,tick,observed from explore_visits where actor=? and site=? order by tick,run,room,kind',(actor,site)):
        for obj in json.loads(raw)['objects']:
            known[obj['id']]={**obj,'room':room,'tick':tick}
    return list(known.values())


def register_environmental_condition(c, ecology, location, kind, label, start_day, *,
                                     end_day, production_factor, metadata=None):
    """Apply an explicit native condition over an absolute campaign-day interval."""
    import math
    if end_day < start_day or not math.isfinite(production_factor) or production_factor < 0:
        raise ValueError('Invalid environmental condition')
    options = {} if metadata is None else {'metadata':metadata}
    return ecology.add_environmental_condition(c,location,kind,label,start_day,end_day=end_day,
                                               production_factor=production_factor,**options)



def current_actor_location(c,actor):
    """Read a native actor location; missing actors have no known location."""
    return actor_location(c,actor,required=False)


def actors_colocated(c,first,second):
    loc=current_actor_location(c,first)
    return loc is not None and loc==current_actor_location(c,second)


def start_report_guided_travel(c,ecology,actor,lead,belief_stance,*,metadata):
    """Travel only on accepted testimony; arrival is not proof of the report."""
    location=current_actor_location(c,actor)
    if belief_stance=='accepts' and location is not None and lead!=location:
        return ecology.start_travel(c,'actor',actor,lead,metadata=metadata)
    return None



def validated_rooms(layout):
    """Require in-range reciprocal room graph edges before projection."""
    rooms=layout['rooms']
    for i,geometry in enumerate(rooms):
        assert all(0<=j<len(rooms) for j in geometry['connected_to'])
        assert all(i in rooms[j]['connected_to'] for j in geometry['connected_to'])
        yield i,geometry


def rooms_containing(rows,x,y):
    return [rid for rid,g in rows if g['x']<=x<g['x']+g['w'] and g['y']<=y<g['y']+g['h']]


def layout_objects(tiles,room_geometry,codes,*,strict=True):
    """Derive location-bound objects from the layout, not actor knowledge."""
    room_geometry=list(room_geometry)
    for y,tiles_row in enumerate(tiles):
        for x,tile in enumerate(tiles_row):
            if tile not in codes:continue
            ids=rooms_containing(room_geometry,x,y)
            if strict:assert len(ids)==1,(x,y,ids)
            if len(ids)==1:yield ids[0],x,y,codes[tile]


def property_projection(site,owner,hours,layout):
    """Build the native access kernel's property projection, not an ownership claim."""
    return {'id':site,'kind':'building','owner_eid':owner,'x':0,'y':0,'z':0,
            'metadata':{'archetype':'tavern','public':True,'access_controller_hours':hours,
                        'footprint':{'left':0,'top':0,'right':layout['width']-1,'bottom':layout['height']-1}}}


def room_navigation_preview(base,cost,room,start,astar,*,permitted):
    """Find a reachable room target without moving native actors."""
    x,y,w,h=[room[k] for k in ('x','y','w','h')]
    candidates=[(a,b) for a in range(x,x+w) for b in range(y,y+h) if base[a,b]]
    goal=min(candidates,key=lambda q:abs(q[0]-(x+w/2))+abs(q[1]-(y+h/2))) if candidates else None
    path=[list(map(int,q)) for q in astar(cost,start,goal)] if goal is not None and cost[start] and cost[goal] else []
    reachable=bool(path) or (goal==start and bool(cost[start]))
    assert all(cost[tuple(q)]>0 for q in path)
    if path:validate_navigation_path(cost,start,path,destination=goal,allow_diagonal=True)
    assert not reachable or permitted
    return dict(goal=goal,reachable=reachable,steps=len(path),path=path)



def move_actor_verified(c,move,actor,destination,*,origin=None):
    """Use the native movement operation and confirm objective location."""
    if origin is not None:assert current_actor_location(c,actor)==origin
    move(c,'actor',actor,destination)
    assert current_actor_location(c,actor)==destination


def advance_until_actor_location(c,simulation,actor,target,*,max_days):
    """Advance native time in day intervals, testing actual actor location."""
    if max_days<1:raise ValueError('Positive time bound required')
    for _ in range(max_days):
        simulation.advance_connection(c,1)
        if current_actor_location(c,actor)==target:return simulation.current_day(c)
    return None


def advance_travel_until_terminal(c,simulation,plan,*,max_days):
    """Wait a bounded interval for the native itinerary to leave active/stalled."""
    if max_days<1:raise ValueError('Positive time bound required')
    for _ in range(max_days):
        simulation.advance_connection(c,1)
        status=val(c,'select status from travel_plans where id=?',(plan,))
        if status not in ('active','stalled'):break
    return status

def actor_present_at(c,actor,location):
    """Test a local observation without retrieving a subject's remote location."""
    if location is None:return False
    return bool(row(c,'select 1 from actors where id=? and current_location_id=?',(actor,location)))




def colocated_pairs(c,pairs):
    """Filter subject pairs by actual location; absent locations never imply contact."""
    return [pair for pair in pairs if actors_colocated(c,pair[0],pair[1])]


def note_local_actor(c,note_perception,memory,observer,subject,*,label,attitude,evidence,tick,day):
    """Record only a genuinely co-located subject, not a remote update."""
    location=current_actor_location(c,observer)
    if not actor_present_at(c,subject,location):return None
    name=val(c,'select name from locations where id=?',(location,))
    return note_perception(memory,str(subject),label,str(location),name,attitude,evidence,tick,day)


if __name__=='__main__':main()
