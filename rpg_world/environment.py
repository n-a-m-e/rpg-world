"""Transactional exploration/investigation vertical slice using upstream kernels.
Run with the saved project archives unpacked under --sources. No independent engine saves
are authoritative; SQLite owns all facts, perceptions, maps, decisions and receipts.
"""
from __future__ import annotations
import math
import argparse, ast, hashlib, json, random, sqlite3, subprocess, sys, tempfile
from datetime import datetime,timedelta
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch
import numpy as np

from .characters import CharacterOperations
from .upstream import source, run_worker
from .state import dump, sha, digest, row, val, data, connect, backup, integrity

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

class Loop:
    def __init__(self,sources):
        self.sources=Path(sources).resolve()
        def repo(q): return source(self.sources,q)
        sys.path[:0]=[str(repo('Caerness-*')),str(repo('Aevum-*')/'src'),str(repo('Maxim-*')/'src'),str(repo('popsim-*')/'src'),str(repo('loom-engine-*')/'python'),str(repo('brileta-*')),str(repo('emergent-rpg-*')/'src'),str(repo('one-sim-*')/'sim'),str(repo('age-of-scribes-*')),str(repo('Adventure-*'))]
        from engine import belief,ecology
        from aevum.character.decision import score_self_directed_action
        from aevum.axiom.resolution import apply_awake_need_drift
        from maxim.decisions.nac import NAc,Valence
        from popsim.planning import travel
        from loom_engine.ruleset_ast import evaluate_action,make_context
        from brileta.util.pathfinding import _astar
        from emergent_rpg.world.demo import build_demo_world
        from emergent_rpg.domain.models import Fact,FactInferenceRule
        from emergent_rpg.engine.mystery import MysteryGraph
        from onesim.perception import split
        from rumor_engine import Rumor
        import items
        self.api=N(**locals())
        self.maps={'random':random,'items':items}
        tree=ast.parse((repo('Adventure-*')/'entities.py').read_text())
        for name in ['create_map','get_map_value']:
            node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name)
            exec(compile(ast.Module(body=[node],type_ignores=[]),'upstream Adventure','exec'),self.maps)
        settings=ast.parse((repo('autonomous_world-*')/'game/settings.py').read_text())
        names={'TABLE','BED','CHEST','FIREPLACE','THRONE','BOOKSHELF','BARREL','ANVIL','FORGE_FIRE','FOUNTAIN','PILLAR','ALTAR'}
        self.object_codes={n.value.value:n.targets[0].id for n in settings.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in names and isinstance(n.value,ast.Constant)}
    def witness_account(self,original,**parameters):
        return self.worker('witness',dict(operation='transmit',original=original,parameters=parameters))

    def compare_witness_accounts(self,original,other):
        return self.worker('witness',dict(operation='compare',original=original,other=other))

    def discover_materials(self,materials,known):
        return self.worker('discovery',dict(materials=materials,known=known))

    def worker(self,mode,v):
        return run_worker(self.sources,mode,v)
    def init(self,c,source=142,recipient=645):
        # Refuse old unified snapshots instead of silently creating a competing clock.
        if row(c,"select 1 from sqlite_master where name='integration_clock'"):
            raise ValueError('Legacy unified campaign requires shared-clock migration; do not create a second clock.')
        c.executescript(SCHEMA)
        if row(c,'select 1 from explore_clock'): return val(c,'select site from explore_sites')
        parent=val(c,'select current_location_id from actors where id=?',(source,))
        assert val(c,'select current_location_id from actors where id=?',(recipient,))==parent
        day=val(c,'select current_day from world_state') if 'current_day' in [r[1] for r in c.execute('pragma table_info(world_state)')] else row(c,'select * from world_state')[2]
        layout=self.worker('layout',{'name':'Mornlight inn (reconstruction)','seed':42})
        raw=dump(layout)
        site=c.execute("insert into locations(name,kind,parent_location_id,notes) values(?,?,?,?)",('Mornlight inn (reconstruction)','site',parent,raw)).lastrowid
        route={'inn-road':{'from':str(parent),'to':str(site),'metres':100,'open':True}}
        c.execute('insert into explore_sites values(?,?,?,?)',(site,sha(raw),dump(dict(owner=None,hours=[0,23])),dump(route)))
        for i,g in enumerate(layout['rooms']):
            assert all(i in layout['rooms'][j]['connected_to'] for j in g['connected_to'])
            c.execute('insert into explore_rooms values(?,?,?)',(site,i,dump(g)))
        for y,tiles in enumerate(layout['tiles']):
            for x,t in enumerate(tiles):
                if t in self.object_codes:
                    rooms=self.rooms_at(layout,(x,y))
                    if len(rooms)==1: c.execute('insert into explore_objects values(?,?,?,?,?,?)',(site,f'{site}:0:{x}:{y}',rooms[0],x,y,self.object_codes[t]))
        c.execute('insert into explore_clock values(1,?)',(int(day)*48+18,))
        for actor in (source,recipient):
            # Explicit scenario fixture, not recovered character needs.
            mind={'needs':{'training_drive':85,'hunger':14,'fatigue':12,'family_responsibility':10},'traits':{'rule_obedience':0},'activity_preferences':{'train':20},'recent_actions':[]}
            c.execute('insert into explore_minds values(?,?)',(actor,dump(mind)))
        c.commit();return site
    def clock(self,c): return val(c,'select tick from explore_clock')
    def advance(self,c,n):
        old=self.clock(c);new=old+n
        if new//48!=old//48: raise ValueError('Day boundary requires full campaign scheduler; no silent clock divergence.')
        c.execute('update explore_clock set tick=?',(new,))
        for a,p in c.execute('select actor,payload from explore_minds').fetchall():
            ch=json.loads(p);self.api.apply_awake_need_drift(ch,n/2);c.execute('update explore_minds set payload=? where actor=?',(dump(ch),a))
    def layout(self,c,site):
        raw=val(c,'select notes from locations where id=?',(site,)); h=val(c,'select layout_hash from explore_sites where site=?',(site,))
        if sha(raw)!=h: raise ValueError('World layout changed; reproject and invalidate stale maps before moving.')
        return json.loads(raw)
    @staticmethod
    def rooms_at(layout,xy):
        x,y=xy;return [i for i,g in enumerate(layout['rooms']) if g['x']<=x<g['x']+g['w'] and g['y']<=y<g['y']+g['h']]
    def mask(self,c,site,actor,layout):
        policy=data(c,'select policy from explore_sites where site=?',(site,))
        prop={'id':str(site),'kind':'building','owner_eid':policy['owner'],'x':0,'y':0,'z':0,'metadata':{'archetype':'tavern','public':True,'access_controller_hours':policy['hours'],'footprint':{'left':0,'top':0,'right':layout['width']-1,'bottom':layout['height']-1}}}
        rows=self.worker('access',dict(layout=layout,prop=prop,actor=actor,hour=self.clock(c)%48//2))
        mask=np.isin(np.array(layout['tiles']).T,[8,14,20,21,22,49,50,57,58,59]).astype(np.int16)
        for rr in rows:
            if not rr['permitted']:
                g=layout['rooms'][rr['room']];mask[g['x']:g['x']+g['w'],g['y']:g['y']+g['h']]=0
        return mask,rows
    def path(self,mask,start,goal):
        if not mask[start] or not mask[goal]:return None
        route=[tuple(map(int,p)) for p in self.api._astar(mask,start,goal)]
        if start!=goal and not route:return None
        last=start
        for p in route:
            assert mask[p] and max(abs(p[0]-last[0]),abs(p[1]-last[1]))==1
            last=p
        assert last==goal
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
        if val(c,'select current_location_id from actors where id=?',(actor,))!=site:
            raise ValueError('Cannot walk inside site before arrival')
        for x,y in path:
            c.execute('insert into explore_position values(?,?,?,?) on conflict(actor) do update set site=excluded.site,x=excluded.x,y=excluded.y',(actor,site,x,y))
    def perceive(self,c,run,actor,site,layout,path,kind):
        rooms=sorted({r for xy in path for r in self.rooms_at(layout,xy)})
        objs=list(c.execute('select id,room,kind from explore_objects where site=? order by id',(site,)))
        locs={o[0]:str(o[1]) for o in objs}
        table={'sight':{str(r):[] for r in range(len(layout['rooms']))},'earshot':{}}
        seen={}
        for ri in rooms:
            visible=self.api.split(list(locs),str(ri),locs,table)[0]
            g=layout['rooms'][ri]
            observation=dict(coords=[g['x'],g['y']],objects=[{'id':o[0],'kind':o[2]} for o in objs if o[0] in visible])
            c.execute('insert into explore_visits values(?,?,?,?,?,?,?)',(run,actor,site,ri,kind,self.clock(c),dump(observation)))
            seen[ri]=observation
        return seen
    def map(self,run,actor,room,xy,skill,kind):
        key=sha(f'{run}:{actor}:{room}:{kind}')[:8]
        old=random.getstate();random.seed(int(key,16))
        try:
            obj=N(world_size=100,item_type_objs={'parchment':N(base_value=1),'ink':N(base_value=1)},economy=N(set_base_value=lambda *a:None));obj.get_map_value=lambda lvl:self.maps['get_map_value'](obj,lvl)
            with patch('uuid.uuid4',return_value=N(hex=key)):
                m=self.maps['create_map'](obj,N(name=str(room),gx=xy[0],gy=xy[1]),creator=actor,cartography_lvl=skill)
        finally:random.setstate(old)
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

    def run(self,c,run,source,recipient,site,skill=100,dc=1,target=0,close=False,rest=False,defer=False):
        req=dict(source=source,recipient=recipient,site=site,skill=skill,dc=dc,target=target,close=close,rest=rest)
        if defer:req['defer']=True
        old=row(c,'select request,result from explore_runs where id=?',(run,))
        if old:
            if old[0]!=dump(req):raise ValueError('Run identity reused with different parameters')
            return json.loads(old[1])
        tick=self.clock(c);day=tick//48
        c.execute('insert into explore_runs values(?,?,?,?,?,?,null)',(run,source,recipient,site,dump(req),tick))
        def stage(name,payload):
            seq=val(c,'select count(*) from explore_stages where run=?',(run,))
            c.execute('insert into explore_stages values(?,?,?,?)',(run,seq,name,dump(payload)))
        def finish(status,**more):
            result=dict(run=run,status=status,tick_before=tick,tick_after=self.clock(c),**more)
            c.execute('update explore_runs set result=? where id=?',(dump(result),run));return result
        parent=val(c,'select parent_location_id from locations where id=?',(site,))
        assert source!=recipient and all(val(c,'select current_location_id from actors where id=?',(a,))==parent for a in (source,recipient))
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
        self.move(c,source,site,back);self.api.ecology._move_subject(c,'actor',source,parent);c.execute('delete from explore_position where actor=?',(source,));self.advance(c,2)
        # Both actors are co-located for transmission; reliability is computed from previous independent verification.
        assert val(c,'select current_location_id from actors where id=?',(recipient,))==parent
        prev=self.memory(c,recipient,source)
        confidence=max(.1,min(.95,.25+.7*(.5 if prev is None else prev)))
        content=f'Room {site}:{target} at local coordinates {xy}'
        rid=sha(f'{run}:{mid}:{recipient}')[:32]
        rumor=self.api.Rumor(content,str(source),tuple(xy),rumor_id=mid,confidence_level=confidence,timestamp_created=datetime(2000,1,1)+timedelta(minutes=self.clock(c)*30))
        with patch('uuid.uuid4',return_value=rid),patch('random.random',return_value=1.):
            got=rumor.spread(str(source),str(recipient),mutation_chance=0)
        claim=self.create_claim(c,'explore:report:'+rid,got.content,created_day=day)
        e,belief=self.publish_evidence(c,claim,dict(evidence_kind='testimony',summary=got.content,reliability=got.confidence_level,source_actor_id=source,available_from_day=day),recipient,dict(received_day=day,access_kind='testimony',weight=.6))
        br=belief.as_dict()
        c.execute('insert into explore_reports values(?,?,?,?,?,?,?)',(rid,run,mid,source,recipient,claim,dump(dict(content=got.content,confidence=got.confidence_level,coords=xy,heard_by=sorted(got.heard_by)))))
        stage('Age of Scribes: transmission',dict(report=rid,confidence=got.confidence_level,previous_learning=prev))
        stage('Caerness: belief formation',br)
        if br['stance']!='accepts':return finish('report_not_accepted',claim=claim,belief=br)
        received,coords=self.map(run,recipient,target,xy,100,'secondhand')
        c.execute('insert into explore_maps values(?,?,?,?,?,?,?,?,?)',(received,run,recipient,site,target,'secondhand',dump(coords),100,rid))
        stage('Adventure: secondhand cartography',dict(map=received,coords=coords,report=rid))
        # Verification inference is fed only the recipient's report, never true coordinates.
        w=self.api.build_demo_world();w.facts={k:self.api.Fact(id=k,proposition=v,source='campaign') for k,v in {'report':got.content,'secondhand':'Unverified map','verify':'Verify reported room coordinates'}.items()}
        w.inference_rules={'verify':self.api.FactInferenceRule(id='verify',premises={'report','secondhand'},conclusion='verify')};w.player_known_facts={'report','secondhand'}
        assert [e.fact_id for e in self.api.MysteryGraph.infer_events(w,w.player_id,self.clock(c))]==['verify']
        oid='verify:'+received; objective=dict(report=rid,room=target,coords=coords,site=site,claim=claim)
        c.execute('insert into explore_objectives values(?,?,?,?,?,?,?)',(oid,run,received,recipient,claim,'pending',dump(objective)));stage('Emergent RPG: persisted objective',objective)
        if defer:return finish('objective_created',objective=oid,claim=claim,source=source,recipient=recipient,report=rid)
        return self.verify_objective(c,run,source,recipient,site,oid,dc,close,rest,stage,finish)

    def verify_objective(self,c,run,source,recipient,site,oid,dc,close,rest,stage,finish):
        obj=row(c,'select actor,claim,status,payload from explore_objectives where id=?',(oid,))
        if obj is None or obj[0]!=recipient or obj[2]!='pending':
            raise ValueError('Expected pending objective for this investigator')
        objective=json.loads(obj[3]);claim=obj[1];coords=objective['coords'];target=objective['room'];rid=objective['report']
        assert objective['site']==site
        confidence=data(c,'select payload from explore_reports where id=?',(rid,))['confidence']
        if val(c,'select stance from actor_beliefs where actor_id=? and claim_id=?',(recipient,claim))!='accepts':
            return finish('belief_no_longer_accepts',objective=oid)
        prev=self.memory(c,recipient,source)
        parent=val(c,'select parent_location_id from locations where id=?',(site,))
        if val(c,'select current_location_id from actors where id=?',(recipient,))!=parent:
            return finish('investigator_not_at_origin',objective=oid)
        day=self.clock(c)//48
        layout=self.layout(c,site)
        mind=data(c,'select payload from explore_minds where actor=?',(recipient,))
        if rest:mind['needs']['fatigue']=100
        actions=[dict(name=oid,action_type='train',satisfies={'training_drive':40}),dict(name='rest',action_type='sleep',satisfies={'fatigue':40}),dict(name='meal',action_type='prepare',satisfies={'hunger':23}),dict(name='family',action_type='family_duty',satisfies={'family_responsibility':40})]
        scores={a['name']:self.score_action(mind,{'day':day,'hour':self.clock(c)%48/2},a) for a in actions}
        selected=max(scores,key=scores.get)
        # The shared scheduler persists its wider candidate decision before retrying.
        # Standalone historical executions still use the original decision.
        scheduled=getattr(self,'_scheduled_decision',None)
        if scheduled is not None:
            if scheduled['actor']!=recipient or scheduled['selected']!=oid:
                raise ValueError('Mismatched scheduler decision')
            scores=scheduled['scores'];selected=scheduled['selected']
        stage('Aevum: activity selection',dict(selected=selected,scores=scores))
        if selected!=oid:return finish('deferred',objective=oid,selected=selected)
        # PopSim only receives known settlement edges, not the hidden tile grid.
        routes=data(c,'select route from explore_sites where site=?',(site,))
        trip=self.api.travel(routes,str(parent),str(site));return_trip=self.api.travel(routes,str(site),str(parent))
        stage('PopSim: known-route journey',dict(outbound=trip,inbound=return_trip))
        if not trip or not return_trip:return finish('no_known_route',objective=oid)
        self.advance(c,trip[0])
        # The policy can change after planning. Test-only intervention is provisional, restored before leaving.
        old_policy=val(c,'select policy from explore_sites where site=?',(site,))
        if close:c.execute('update explore_sites set policy=? where site=?',(dump(dict(owner=source,hours=[0,1])),site))
        try:mask2,permissions2=self.mask(c,site,recipient,layout)
        finally:
            if close:c.execute('update explore_sites set policy=? where site=?',(old_policy,site))
        stage('BAKERRRR: revalidate investigator access',permissions2)
        path2=self.find_room(mask2,layout,target)
        if not path2:
            self.advance(c,return_trip[0]);return finish('access_blocked',objective=oid)
        back2=self.path(mask2,path2[-1],path2[0]);assert back2
        self.api.ecology._move_subject(c,'actor',recipient,site);self.move(c,recipient,site,path2);stage('Brileta/Caerness: investigator movement',dict(path=path2,site=site,return_path=back2))
        assert val(c,'select current_location_id from actors where id=?',(recipient,))==site
        seed=int(sha(dump(dict(run=run,actor=recipient,tick=self.clock(c),objective=oid,site=site)))[:8],16)
        state={'epoch':self.clock(c),'worldSeed':seed,'entities':{str(recipient):{'properties':{},'tags':[]}}}
        check={'type':'check','roll':{'type':'dice','equation':'1d20+3'},'dc':{'type':'literal','value':dc},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}}
        outcome=self.api.evaluate_action(state,check,self.api.make_context(state,str(recipient),seed));passed=outcome['degree']=='success'
        ck=dict(seed=seed,roll=outcome['roll'],degree=outcome['degree'],dc=dc,location=site,tick=self.clock(c));c.execute('insert into explore_checks values(?,?,?)',(run,oid,dump(ck)));stage('Loom: on-site verification challenge',ck)
        if passed:
            observed2=self.perceive(c,run,recipient,site,layout,path2,'verification')
            actual=observed2[target]['coords'];correct=actual==coords
            eid,belief=self.publish_evidence(c,claim,dict(evidence_kind='direct_observation',summary=f'Observed room {site}:{target} at {actual}',polarity='supports' if correct else 'contradicts',reliability=1.,source_actor_id=recipient,location_id=site,available_from_day=day),recipient,dict(received_day=day,access_kind='observed',reason='on_site_verification'))
            br2=belief.as_dict()
            c.execute('update explore_objectives set status=? where id=?',('confirmed' if correct else 'contradicted',oid))
            stage('One Sim/Caerness: verified knowledge',dict(observed=observed2,actual=actual,reported=coords,belief=br2,evidence=eid))
            # Corrected firsthand map is a separate artifact; the original report remains immutable.
            m2,coords2=self.map(run,recipient,target,actual,100,'verified')
            c.execute('insert into explore_maps values(?,?,?,?,?,?,?,?,?)',(m2,run,recipient,site,target,'firsthand_verified',dump(coords2),100,rid))
            v=self.memory(c,recipient,source,correct)
            c.execute('insert into explore_learning values(?,?,?,?,?,?,?)',(run,recipient,source,oid,v,int(correct),eid));stage('Maxim: source reliability feedback',dict(previous=prev,value=v,correct=correct))
        self.move(c,recipient,site,back2);self.api.ecology._move_subject(c,'actor',recipient,parent);c.execute('delete from explore_position where actor=?',(recipient,));self.advance(c,return_trip[0])
        if not passed:return finish('challenge_failed',objective=oid,check=ck)
        return finish('confirmed' if correct else 'contradicted',objective=oid,claim=claim,reported=coords,actual=actual,belief=br2,source_value=v,previous_source_value=prev,report_confidence=confidence,check=ck)

    def retry(self,c,run,oid,dc=12,close=False,rest=False):
        req=dict(retry=oid,dc=dc,close=close,rest=rest)
        old=row(c,'select request,result from explore_runs where id=?',(run,))
        if old:
            if old[0]!=dump(req):raise ValueError('Run identity reused with different parameters')
            return json.loads(old[1])
        original=row(c,'select r.source,r.recipient,r.site from explore_runs r join explore_objectives o on o.run=r.id where o.id=?',(oid,))
        if not original:raise ValueError('Unknown objective')
        source,recipient,site=original;tick=self.clock(c)
        c.execute('insert into explore_runs values(?,?,?,?,?,?,null)',(run,source,recipient,site,dump(req),tick))
        def stage(name,payload):
            seq=val(c,'select count(*) from explore_stages where run=?',(run,))
            c.execute('insert into explore_stages values(?,?,?,?)',(run,seq,name,dump(payload)))
        def finish(status,**more):
            result=dict(run=run,status=status,tick_before=tick,tick_after=self.clock(c),**more)
            c.execute('update explore_runs set result=? where id=?',(dump(result),run));return result
        stage('Resume persisted objective',{'objective':oid})
        return self.verify_objective(c,run,source,recipient,site,oid,dc,close,rest,stage,finish)

def main():
    p=argparse.ArgumentParser();p.add_argument('--sources',required=True);p.add_argument('--db',required=True);sp=p.add_subparsers(dest='cmd',required=True)
    i=sp.add_parser('init');i.add_argument('--base',required=True)
    r=sp.add_parser('run');r.add_argument('id');r.add_argument('--skill',type=int,default=100);r.add_argument('--dc',type=int,default=12);r.add_argument('--room',type=int,default=0);r.add_argument('--close',action='store_true');r.add_argument('--rest',action='store_true')
    t=sp.add_parser('retry');t.add_argument('id');t.add_argument('objective');t.add_argument('--dc',type=int,default=12);t.add_argument('--close',action='store_true');t.add_argument('--rest',action='store_true')
    sp.add_parser('verify')
    a=p.parse_args();L=Loop(a.sources)
    if a.cmd!='init' and Path(a.db).exists():
        with connect(a.db) as c:
            if row(c,"select 1 from sqlite_master where name='sched_config'"):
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
if __name__=='__main__':main()


def start_expedition(c,ecology,actors,target,metadata):
    """Start native travel plans without independently advancing the world clock."""
    if not c.in_transaction:raise ValueError('Expedition requires an active transaction')
    if not actors or len(set(actors))!=len(actors):raise ValueError('Invalid expedition roster')
    for actor in actors:
        origin=val(c,'select current_location_id from actors where id=?',(actor,))
        if not ecology.find_route_path(c,origin,target):raise ValueError('No expedition route')
    return {actor:ecology.start_travel(c,'actor',actor,target,metadata=metadata) for actor in actors}


def expedition_progress(c,plans):
    """Read actual travel progress; never manufacture arrival."""
    rows=[dict(row(c,'select * from travel_plans where id=?',(pid,))) for pid in plans.values()]
    return {'plans':rows,'arrived':all(r['status']=='arrived' for r in rows)}


def expedition_role_checks(api,actors,roles,dc,seed):
    """Recovered complementary expedition roles using native Loom checks."""
    from .characters import capacity_check
    if not actors:raise ValueError('Empty expedition')
    checks={}
    for role,bonuses in roles.items():
        actor=max(actors,key=lambda a:bonuses[a])
        result=capacity_check(api,actor,bonuses[actor],dc,seed)
        checks[role]={'actor':actor,'roll':result['roll'],'degree':result['degree']}
    return dict(checks=checks,success=all(x['degree']=='success' for x in checks.values()))


def visible_path_objects(split,rooms,objects,path):
    """Recover One Sim sight-limited object discovery from actual traversed cells.

    rooms maps room IDs to geometry; objects maps object IDs to room IDs.
    Caller supplies the validated layout and actual movement trace.
    """
    visited=set()
    for x,y in path:
        for rid,g in rooms.items():
            if g['x']<=x<g['x']+g['w'] and g['y']<=y<g['y']+g['h']:
                visited.add(rid)
    seen=set()
    table={'sight':{rid:[] for rid in rooms},'earshot':{}}
    for room in sorted(visited):
        seen.update(split(list(objects),room,objects,table)[0])
    return dict(rooms=sorted(visited),objects=sorted(seen))


def record_path_knowledge(c,actor,receipt,site,tick,layout_hash,objects,visible):
    """Persist only the objects observed on an actual movement trace."""
    if not c.in_transaction:raise ValueError('Observation requires an active transaction')
    c.execute('create table if not exists path_object_knowledge(actor integer references actors(id),receipt text,site integer references locations(id),object_id text,tick integer,layout_hash text,payload text not null,primary key(actor,receipt,object_id))')
    results=[]
    for oid in sorted(set(visible)):
        payload=dump(objects[oid])
        key=(actor,receipt,str(oid))
        old=row(c,'select site,tick,layout_hash,payload from path_object_knowledge where actor=? and receipt=? and object_id=?',key)
        if old:
            if tuple(old)!=(site,tick,layout_hash,payload):raise ValueError('Observation receipt reused with different evidence')
        else:
            c.execute('insert into path_object_knowledge values(?,?,?,?,?,?,?)',(actor,receipt,site,str(oid),tick,layout_hash,payload))
        results.append(oid)
    return results
