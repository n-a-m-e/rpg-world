import unittest
from types import SimpleNamespace as N, ModuleType
from enum import Enum
from dataclasses import dataclass
from unittest.mock import patch
from rpg_world.economy import historical_procurement_world, historical_procurement_observation

class Asset(Enum):
    FOOD='food'
    COIN='coin'
class Ledger:
    def __init__(self): self.accounts={}; self.sealed=False
    def open_account(self,i,b): self.accounts[i]=b
    def seal(self): self.sealed=True
class Tracker:
    def update(self,w): self.last=w.tick
@dataclass
class Report:
    generated:int=0
class Board:
    def generate(self,w,report): report.generated=w.stats[-1].market[Asset.FOOD].unfilled

class HistoricalProcurementTest(unittest.TestCase):
    def test_projection_and_observations(self):
        modules={}
        for name,attrs in {
            'questless.contracts.needs':dict(NeedTracker=Tracker),
            'questless.contracts.engine':dict(ContractBoard=Board,ContractTickReport=Report),
            'questless.contracts.validation':dict(check_board=lambda w,b: self.assertEqual(w.needs.last,w.tick)),
            'questless.sim.ledger':dict(Asset=Asset,Ledger=Ledger),
            'questless.sim.entities':dict(ESCROW='escrow',TOWN='town',OUTSIDE='outside',Profession=N(MERCHANT='merchant')),
        }.items():
            modules[name]=ModuleType(name); vars(modules[name]).update(attrs)
        before={'1':{'food':9,'coin':0},'2':{'food':1,'coin':6}}
        with patch.dict('sys.modules',modules):
            w,b,t,l,n=historical_procurement_world(before,['1','2'],2,4)
            self.assertTrue(l.sealed)
            self.assertEqual(l.accounts['2'][Asset.COIN],6)
            self.assertEqual(w.config.contracts.deadline_days,7)
            for tick,blocked,expected in [(4,False,0),(5,True,3)]:
                self.assertEqual(historical_procurement_observation(w,b,t,n,['1','2'],2,tick,before,blocked),{'generated':expected})
            self.assertEqual(len(w.stats),6)
            self.assertEqual(n[1].history[-1].unmet[Asset.FOOD],5)
            self.assertEqual(n[0].history[-1].unmet[Asset.FOOD],0)
            self.assertEqual(before['2'],{'food':1,'coin':6})
