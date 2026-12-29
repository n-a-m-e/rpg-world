"""Isolate upstream game packages with conflicting top-level names."""
import sys,json,dataclasses
from pathlib import Path
from types import SimpleNamespace
def source(root, pattern):
    matches=sorted(p for p in Path(root).glob(pattern) if p.is_dir())
    if len(matches)!=1:raise ValueError(f'Expected one upstream checkout for {pattern}, found {len(matches)}')
    return matches[0]

def run_worker(root, mode, value):
    import subprocess
    from .state import dump
    return json.loads(subprocess.check_output([sys.executable, str(Path(__file__)), str(root), mode], input=dump(value), text=True))

def memory_retention_benchmark(root):
    """Replay the historical Caerness retention probe without modifying world state."""
    return run_worker(root, 'memory_retention', {
        'actor': 99, 'event': 'trade-betrayal', 'seeds': [1, 2, 3, 4, 5],
    })

def disease_progression_benchmark(root):
    """Replay the historical fictional fever scenario in an isolated worker."""
    return run_worker(root, 'disease_progression', {
        'seed': 7, 'parameters': ['fictional_fever', 1, .5, .5, .01],
        'options': {'asymptomatic_chance': 0}, 'elapsed_days': 7,
    })

def item_entitlement(root, owner, context, actor):
    """Assess native item provenance and entitlement, not proof of theft."""
    return run_worker(root, 'item_entitlement', dict(owner=owner, context=context, actor=actor))

def interior_layout_benchmark(root):
    """Reproduce the historical Mornlight inn layout without modifying campaign state."""
    return run_worker(root, 'layout', {'name': 'Mornlight inn', 'seed': 42})

def metallurgy_benchmark(root):
    """Compare native smelting yield and fuel for three furnace configurations."""
    out=[]
    for name,furnace,bellows in [('pit','pit_kiln',False),('bloomery','bloomery',False),('bellows','bloomery',True)]:
        result=run_worker(root,'metallurgy',dict(intelligence=.8,conscientiousness=.8,tick=0,ore_kind='hematite',ore=5,furnace=furnace,practices=['bellows'] if bellows else []))
        assert result['ok'],result['reason']
        out.append(dict(name=name,iron=result['iron'],fuel=result['fuel'],ore=result['ore']))
    return out

def material_aging_worker(v,Registry,save_state,load_state,*,sequence=False):
    """Run Genesis against an isolated temporary directory; return its actual saved bytes."""
    import tempfile,base64
    registry=Registry()
    sim=SimpleNamespace(_aging_registry=registry)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        if v.get('state'):
            for name,blob in v['state'].items():
                path=Path(name)
                if path.is_absolute() or '..' in path.parts:raise ValueError('invalid aging state path')
                target=folder/path
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(base64.b64decode(blob,validate=True))
            assert load_state(sim,tmp)
            registry=sim._aging_registry
        if v.get('inspect'):
            assert not sequence and v.get('state') and not v.get('spawn') and not v.get('practices')
            return dict(spawned={},quality={str(i):100*registry.instance(i).integrity for i in v['instances']},state=v['state'])
        spawned={}
        for item in v.get('spawn',[]):
            instance=registry.spawn(item['id'],item['material'],item['owner'],item['time'],item['exposure'])
            spawned[str(item['id'])]=instance.instance_id
        for practice in v.get('practices',[]):
            registry.teach_practice(practice['owner'],practice['practice'])
        ids=list(v.get('instances',[]))+list(spawned.values())
        times=v['times'] if sequence else [v['time']]
        assert times and all(a<=b for a,b in zip(times,times[1:]))
        results=[]
        for i,world_time in enumerate(times):
            registry.tick(world_time)
            quality={str(i):100*registry.instance(i).integrity for i in ids}
            assert save_state(sim,tmp)
            state={str(p.relative_to(folder)):base64.b64encode(p.read_bytes()).decode('ascii')
                   for p in sorted(folder.rglob('*')) if p.is_file()}
            assert state
            results.append(dict(spawned=spawned if i==0 else {},quality=quality,state=state))
        return results if sequence else results[0]


def majority_tally(tally,members,votes):
    """Run the native voting rule on an explicitly supplied member projection."""
    return tally(SimpleNamespace(agents={i:SimpleNamespace(alive=True) for i in members}),
                 SimpleNamespace(members=members,rules={'decision_rule':'majority'}),
                 SimpleNamespace(votes=votes))


def mediation_challenge(social,key,encounter,partner,partner_name,name,get_skill,seed):
    """Run the historical/native challenge through the same specialist operations."""
    import random
    if encounter['type']!='challenge':raise ValueError('Not a challenge encounter')
    random.seed(seed)
    state=social.create_encounter_state(key,encounter,str(partner),partner_name)
    character=SimpleNamespace(name=name,get_skill=get_skill)
    game=SimpleNamespace(current_character=lambda:character,_consume_invoke_bonus=lambda **kwargs:0)
    for step in encounter['steps']:social.resolve_challenge_step(game,state,'attempt')
    return dict(encounter=key,steps=state['step_results'],resolution=social.get_challenge_resolution(state))


def historical_exploration_worker(root,mode,value,extra=(),*,spy_profile='historical'):
    """Isolated legacy specialist adapters; call only in a fresh worker process."""
    import random,ast
    def G(pattern):
        return str(source(root,pattern))
    if mode=='map':
     ns=load_cartography_api(G('Adventure*'))
     obj=SimpleNamespace(world_size=100,item_type_objs={'parchment':SimpleNamespace(base_value=1),'ink':SimpleNamespace(base_value=1)},economy=SimpleNamespace(set_base_value=lambda *a:None));obj.get_map_value=lambda lvl:ns['get_map_value'](obj,lvl)
     random.seed(7); m=ns['create_map'](obj,SimpleNamespace(name='Manor',gx=20,gy=30),cartography_lvl=int(value));print(json.dumps({'recorded':[m.gx,m.gy],'correct':(m.gx,m.gy)==(20,30),'value':m.value}))
    elif mode=='spy':
     sys.path.insert(0,G('aeon-*' if spy_profile=='council' else 'aeon*'));from engine.espionage.system import EspionageSystem,MissionType;from engine.utils.rng import RNG
     s=EspionageSystem(RNG(7));a=s.recruit_spy(*((142,'Aven') if spy_profile=='council' else (99,'Investigator')),stealth=8,deception=8,perception=8);m=s.assign_mission(a.spy_id,MissionType.GATHER_INTEL,target_entity_id=140,difficulty=float(value),duration_days=7);s.update(7,604800);print(json.dumps(m.to_dict(),**({'default':str} if spy_profile=='council' else {})))
    elif mode=='social':
     sys.path.insert(0,G('voidnodes*'));from engine import social
     encs=social._load_encounters();key,enc=next((k,v) for k,v in encs.items() if v['type']=='challenge')
     print(json.dumps(mediation_challenge(social,key,enc,'140','Reeve','Investigator',lambda skill:int(value),7)))

    elif mode=='vote':
     if len(extra)!=5:raise ValueError('vote requires three member IDs and three votes')
     sys.path.insert(0,G('Eth*')+'/src')
     from ethosutra.institutions.grammar import tally
     ids=[value,*extra[:2]];votes=dict(zip(ids,extra[2:]))
     if len(set(ids))!=3:raise ValueError('Three distinct members required')
     print(json.dumps(majority_tally(tally,ids,votes)))
    else:raise ValueError(mode)


def compare_identity_accounts(original,other,similarity,conflict):
    """Compare two native subjective identity reports, not objective identity."""
    return dict(conflict=conflict(original,other),similarity=similarity(original['description'],other['description']))


def identity_transmission_series(transmit,original,source,confidence,depths,*,corruptions=None):
    """One native transmission per supplied depth; keep the source report unchanged."""
    from copy import deepcopy
    return [transmit(deepcopy(original),channel='rumor',source_eid=source,confidence=confidence,
                     propagation_depth=d,corruption_kind=(corruptions or {}).get(d,'')) for d in depths]


def load_discovery_graph(DiscoveryGraph,PropertyBook,config):
    config=Path(config)
    return DiscoveryGraph.from_file(config/'discoveries.json',PropertyBook.from_file(config/'properties.json'))


def main():
    root=Path(sys.argv[1]);mode=sys.argv[2];v=json.load(sys.stdin)
    def repo(pattern): return str(source(root, pattern))
    if mode=='historical_exploration':
        historical_exploration_worker(root,v['mode'],v['value'],v.get('extra',()),spy_profile=v.get('spy_profile','historical'))
    elif mode=='layout':
        sys.path.insert(0,repo('autonomous_world-*'))
        from game.systems.interior_gen import generate_realistic_interior
        def encode(o):
            if dataclasses.is_dataclass(o): return dataclasses.asdict(o)
            if hasattr(o,'tolist'): return o.tolist()
            return vars(o)
        print(json.dumps(generate_realistic_interior('tavern',v['name'],seed=v['seed'],num_residents=6),default=encode))
    elif mode=='access':
        sys.path.insert(0,repo('bakerrrr-*'))
        from game.property_access import evaluate_property_access
        from engine.ecs import ECS
        actors=v['actors'] if 'actors' in v else [v['actor']]
        out=property_access_matrix(v['layout'],v['prop'],actors,[v['hour']],
            evaluate_property_access,ECS,include_actor='actors' in v)
        print(json.dumps(out))
    elif mode=='memory_retention':
        sys.path.insert(0,repo('Caerness-*'))
        from engine.memory import retention_days
        print(json.dumps([retention_days(v['actor'],v['event'],seed) for seed in v['seeds']]))
    elif mode=='questless_harvest_benchmark':
        import os
        questless=source(root,'questless-*').resolve()
        sys.path.insert(0,str(questless/'src'))
        os.chdir(questless)
        from questless import Simulation
        out=[]
        for f in [1,.7,.4]:
            sim=Simulation.from_scenario('scenarios/baseline.toml')
            sim.step(14)
            if f!=1:sim.shock('site_output',f,25,'harvest shock','farms')
            sim.step(35)
            out.append([f,len(sim.contracts())])
        print(json.dumps(out))
    elif mode=='goblets_population_benchmark':
        import os
        goblets=source(root,'Agent-Based-Life-Simulator-*').resolve()
        sys.path[:0]=[str(goblets),str(goblets/'src')]
        os.chdir(goblets)
        import params
        from sim import run_headless
        out=[]
        for seed in [1,2,3]:
            for predators in [0,3]:
                r=run_headless(params.load_settings(),seed,max_ticks=600,predators=predators)
                out.append([seed,predators,r['final_alive'],r['births'],r['deaths']])
        print(json.dumps(out))
    elif mode=='meditrader_harvest_benchmark':
        import os
        import numpy as np
        meditrader=source(root,'meditrader-*').resolve()
        sys.path[:0]=[str(meditrader),str(meditrader/'src')]
        os.chdir(meditrader)
        from sim.engine import D1Config,D1Sim,V3
        out=[]
        for seed in [1,2,3]:
            for f in [1,.7,.4]:
                r=D1Sim(D1Config(seed=seed,years=3,yield_sigma=0,yield_overrides={1:f},kappa=.005,**V3)).run()
                out.append([seed,f,float(np.mean(r['ask_mean'][365:730])),float(np.sum(r['shortage'][365:730]))])
        print(json.dumps(out))
    elif mode=='life_season_benchmark':
        import os,tempfile
        life=(source(root,'Life-Game-*')/'src').resolve()
        sys.path[:0]=[str(life),str(life/'src')]
        os.chdir(life)
        from simulation import Simulation
        out=[]
        for seed in [1,2,3]:
            for f in [1,.4]:
                with tempfile.TemporaryDirectory() as d:
                    sim=Simulation(seed=seed,log_dir=d)
                    orig=sim.env.get_season_factor
                    for i in range(150):
                        if i==50:sim.env.get_season_factor=lambda t:orig(t)*f
                        sim.step()
                    out.append([seed,f,sim.summary()])
        print(json.dumps(out))
    elif mode=='item_entitlement':
        sys.path.insert(0,repo('bakerrrr-*'))
        from game.system_support.item_provenance_runtime import stamp_item_provenance,item_entitlement_for_actor
        owner,context=v['owner'],v['context']
        item={'owner_eid':owner,'owner_tag':'private' if owner else 'scene'}
        item['metadata']=stamp_item_provenance(None,item,source_context=context)
        print(json.dumps(item_entitlement_for_actor(None,v['actor'],item)))
    elif mode=='evoforge_scarcity_benchmark':
        import os
        evoforge=(source(root,'evoforge-*')/'Evoforge_v2.2').resolve()
        sys.path[:0]=[str(evoforge),str(evoforge/'src')]
        os.chdir(evoforge)
        from evoforge.config import WorldConfig
        from evoforge.world import World
        out=[]
        for seed in [1,2,3]:
            for f in [1,.4]:
                w=World(WorldConfig(width=300,height=200,initial_agents=30,initial_plants=60,max_agents=150,max_plants=300,plant_spawn_rate=1.0),seed=seed)
                for i in range(300):
                    if i==100:w.config.plant_spawn_rate*=f
                    w.step()
                out.append([seed,f,w.stats()])
        print(json.dumps(out))
    elif mode=='one_sim_plan_benchmark':
        import os
        one_sim=(source(root,'one-sim-*')/'sim').resolve()
        sys.path[:0]=[str(one_sim),str(one_sim/'src')]
        os.chdir(one_sim)
        from onesim.agent.plan import compile_day
        out=[]
        for money in [100,1000]:
            for connection in [.2,.9]:
                for scarce in [False,True]:
                    s=SimpleNamespace(id='pov',money=money,needs={'connection':connection},goals=[],scarcity=scarce)
                    p=compile_day(s,day=2,weather='clear',bonds_get=None,seed=1)
                    out.append([money,connection,scarce,p.intent_at(750),p.intent_at(1250)])
        print(json.dumps(out))
    elif mode=='worldseed_harvest_benchmark':
        import os
        worldseed=source(root,'Worldseed-*').resolve()
        sys.path[:0]=[str(worldseed),str(worldseed/'src')]
        os.chdir(worldseed)
        from worldseed.config import load_world
        from worldseed.engine import Engine,state_hash
        out=[]
        for f in [1,.7,.4]:
            s,r=load_world(Path('worlds/tabula_rasa'))
            r['build']['farm']['produces']['food']*=f
            e=Engine(r)
            initial=sum(x.population for x in s.regions.values())
            for i in range(100):s,ev,ids=e.resolve(s,[])
            out.append([f,initial,sum(x.population for x in s.regions.values()),state_hash(s)])
        print(json.dumps(out))
    elif mode=='world_history_harvest_benchmark':
        import os,tempfile
        history=source(root,'world-history-*').resolve()
        sys.path[:0]=[str(history),str(history/'src')]
        os.chdir(history)
        from worldsim.config import make_manifest
        from worldsim.storage import RunStore
        from worldsim.application import simulate
        out=[]
        for f in [1,.7,.4]:
            with tempfile.TemporaryDirectory() as d:
                with RunStore.create(d,make_manifest(seed=73,provinces=24,overrides={'food_yield':f})) as s:
                    initial=int(s.load_state().arrays['cohorts'].sum())
                    r=simulate(s,100)
                    out.append([f,initial,r['population'],s.validate(deep=True)['ok']])
        print(json.dumps(out))
    elif mode=='maxim_reversal_benchmark':
        import os
        maxim=source(root,'Maxim-*').resolve()
        sys.path[:0]=[str(maxim/'src'),str(maxim)]
        os.chdir(maxim)
        from maxim.decisions.nac import NAc
        from maxim.decisions.causal_link import Valence
        n=NAc()
        out=[]
        for i in range(40):
            for name,v in [('safe',Valence.POSITIVE if i<20 else Valence.NEGATIVE),('risky',Valence.NEGATIVE if i<20 else Valence.POSITIVE)]:
                l=n.observe(event_type='tool',event_signature=name,outcome_type='result',outcome_signature='result',outcome_valence=v,delta_seconds=1.)
                if i in [0,4,9,19,24,29,39]:out.append([i+1,name,l.predicted_value])
        print(json.dumps(out))
    elif mode=='aevum_decision_benchmark':
        sys.path.insert(0,str(source(root,'Aevum-*')/'src'))
        from aevum.character.decision import score_self_directed_action
        out=[]
        for h in [10,50,90]:
            for o in [0,100]:
                c={'needs':{'hunger':h,'family_responsibility':50,'safety':50},'traits':{'rule_obedience':o},'activity_preferences':{},'recent_actions':[]}
                acts=[{'name':'Stay safe','action_type':'rest','satisfies':{'safety':30}}, {'name':'Paid expedition','action_type':'train','satisfies':{'hunger':40},'tags':['risk']},{'name':'Help family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
                out.append([h,o,[score_self_directed_action(c,{'day':1,'hour':10},a)['score'] for a in acts]])
        print(json.dumps(out))
    elif mode=='witness':
        sys.path.insert(0,repo('bakerrrr-*'))
        from game.identity_evidence import transmitted_subject_account,description_match_score,subject_account_conflict_read
        original=v['original']
        if v['operation']=='transmit':
            out=transmitted_subject_account(original,**v['parameters'])
        elif v['operation']=='compare':
            other=v['other']
            out=compare_identity_accounts(original,other,description_match_score,subject_account_conflict_read)
        else: raise ValueError(v['operation'])
        print(json.dumps(out))
    elif mode=='discovery':
        genesis=source(root,'genesis-*')
        sys.path.insert(0,str(genesis/'src'))
        from genesis.world.discovery import DiscoveryGraph
        from genesis.world.properties import PropertyBook
        cfg=genesis/'configs'
        graph=load_discovery_graph(DiscoveryGraph,PropertyBook,cfg)
        print(json.dumps(graph.match(v['materials'],v['known'])))
    elif mode in ('material_aging','material_aging_sequence'):
        genesis=source(root,'genesis-engine-*')
        sys.path.insert(0,str(genesis/'runtime'))
        from engine.material_aging import MaterialAgingRegistry,save_aging_state,load_aging_state
        out=material_aging_worker(v,MaterialAgingRegistry,save_aging_state,load_aging_state,
                                  sequence=mode=='material_aging_sequence')
        print(json.dumps(out))
    elif mode=='council_vote':
        sys.path.insert(0,str(source(root,'Eth*')/'src'))
        from ethosutra.institutions.grammar import tally
        ids=v['members']
        print(json.dumps(majority_tally(tally,ids,v['votes'])))
    elif mode=='espionage':
        sys.path.insert(0,repo('aeon-*'))
        from engine.espionage.system import EspionageSystem,MissionType
        from engine.utils.rng import RNG
        system=EspionageSystem(RNG(v['seed']))
        agent=system.recruit_spy(v['actor'],v['name'],**v['skills'])
        mission=system.assign_mission(agent.spy_id,MissionType.GATHER_INTEL,target_entity_id=v['target'],difficulty=v['difficulty'],duration_days=v['duration'])
        system.update(v['duration'],v['duration']*86400)
        print(json.dumps(mission.to_dict(),default=str))
    elif mode=='mediation':
        sys.path.insert(0,repo('voidnodes*'))
        from engine import social
        key=v['encounter']
        print(json.dumps(mediation_challenge(social,key,social._load_encounters()[key],
            v['partner'],v['partner_name'],v['name'],lambda skill:v['skills'].get(skill,0),v['seed'])))
    elif mode=='disease_progression':
        import random
        sys.path.insert(0,repo('primordial*'))
        from systems.diseases.pathogen import Pathogen,InfectionState
        random.seed(v['seed'])
        pathogen=Pathogen(*v['parameters'],**v.get('options',{}))
        infection=InfectionState(pathogen)
        rows=[]
        for day in range(1,v['elapsed_days']+1):
            infection.advance(1)
            rows.append(dict(day=day,phase=infection.phase.name,contagious=infection.is_contagious()))
        print(json.dumps(rows))
    elif mode=='dream':
        sys.path.insert(0,str(source(root,'The-Playing-God-*')/'src'))
        from playing_god.core.world import World
        world=World(seed=v['seed'],population=2)
        target=world.agents[0]
        target.traits.update(v['traits'])
        target.stress=v['stress']
        world.day=v['day']-1
        world.create_intervention(kind='dream',target_id=target.id,theme=v['theme'],suggested_action=v['action'],strength=v['strength'])
        world.day=v['day']
        response=world.resolve_interventions()[0]
        print(json.dumps(dict(noticed=response.noticed,interpretation=response.interpretation)))
    elif mode in ('espionage_progress','espionage_pending_benchmark'):
        sys.path.insert(0,repo('aeon-*'))
        from engine.espionage.system import EspionageSystem,MissionType
        from engine.utils.rng import RNG
        t=v['tick']*1800
        pending=mode=='espionage_pending_benchmark'
        if 'snapshot' in v:
            system=EspionageSystem.from_dict(v['snapshot'])
            if pending:assert system.to_dict()==v['snapshot']
            else:
                system.rng=RNG(v.get('seed',7))
                if 'rng' in v:
                    def tup(x):return tuple(map(tup,x)) if isinstance(x,list) else x
                    system.rng.set_state(tup(v['rng']))
        else:
            system=EspionageSystem(RNG(7 if pending else v['seed']))
        assignment=({**v,'duration':7} if 'snapshot' not in v else None) if pending else v.get('assignment')
        if assignment is not None:
            a=assignment
            agent=system.recruit_spy(a['actor'],a['name'],current_tick=t)
            mission=system.assign_mission(agent.spy_id,MissionType.GATHER_INTEL,target_location=None,duration_days=a['duration'],current_tick=t,description='Investigate anonymous report '+str(a['claim']))
            assert mission is not None
        results=system.update(0,t)
        if pending:
            assert not results
            print(json.dumps(system.to_dict(),sort_keys=True))
        else:
            print(json.dumps(dict(snapshot=system.to_dict(),rng=system.rng.get_state(),results=[int(x) for x in results]),sort_keys=True))
    elif mode=='metallurgy':
        sys.path.insert(0,str(source(root,'genesis-engine-*')/'runtime'))
        from engine.metallurgy import smelt,MetallurgyState,teach_practice
        s=SimpleNamespace(agents=SimpleNamespace(intelligence=[v['intelligence']],conscientiousness=[v['conscientiousness']],culture=[0]),tick=v['tick'],_metal_state=MetallurgyState())
        for practice in v.get('practices',[]):teach_practice(s._metal_state,0,practice)
        ok,e,reason=smelt(s,0,v['ore_kind'],v['ore'],furnace=v['furnace'])
        print(json.dumps(dict(ok=ok,reason=reason,iron=e['Fe'] if ok else 0,fuel=s._metal_state.total_fuel_kg,ore=v['ore'])))
    else: raise ValueError(mode)



def historical_aeon_worker(path,snapshot,rng,tick):
    """Call an explicitly supplied trusted legacy worker in an isolated process."""
    import subprocess
    return json.loads(subprocess.check_output([sys.executable,str(Path(path).resolve(strict=True))],
        input=json.dumps(dict(snapshot=snapshot,rng=rng,tick=tick)),text=True))



def load_cartography_api(src,*,filename='upstream',insert_path=True):
    """Load the two trusted Adventure functions without importing its game loop."""
    import ast,random
    if insert_path:sys.path.insert(0,str(src))
    import items
    ns={'random':random,'items':items}
    tree=ast.parse((Path(src)/'entities.py').read_text())
    for name in ('create_map','get_map_value'):
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name)
        exec(compile(ast.Module(body=[node],type_ignores=[]),filename,'exec'),ns)
    return ns


def seeded_cartography(ns,actor,room,x,y,skill,key,*,restore_rng=True):
    """Use native Adventure map generation with an explicit deterministic identity."""
    import random
    from unittest.mock import patch
    old=random.getstate()
    random.seed(int(key,16))
    try:
        obj=SimpleNamespace(world_size=100,item_type_objs={'parchment':SimpleNamespace(base_value=1),
            'ink':SimpleNamespace(base_value=1)},economy=SimpleNamespace(set_base_value=lambda *a:None))
        obj.get_map_value=lambda lvl:ns['get_map_value'](obj,lvl)
        with patch('uuid.uuid4',return_value=SimpleNamespace(hex=key)):
            return ns['create_map'](obj,SimpleNamespace(name=room,gx=x,gy=y),creator=actor,cartography_lvl=skill)
    finally:
        if restore_rng:random.setstate(old)




def load_story_recognizer(path,*,legacy=False):
    """Load trusted Talktown recognition predicates with only print conversion."""
    import re
    path=Path(path)
    code=path.read_text()
    if legacy:
        code='\n'.join(line.replace('print ','print(',1)+')' if line.lstrip().startswith('print ') else line for line in code.splitlines())
    else:
        code=re.sub(r'(?m)^(\s*)print (.+)$',r'\1print(\2)',code)
    ns={}
    exec(compile(code,str(path),'exec'),ns)
    return ns['StoryRecognizer']



def plan_source(root,pattern,suffix,provenance):
    import re
    root=Path(root)
    matches=sorted(p for p in root.glob(pattern) if p.is_dir())
    if len(matches)!=1:raise ValueError(f'Expected one reviewed checkout for {pattern}, found {len(matches)}')
    checkout=matches[0]
    # Caller supplies reviewed checkout provenance; this is a declaration, not a tree verification.
    info=provenance.get(checkout.name,{})
    if not isinstance(info,dict) or not any(
        isinstance(info.get(key),str) and re.fullmatch(regex,info[key])
        for key,regex in [('revision',r'[0-9a-fA-F]{40}'),('sha256',r'[0-9a-fA-F]{64}')]):
        raise ValueError(f'Missing declared revision/archive SHA256 for {checkout.name}')
    if checkout.resolve().parent!=root.resolve():raise ValueError(f'Checkout escapes source root: {checkout}')
    cwd=(checkout/suffix).resolve(strict=True)
    if not cwd.is_dir() or not cwd.is_relative_to(checkout.resolve()):
        raise ValueError(f'Invalid checkout working directory: {cwd}')
    return cwd,dict(checkout=checkout.name,provenance=info,verified=False)


def worker_environment(cwd,*,category=False):
    import os
    env=os.environ.copy()
    env.update(PYTHONPATH=os.pathsep.join((str(cwd),str(cwd/'src'))),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    # No live campaign pointer inherited by isolated benchmarks.
    env.pop('CAERNESS_DB_PATH',None)
    if category:env.update(SDL_VIDEODRIVER='dummy',MPLBACKEND='Agg')
    return env


def run_bounded(command,cwd,env,timeout,stdout_path,stderr_path=None,*,input_text=None):
    """Per-job Linux process-group timeout and wait4 peak RSS, without an external shell."""
    import os,subprocess,signal,time,platform
    if not hasattr(os,'wait4') or not hasattr(os,'killpg'):
        raise RuntimeError('Per-process RSS benchmark requires a POSIX runner with wait4')
    start=time.monotonic()
    with stdout_path.open('wb') as out:
        from contextlib import ExitStack
        with ExitStack() as stack:
            err=stack.enter_context(stderr_path.open('wb')) if stderr_path else subprocess.STDOUT
            stdin=subprocess.DEVNULL
            if input_text is not None:
                import tempfile
                payload=stack.enter_context(tempfile.TemporaryFile())
                payload.write(input_text.encode());payload.seek(0);stdin=payload
            proc=subprocess.Popen(command,cwd=cwd,env=env,stdin=stdin,stdout=out,stderr=err,start_new_session=True)
            timed_out=False;status=None;usage=None
            try:
                deadline=start+timeout
                while True:
                    pid,status,usage=os.wait4(proc.pid,os.WNOHANG)
                    if pid:break
                    if time.monotonic()>=deadline:
                        timed_out=True
                        # Kill the entire group, including long-running spawned helpers.
                        try:os.killpg(proc.pid,signal.SIGKILL)
                        except ProcessLookupError:pass
                        _,status,usage=os.wait4(proc.pid,0)
                        break
                    time.sleep(.01)
                proc.returncode=os.waitstatus_to_exitcode(status)
                # No orphan helpers from a completed diagnostic may outlive it.
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
            finally:
                if proc.returncode is None:
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    _,status,usage=os.wait4(proc.pid,0)
                    proc.returncode=os.waitstatus_to_exitcode(status)
    raw_rss=usage.ru_maxrss
    # Linux and BSD report KiB; macOS reports bytes.
    rss=raw_rss/1024 if platform.system()=='Darwin' else raw_rss
    return dict(seconds=time.monotonic()-start,exit=124 if timed_out else proc.returncode,
                timed_out=timed_out,rss_kb=rss)



def archive_members(archive,name,claimed_paths):
    """Plan safe, nonoverlapping member paths before extracting anything."""
    from pathlib import PurePosixPath
    import stat
    roots=set()
    for member in archive.infolist():
        raw=member.orig_filename
        path=PurePosixPath(raw)
        # ZIP paths must use ordinary relative POSIX components.
        if (not raw or '\\' in raw or '\x00' in raw or path.is_absolute()
                or any(p in ('','.','..') for p in raw.rstrip('/').split('/'))
                or any(':' in p for p in path.parts)):
            raise ValueError('Unsafe archive member: '+raw)
        kind=stat.S_IFMT(member.external_attr>>16)
        if kind not in (0,stat.S_IFDIR,stat.S_IFREG) or (
                kind==stat.S_IFDIR and not member.is_dir()) or (
                kind==stat.S_IFREG and member.is_dir()):
            raise ValueError('Unsupported archive member type: '+raw)
        if len(path.parts)==1 and not member.is_dir():
            raise ValueError('Archive contains a root-level file: '+raw)
        root=path.parts[0];roots.add(root)
        # Track implicit parent directories as well as explicit entries.
        for parent in reversed(path.parents):
            if parent==PurePosixPath('.'):continue
            old=claimed_paths.get(parent)
            if old is not None and old!=(name,True):
                raise ValueError('Overlapping archive member: '+str(parent))
            claimed_paths[parent]=(name,True)
        old=claimed_paths.get(path)
        if old is not None and (old!=(name,True) or not member.is_dir()):
            raise ValueError('Overlapping archive member: '+str(path))
        claimed_paths[path]=(name,member.is_dir())
    if not roots:raise ValueError('Empty archive: '+name)
    return roots


def prepare_reviewed_sources(archives,destination,manifest_path):
    """Verify all historical inputs; extract only the ZIPs into a new runner."""
    import hashlib,io,os,re,platform,subprocess,zipfile
    from contextlib import ExitStack
    archives=Path(archives).resolve(strict=True)
    destination=Path(destination).resolve()
    if destination.exists():raise FileExistsError(destination)
    if destination.is_relative_to(archives):
        raise ValueError('Destination must be outside original archive directory')
    manifest=json.loads(Path(manifest_path).read_text())
    if not isinstance(manifest,dict) or not manifest:raise ValueError('Empty source manifest')
    verified={};checkouts={};claimed_paths={};zips=[]
    with ExitStack() as stack:
        for name,meta in manifest.items():
            if Path(name).name!=name or name in ('.','..') or '\\' in name:
                raise ValueError('Invalid manifest filename: '+name)
            if not re.fullmatch('[0-9a-f]{64}',meta['sha256']):
                raise ValueError('Invalid SHA256 for '+name)
            path=archives/name
            if path.resolve(strict=True).parent!=archives or not path.is_file():
                raise ValueError('Invalid source file: '+name)
            # Retain the exact verified bytes for extraction: no second read of a
            # mutable archive after its digest check.
            content=path.read_bytes();h=hashlib.sha256(content).hexdigest()
            if h!=meta['sha256']:raise ValueError('Archive hash differs: '+name)
            if len(content)!=meta['bytes']:raise ValueError('Archive size differs: '+name)
            verified[name]={'sha256':h,'bytes':len(content)}
            if name.endswith('.zip'):
                z=stack.enter_context(zipfile.ZipFile(io.BytesIO(content)))
                roots=archive_members(z,name,claimed_paths)
                for root in roots:
                    checkouts[root]={'sha256':h,'archive':name}
                zips.append(z)
        brileta=[name for name in checkouts if name.startswith('brileta-')]
        if len(brileta)!=1:raise ValueError('Expected exactly one verified Brileta checkout')
        # Avoid collisions with runner evidence files.
        if set(checkouts)&{'source-manifest.json','reviewed-sources.json','build.log','ready.json'}:
            raise ValueError('Archive collides with preparation evidence')
        destination.mkdir(parents=True,exist_ok=False)
        (destination/'source-manifest.json').write_text(json.dumps(dict(
            historical_manifest=str(Path(manifest_path).resolve()),files=verified,
            archive_hashes_verified=True,python=sys.version,platform=platform.platform()),indent=2))
        # Compatible with provenance gates in historical benchmark/replay tools.
        (destination/'reviewed-sources.json').write_text(json.dumps(checkouts,indent=2))
        for z in zips:z.extractall(destination)
    env=os.environ.copy();env.setdefault('CC','gcc');env.pop('CAERNESS_DB_PATH',None)
    command=[sys.executable,'setup.py','build_ext','--inplace']
    with (destination/'build.log').open('w') as log:
        subprocess.run(command,cwd=destination/brileta[0],env=env,stdout=log,
                       stderr=subprocess.STDOUT,check=True)
    # Never mark a failed or incomplete compilation as ready.
    ready=dict(archive_count=len(zips),verified_inputs=len(verified),checkouts=sorted(checkouts),
               brileta=brileta[0],build_exit=0,qualified=False)
    (destination/'ready.json').write_text(json.dumps(ready,indent=2))
    return ready





def object_codes_from_source(source_text):
    """Read the reviewed Autonomous World tile constants without running its game."""
    import ast
    names={'TABLE','BED','CHEST','FIREPLACE','THRONE','BOOKSHELF','BARREL','ANVIL','FORGE_FIRE','FOUNTAIN','PILLAR','ALTAR'}
    return {n.value.value:n.targets[0].id for n in ast.parse(source_text).body
            if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name)
            and n.targets[0].id in names and isinstance(n.value,ast.Constant)}


def property_access_matrix(layout,prop,actors,hours,evaluate,ECS,*,include_actor=True,include_hour=False,fresh_per_room=False):
    """Run the native property access kernel in an isolated worker.

    The historical matrix constructs a fresh ECS for each room; the existing
    exploration worker intentionally retains its per-actor instance.
    """
    class Sim(SimpleNamespace):
        def structure_at(self,x,y,z):
            for r in layout['rooms']:
                if r['x']<=x<r['x']+r['w'] and r['y']<=y<r['y']+r['h']:
                    return {'building_id':prop['id'],'room_kind':r['room_type'],'floor':z}
            return {}
    def make_sim(hour):
        return Sim(ecs=ECS(),tick=0,world_traits={'clock':{'start_hour':hour}},properties={prop['id']:prop})
    out=[]
    for hour in hours:
        for actor in actors:
            sim=None if fresh_per_room else make_sim(hour)
            for i,r in enumerate(layout['rooms']):
                if fresh_per_room:sim=make_sim(hour)
                a=evaluate(sim,actor,prop,x=r['x']+1,y=r['y']+1,z=0)
                identity={}
                if include_hour:identity['hour']=hour
                if include_actor:identity['actor']=actor
                out.append({**identity,'room':i,**dataclasses.asdict(a)})
    return out

if __name__ == '__main__':
    main()
