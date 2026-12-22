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
        sim=Sim(ecs=ECS(),tick=0,world_traits={'clock':{'start_hour':v['hour']}},properties={prop['id']:prop})
        out=[]
        for i,r in enumerate(layout['rooms']):
            a=evaluate_property_access(sim,v['actor'],prop,x=r['x']+1,y=r['y']+1,z=0)
            out.append({'room':i,**dataclasses.asdict(a)})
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
    else: raise ValueError(mode)

if __name__ == '__main__':
    main()
