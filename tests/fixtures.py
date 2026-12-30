"""Small shared synthetic specialist fixtures."""
import dataclasses
import json
from pathlib import Path
from types import SimpleNamespace as N

class Memory:
    def __init__(self):self.value=.5;self.history=[]
    def observe(self,*a,**kw):
        self.history.append((a,kw))
        valence=a[-2] if a else kw['outcome_valence']
        self.value=.8 if valence=='pos' else .2
        return N(predicted_value=self.value)
    def save(self,path,overwrite):Path(path).write_text(json.dumps({'value':self.value}))
    def load(self,path,apply_decay):
        assert not apply_decay
        self.value=json.loads(Path(path).read_text())['value']
    def get_links_for_event(self,key):return [N(predicted_value=self.value)]

@dataclasses.dataclass
class Cause:
    tag:str

class Quest:
    def __init__(self,fixture):
        self.f=fixture;self.day=0;self.cash=100;self.food=0;self.status='open';self.shocks=[];self.config=N(contracts=N(caravan_days=2))
        self.ct=N(id='Q1',reason='shortage',qty=4,reward=16,good='food')
    def step(self,n=1):
        for _ in range(n):
            self.day+=1
            if self.status=='accepted' and self.day>=self.arrival:
                if self.f.expire:self.status='expired'
                else:self.food=4
    def shock(self,*a):self.shocks.append(a)
    def contracts(self,status=None):
        if not self.shocks and self.day>=49:return []
        return [self.ct] if status is None or status==self.status else []
    def run_until_contract(self):self.day+=1;return 'Q1'
    def contract(self,cid):
        assert cid=='Q1';self.ct.status=self.status;return self.ct
    def accept(self,cid):self.status='accepted';self.arrival=self.day+2
    def caravan(self,good,qty):self.cash-=8
    def deliver(self,cid):
        if self.f.fail_quest:raise ValueError('fixture failed delivery')
        assert self.status=='accepted' and self.food>=4
        self.status='fulfilled';self.food-=4;self.cash+=16
    def player(self):return {'coin':self.cash,'goods':{'food':self.food}}
    def verify(self,cid):return True
    def but_for(self,cid):return [Cause('crop loss')]
    def quote(self,cid):return N(source='caravan',cost=8,profit=8)
    def save(self,path):
        Path(path).write_text(json.dumps(self.summary()))
    def summary(self):return {'state_hash':f'{self.day}:{self.status}:{self.cash}','hungry_npcs':2}
    def prices(self):return {'food':2}
    def audit(self):return {'fixture':True}


def synthetic_espionage_source(d):
    p=Path(d)/'aeon-test'/'engine';(p/'espionage').mkdir(parents=True);(p/'utils').mkdir()
    (p/'utils'/'rng.py').write_text("""class RNG:
 def __init__(self,seed):self.state=[seed]
 def set_state(self,x):self.state=list(x)
 def get_state(self):return self.state
""")
    (p/'espionage'/'system.py').write_text("""from types import SimpleNamespace as N
class MissionType:GATHER_INTEL='gather'
class EspionageSystem:
 def __init__(self,rng):self.rng=rng;self.missions={}
 @classmethod
 def from_dict(cls,x):
  s=cls(N());s.missions=x['missions'];return s
 def to_dict(self):return {'missions':self.missions}
 def recruit_spy(self,actor,name,current_tick):return N(spy_id=actor)
 def assign_mission(self,spy,kind,**kw):
  assert kind=='gather' and kw['target_location'] is None
  self.missions['1']={**kw,'target_entity_id':None,'is_active':True,'ends_tick':kw['current_tick']+kw['duration_days']*86400};return N()
 def update(self,elapsed,t):
  assert elapsed==0
  for m in self.missions.values():
   if m['is_active'] and t>=m['current_tick']+m['duration_days']*86400:
    m['is_active']=False
    self.rng.state.append(1);return [1]
  return []
""")


def seed_espionage(c,tick,snapshot,rng):
    from rpg_world.information import advance_espionage
    if not c.in_transaction:c.execute('begin')
    advance_espionage(c,lambda mode,request:dict(snapshot=snapshot,rng=rng,results=[]),tick,7)
