"""Isolate upstream game packages with conflicting top-level names."""
import sys,json,dataclasses
from pathlib import Path
from types import SimpleNamespace
def source(root, pattern):
    return next(Path(root).glob(pattern))

def run_worker(root, mode, value):
    import subprocess
    from .state import dump
    return json.loads(subprocess.check_output([sys.executable, str(Path(__file__)), str(root), mode], input=dump(value), text=True))

def memory_retention_benchmark(root):
    """Replay the historical Caerness retention probe without modifying world state."""
    return run_worker(root, 'memory_retention', {
        'actor': 99, 'event': 'trade-betrayal', 'seeds': [1, 2, 3, 4, 5],
    })

def questless_harvest_benchmark(root):
    """Run isolated native harvest-shock comparison, never against campaign state."""
    return run_worker(root, 'questless_harvest_benchmark', {})

def goblets_population_benchmark(root):
    """Compare native population outcomes with and without predators in isolation."""
    return run_worker(root, 'goblets_population_benchmark', {})

def disease_progression_benchmark(root):
    """Replay the historical fictional fever scenario in an isolated worker."""
    return run_worker(root, 'disease_progression', {
        'seed': 7, 'parameters': ['fictional_fever', 1, .5, .5, .01],
        'options': {'asymptomatic_chance': 0}, 'elapsed_days': 7,
    })

def meditrader_harvest_benchmark(root):
    """Replay the native three-year harvest and market-shortage comparison."""
    return run_worker(root, 'meditrader_harvest_benchmark', {})

def life_season_benchmark(root):
    """Replay isolated native seasonal scarcity comparisons."""
    return run_worker(root, 'life_season_benchmark', {})

def item_entitlement(root, owner, context, actor):
    """Assess native item provenance and entitlement, not proof of theft."""
    return run_worker(root, 'item_entitlement', dict(owner=owner, context=context, actor=actor))

def evoforge_scarcity_benchmark(root):
    """Replay native ecological scarcity comparisons in isolation."""
    return run_worker(root, 'evoforge_scarcity_benchmark', {})

def interior_layout_benchmark(root):
    """Reproduce the historical Mornlight inn layout without modifying campaign state."""
    return run_worker(root, 'layout', {'name': 'Mornlight inn', 'seed': 42})

def one_sim_plan_benchmark(root):
    """Compare native daily intentions under wealth, connection and scarcity changes."""
    return run_worker(root, 'one_sim_plan_benchmark', {})

def worldseed_harvest_benchmark(root):
    """Compare native regional population and state hashes under food scarcity."""
    return run_worker(root, 'worldseed_harvest_benchmark', {})

def world_history_harvest_benchmark(root):
    """Compare native demographic responses and deep storage validation."""
    return run_worker(root, 'world_history_harvest_benchmark', {})

def maxim_reversal_benchmark(root):
    """Measure native causal learning before and after outcome reversal."""
    return run_worker(root, 'maxim_reversal_benchmark', {})

def metallurgy_benchmark(root):
    """Compare native smelting yield and fuel for three furnace configurations."""
    out=[]
    for name,furnace,bellows in [('pit','pit_kiln',False),('bloomery','bloomery',False),('bellows','bloomery',True)]:
        result=run_worker(root,'metallurgy',dict(intelligence=.8,conscientiousness=.8,tick=0,ore_kind='hematite',ore=5,furnace=furnace,practices=['bellows'] if bellows else []))
        assert result['ok'],result['reason']
        out.append(dict(name=name,iron=result['iron'],fuel=result['fuel'],ore=result['ore']))
    return out

def aevum_decision_benchmark(root):
    """Compare native action scores across hunger and rule obedience."""
    return run_worker(root,'aevum_decision_benchmark',{})

def espionage_pending_benchmark(root, request):
    """Check immediate mission assignment or restoration without completion."""
    return run_worker(root,'espionage_pending_benchmark',request)

def main():
    root=Path(sys.argv[1]);mode=sys.argv[2];v=json.load(sys.stdin)
    def repo(pattern): return str(source(root, pattern))
    if mode=='layout':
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
        layout=v['layout']; prop=v['prop']
        class Sim(SimpleNamespace):
            def structure_at(self,x,y,z):
                for r in layout['rooms']:
                    if r['x']<=x<r['x']+r['w'] and r['y']<=y<r['y']+r['h']:
                        return {'building_id':prop['id'],'room_kind':r['room_type'],'floor':z}
                return {}
        out=[]
        actors=v['actors'] if 'actors' in v else [v['actor']]
        for actor in actors:
            sim=Sim(ecs=ECS(),tick=0,world_traits={'clock':{'start_hour':v['hour']}},properties={prop['id']:prop})
            for i,r in enumerate(layout['rooms']):
                a=evaluate_property_access(sim,actor,prop,x=r['x']+1,y=r['y']+1,z=0)
                identity={'actor':actor} if 'actors' in v else {}
                out.append({**identity,'room':i,**dataclasses.asdict(a)})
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
        from types import SimpleNamespace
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
            out={'conflict':subject_account_conflict_read(original,other),'similarity':description_match_score(original['description'],other['description'])}
        else: raise ValueError(v['operation'])
        print(json.dumps(out))
    elif mode=='discovery':
        genesis=source(root,'genesis-*')
        sys.path.insert(0,str(genesis/'src'))
        from genesis.world.discovery import DiscoveryGraph
        from genesis.world.properties import PropertyBook
        cfg=genesis/'configs'
        graph=DiscoveryGraph.from_file(cfg/'discoveries.json',PropertyBook.from_file(cfg/'properties.json'))
        print(json.dumps(graph.match(v['materials'],v['known'])))
    elif mode=='material_aging':
        import tempfile,base64
        genesis=source(root,'genesis-engine-*')
        sys.path.insert(0,str(genesis/'runtime'))
        from engine.material_aging import MaterialAgingRegistry,save_aging_state,load_aging_state
        registry=MaterialAgingRegistry()
        sim=SimpleNamespace(_aging_registry=registry)
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            if v.get('state'):
                for name,blob in v['state'].items():
                    path=Path(name)
                    if path.is_absolute() or '..' in path.parts: raise ValueError('invalid aging state path')
                    target=folder/path
                    target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_bytes(base64.b64decode(blob))
                assert load_aging_state(sim,tmp)
                registry=sim._aging_registry
            spawned={}
            for item in v.get('spawn',[]):
                instance=registry.spawn(item['id'],item['material'],item['owner'],item['time'],item['exposure'])
                spawned[str(item['id'])]=instance.instance_id
            for practice in v.get('practices',[]):
                registry.teach_practice(practice['owner'],practice['practice'])
            registry.tick(v['time'])
            ids=list(v.get('instances',[]))+list(spawned.values())
            quality={str(i):100*registry.instance(i).integrity for i in ids}
            assert save_aging_state(sim,tmp)
            state={str(p.relative_to(folder)):base64.b64encode(p.read_bytes()).decode('ascii') for p in sorted(folder.rglob('*')) if p.is_file()}
            print(json.dumps(dict(spawned=spawned,quality=quality,state=state)))
    elif mode=='council_vote':
        sys.path.insert(0,str(source(root,'Eth*')/'src'))
        from ethosutra.institutions.grammar import tally
        ids=v['members']
        print(json.dumps(tally(SimpleNamespace(agents={i:SimpleNamespace(alive=True) for i in ids}),SimpleNamespace(members=ids,rules={'decision_rule':'majority'}),SimpleNamespace(votes=v['votes']))))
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
        import random
        sys.path.insert(0,repo('voidnodes*'))
        from engine import social
        encounters=social._load_encounters()
        key=v['encounter']
        enc=encounters[key]
        if enc['type']!='challenge':raise ValueError('Not a challenge encounter')
        random.seed(v['seed'])
        state=social.create_encounter_state(key,enc,str(v['partner']),v['partner_name'])
        char=SimpleNamespace(name=v['name'],get_skill=lambda skill:v['skills'].get(skill,0))
        game=SimpleNamespace(current_character=lambda:char,_consume_invoke_bonus=lambda **kwargs:0)
        for step in enc['steps']:social.resolve_challenge_step(game,state,'attempt')
        print(json.dumps(dict(encounter=key,steps=state['step_results'],resolution=social.get_challenge_resolution(state))))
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
        if mode=='espionage_pending_benchmark':
            if 'snapshot' in v:
                system=EspionageSystem.from_dict(v['snapshot'])
                assert system.to_dict()==v['snapshot']
            else:
                system=EspionageSystem(RNG(7))
                agent=system.recruit_spy(v['actor'],v['name'],current_tick=t)
                mission=system.assign_mission(agent.spy_id,MissionType.GATHER_INTEL,target_location=None,duration_days=7,current_tick=t,description='Investigate anonymous report '+str(v['claim']))
                assert mission is not None
            assert not system.update(0,t)
            print(json.dumps(system.to_dict(),sort_keys=True))
            return
        if 'snapshot' in v:
            system=EspionageSystem.from_dict(v['snapshot'])
            system.rng=RNG(v.get('seed',7))
            if 'rng' in v:
                def tup(x):return tuple(map(tup,x)) if isinstance(x,list) else x
                system.rng.set_state(tup(v['rng']))
        else:
            system=EspionageSystem(RNG(v['seed']))
        if 'assignment' in v:
            a=v['assignment']
            agent=system.recruit_spy(a['actor'],a['name'],current_tick=t)
            mission=system.assign_mission(agent.spy_id,MissionType.GATHER_INTEL,target_location=None,duration_days=a['duration'],current_tick=t,description='Investigate anonymous report '+str(a['claim']))
            assert mission is not None
        results=system.update(0,t)
        print(json.dumps(dict(snapshot=system.to_dict(),rng=system.rng.get_state(),results=[int(x) for x in results]),sort_keys=True))
    elif mode=='metallurgy':
        sys.path.insert(0,str(source(root,'genesis-engine-*')/'runtime'))
        from engine.metallurgy import smelt,MetallurgyState,teach_practice
        s=SimpleNamespace(agents=SimpleNamespace(intelligence=[v['intelligence']],conscientiousness=[v['conscientiousness']],culture=[0]),tick=v['tick'],_metal_state=MetallurgyState())
        for practice in v.get('practices',[]):teach_practice(s._metal_state,0,practice)
        ok,e,reason=smelt(s,0,v['ore_kind'],v['ore'],furnace=v['furnace'])
        print(json.dumps(dict(ok=ok,reason=reason,iron=e['Fe'] if ok else 0,fuel=s._metal_state.total_fuel_kg,ore=v['ore'])))
    else: raise ValueError(mode)

if __name__ == '__main__':
    main()
