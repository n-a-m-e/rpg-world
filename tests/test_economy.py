"""Routine economy verification."""
from rpg_world.characters import actor_memory_record, persist_memory
from tests.scenarios import scenario_command
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace as N
from rpg_world.economy import (
    AccountOperations, native_stock_quantity, offer_and_dispatch_trade,
    create_dispatch_trade, transfer_cash, write_action_economy_journal, local_market_lot,
    local_actor_sellers, procurement_balances, historical_need_world, historical_market_stat,
    reserve_procurement, reject_reservation_conflicts, persist_reservations,
    restore_reservations, expire_reservations,
)
from rpg_world.supply import RegionalSupplyOperations
from rpg_world.state import connect, digest, dump, val, sha
from types import ModuleType
from enum import Enum
from unittest.mock import patch
from rpg_world.economy import historical_procurement_world, historical_procurement_observation
from types import SimpleNamespace
from unittest.mock import Mock
from rpg_world.economy import fulfil_historical_procurement
from rpg_world.economy import dispatch_trade
from rpg_world.economy import verify_procurement_ledger
import contextlib
import types
from rpg_world.economy import historical_reservation_probe
from tests.scenarios.procurement import dispatch as trade_dispatch, finish
from tempfile import TemporaryDirectory
from tests.scenarios.meal_execution import planned_purchase,reload_planned_purchase,unified_meal,reload_unified_meal,initialize_motivation,project_motivation
from tests.scenarios.procurement import council_settlement,need_projection
from tests.scenarios.movement import exit_site
import io
from rpg_world import economy
from rpg_world.supply import SupplyScheduler
from rpg_world.state import gameplay_digest

# Economy audit pass85
class AccountingAudit(unittest.TestCase):
    def test_native_stock_scope_and_missing_conventions(self):
        with connect(':memory:') as c:
            c.executescript("""
            create table civilian_enterprises(id integer primary key,cash real,location_id integer);
            insert into civilian_enterprises values(1,7,5),(2,0,5);
            create table commercial_stock(enterprise_id integer,good_id integer,location_id integer,quantity real);
            insert into commercial_stock values(1,2,5,4),(1,2,6,1.5),(1,3,5,99);
            create table sched_accounts(actor integer,enterprise integer,food_good integer);
            insert into sched_accounts values(142,1,2),(645,2,2);
            """)
            before=digest(c)
            self.assertEqual(native_stock_quantity(c,1,2),5.5)
            self.assertEqual(native_stock_quantity(c,1,2,location=5),4)
            self.assertEqual(native_stock_quantity(c,1,2,location=None),0)
            self.assertEqual(native_stock_quantity(c,2,2),0)
            with self.assertRaises(ValueError):procurement_balances(c,[1])
            self.assertEqual(AccountOperations().accounts(c)[142],
                             dict(enterprise=1,good=2,food=4,cash=7,location=5))
            self.assertEqual(digest(c),before)

    def test_native_dispatch_preserves_offer_awareness_and_shipment_result(self):
        with connect(':memory:') as c:
            c.execute('create table merchant_trade_contracts(id integer primary key,status text)')
            calls=[]
            class Merchant:
                shipment=None
                def create_trade_offer(self,c,*args,**kw):calls.append(('offer',args,kw));return 12
                def observe_trade_offer(self,c,*args):calls.append(('observe',args))
                def create_trade_contract(self,c,*args,**kw):
                    calls.append(('contract',args,kw))
                    return c.execute("insert into merchant_trade_contracts(status) values('accepted')").lastrowid
                def dispatch_trade_contract(self,c,cid):
                    calls.append(('dispatch',cid))
                    c.execute('update merchant_trade_contracts set status=? where id=?',
                              ('in_transit' if self.shipment else 'fulfilled',cid))
                    return self.shipment
            m=Merchant()
            cid=offer_and_dispatch_trade(c,m,1,2,8,2,2,offer_metadata={'source':'local'},
                 contract_metadata={'receipt':'a'},observer=645,require_local=True)
            self.assertEqual(cid,1)
            self.assertEqual(calls,[('offer',(1,8,2,2),{'metadata':{'source':'local'}}),
                ('observe',(2,645,12)),('contract',(2,12,2),{'metadata':{'receipt':'a'}}),('dispatch',1)])
            calls.clear()
            self.assertEqual(offer_and_dispatch_trade(c,m,1,2,8,3,4),2)
            self.assertEqual(calls,[('offer',(1,8,3,4.0),{}),('contract',(2,12,3),{}),('dispatch',2)])
            calls.clear();m.shipment=77
            self.assertEqual(create_dispatch_trade(c,m,2,12,4,due_day=33,metadata={'route':'regional'}),(3,77))
            self.assertEqual(calls,[('contract',(2,12,4),{'due_day':33,'metadata':{'route':'regional'}}),('dispatch',3)])
            calls.clear();before=digest(c)
            for quantity in (0,-1,float('inf'),float('nan')):
                with self.assertRaises(ValueError):offer_and_dispatch_trade(c,m,1,2,8,quantity,2)
            self.assertEqual(calls,[]);self.assertEqual(digest(c),before)
            c.execute('savepoint local_check')
            with self.assertRaises(AssertionError):
                offer_and_dispatch_trade(c,m,1,2,8,2,2,observer=645,require_local=True)
            c.execute('rollback to local_check');c.execute('release local_check')
            self.assertEqual(digest(c),before)

    def test_local_food_selection_respects_actual_location_and_reserved_stock(self):
        with connect(':memory:') as c:
            c.executescript("""
            create table actors(id integer primary key,current_location_id integer,status text);
            insert into actors values(142,5,'active'),(645,5,'active'),(700,6,'active');
            create table civilian_enterprises(id integer primary key,cash real,location_id integer,status text);
            insert into civilian_enterprises values(11,1,5,'active'),(12,2,5,'strained'),(13,3,6,'active'),
                (14,4,5,'closed'),(15,5,5,'active'),(16,6,5,'active');
            create table commercial_stock(id integer primary key,enterprise_id integer,good_id integer,location_id integer,quantity real);
            insert into commercial_stock values(20,11,2,5,3),(21,12,2,5,3.5),(22,13,2,6,8),(23,14,2,5,20),(24,15,2,5,1),(25,16,2,5,9);
            create table sched_accounts(actor integer,enterprise integer,food_good integer);
            insert into sched_accounts values(645,16,2);
            create table explore_minds(actor integer,payload text);
            insert into explore_minds values(645,'{"needs":{"hunger":100}}');
            """)
            accounts={645:dict(enterprise=16,good=2,cash=4,food=0,location=5),
                      142:dict(enterprise=99,good=2,cash=0,food=3,location=5),
                      700:dict(enterprise=98,good=2,cash=0,food=4,location=5)}
            s=RegionalSupplyOperations.__new__(RegionalSupplyOperations)
            s.accounts=lambda c:accounts
            s.market_filter=lambda:'and e.id not in (11)'
            self.assertEqual(list(local_actor_sellers(c,645,5,accounts)),[142])
            self.assertFalse(s.no_local_seller(c,645))
            self.assertEqual(local_market_lot(c,5,2,s.market_filter()),
                             {'enterprise':12,'native_cash':2.0,'native_food':3.5,'stock_id':21})
            self.assertEqual(s.delivery_offer(c,645),
                             {'seller':12,'stock':21,'quantity':2,'price':2,'total':4,
                              'seller_quantity':3.5,'seller_cash':2.0,'location':5})
            c.execute('update actors set current_location_id=6 where id=142')
            c.execute('delete from commercial_stock where enterprise_id=12')
            self.assertTrue(s.no_local_seller(c,645))
            self.assertIsNone(s.delivery_offer(c,645))

    def test_journal_keeps_genesis_gaps_and_nontransfer_events(self):
        @dataclass
        class Entry:
            kind:str
            qty:int
        with connect(':memory:') as c:
            c.execute('create table sched_economy_journal(action text,seq integer,payload text,primary key(action,seq))')
            ledger=N(journal=[Entry('genesis',10),Entry('transfer',2),Entry('genesis',5),Entry('consume',1)])
            c.execute('begin')
            write_action_economy_journal(c,'meal',ledger)
            self.assertEqual([(s,json.loads(p)) for s,p in c.execute('select seq,payload from sched_economy_journal order by seq')],
                             [(1,{'kind':'transfer','qty':2}),(3,{'kind':'consume','qty':1})])
            c.rollback()
            self.assertEqual(val(c,'select count(*) from sched_economy_journal'),0)

    def test_cash_transfer_missing_recipient_or_nonfinite_amount_does_not_debit(self):
        with connect(':memory:') as c:
            c.executescript("""
            create table civilian_enterprises(id integer primary key,cash real,updated_day integer);
            insert into civilian_enterprises values(1,10.5,2),(2,0,2);
            create table commercial_cash_transfers(day integer,from_enterprise_id integer,to_enterprise_id integer,
                amount real,transfer_kind text,trade_contract_id integer,metadata_json text);
            """)
            before=digest(c)
            for target,amount in ((99,2),(2,float('inf')),(2,float('nan'))):
                with self.assertRaises(AssertionError):transfer_cash(c,3,1,target,amount,'test',{})
                self.assertEqual(digest(c),before)
            transfer_cash(c,3,1,2,2.5,'test',{'x':1},contract=33)
            self.assertEqual([tuple(r) for r in c.execute('select cash,updated_day from civilian_enterprises')],[(8.0,3),(2.5,3)])
            self.assertEqual(tuple(c.execute('select * from commercial_cash_transfers').fetchone()),
                             (3,1,2,2.5,'test',33,dump({'x':1})))
            c.rollback();self.assertEqual(digest(c),before)

    def test_historical_need_projection_encoding_and_price(self):
        balance={'1':{'coin':2,'food':4}}
        npc=[N(id='1')];A=N(FOOD='food');P=N(MERCHANT='merchant')
        stats=[historical_market_stat(A,3,2)]
        world=historical_need_world(npc,stats,'ledger','tracker',balance,10,3,A,P)
        self.assertIs(world.stats,stats)
        self.assertIs(world.npcs_in_order(),npc)
        self.assertEqual(world.stats[0].market['food'].unfilled,2)
        self.assertEqual(world.unit_price('food'),3)
        self.assertEqual(world.config.contracts.deadline_days,7)
        self.assertEqual(world.state_hash(),sha(json.dumps(balance,sort_keys=True).encode()))
        self.assertEqual(world.ledger,'ledger')


@dataclass
class Economy:
    positions:dict=field(default_factory=dict)
    holdings:dict=field(default_factory=dict)
    reservations:dict=field(default_factory=dict)


class ReservationAudit(unittest.TestCase):
    def test_reservation_optional_checkpoint_and_expiry(self):
        e=Economy(holdings={'lot':{'quantity':10}},reservations={'b':{'end':49},'a':{'end':49},'c':{'end':50}})
        with connect(':memory:') as c:
            self.assertEqual(restore_reservations(c,Economy,48),Economy())
            with self.assertRaises(ValueError):persist_reservations(c,e,48)
            c.execute('begin')
            persist_reservations(c,e,48);c.commit()
            before=digest(c)
            self.assertEqual(restore_reservations(c,Economy,48),e)
            with self.assertRaises(ValueError):restore_reservations(c,Economy,47)
            restored=restore_reservations(c,Economy,49)
            self.assertEqual(expire_reservations(restored,49),['a','b'])
            self.assertEqual(list(restored.reservations),['c'])
            c.execute('begin')
            with self.assertRaises(ValueError):persist_reservations(c,restored,47)
            persist_reservations(c,restored,49)
            self.assertEqual(restore_reservations(c,Economy,49),restored)
            c.rollback();self.assertEqual(digest(c),before)
            c.execute("update procurement_reservations set payload='{}'")
            with self.assertRaises(ValueError):restore_reservations(c,Economy,49)
            corrupted=digest(c)
            with self.assertRaises(ValueError):persist_reservations(c,restored,49)
            self.assertEqual(digest(c),corrupted)

    def test_staged_reservation_failure_does_not_leak_and_detects_corruption(self):
        e=Economy()
        class Conflict(Exception):pass
        def operate(e,actor,process,tick,request):
            if request['terms']['kind']=='stock':raise Conflict('stock')
            e.reservations[process]=request['terms']
        with self.assertRaises(Conflict):reserve_procurement(e,operate,645,'p','lot',2,48,49)
        self.assertEqual(e.reservations,{})
        with self.assertRaises(ValueError):reserve_procurement(e,operate,645,'p','lot',float('nan'),48,49)
        def corrupt(e,*args):
            e.reservations['leaked']={};raise Conflict('wrong')
        with self.assertRaises(AssertionError):
            reject_reservation_conflicts(e,corrupt,Conflict,645,'p',48,49,[('time','645',1)])

    def test_candidate_reservation_reload_in_fresh_process(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);p=root/'sources/replan/popsim-main/src/popsim';p.mkdir(parents=True)
            (p/'__init__.py').write_text('')
            (p/'resources.py').write_text("""from dataclasses import dataclass,field
@dataclass
class Economy:
    positions:dict=field(default_factory=dict)
    holdings:dict=field(default_factory=dict)
    reservations:dict=field(default_factory=dict)
""")
            (p/'primitives.py').write_text("""class DomainConflict(Exception):pass
def available(e,key):
    return e.holdings[key]['quantity']-sum(r['quantity'] for r in e.reservations.values() if r['kind']=='stock' and r['target']==key)
def operate(e,actor,process,tick,request):
    t=request['terms']
    if t['kind']=='time' and any(r['kind']=='time' and r['target']==t['target'] for r in e.reservations.values()):
        raise DomainConflict('busy')
    if t['kind']=='stock' and available(e,t['target'])<t['quantity']:
        raise DomainConflict('stock reserved')
    e.reservations[process+':'+t['kind']]=dict(t)
""")
            base=root/'base.db'
            with connect(base) as c:
                c.executescript("""
                create table explore_clock(id integer primary key,tick integer);insert into explore_clock values(1,14544);
                create table actors(id integer primary key,current_location_id integer);insert into actors values(645,7);
                create table commercial_stock(enterprise_id integer,good_id integer,quantity integer);
                insert into commercial_stock values(113,2,12);
                """)
                before=digest(c)
            script=scenario_command('contract_board_replay')
            out=root/'result'
            proc=subprocess.run([*script,'--source-root',str(root/'sources'),'--output',str(out),
                                 '--database',str(base),'--profile','reservation-restore'],capture_output=True,text=True,timeout=20)
            self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
            result=json.loads((out/'results.json').read_text())
            self.assertEqual(result['conflicts'],['busy','stock reserved'])
            self.assertEqual((result['stock'],result['reserved'],result['available']),(12,2,10))
            with connect(base) as c:self.assertEqual(digest(c),before)
            with connect(out/'world.db') as c:
                self.assertEqual(val(c,'select tick from procurement_reservations'),303*48)
                self.assertGreater(result['snapshot_bytes'],0)

class CompetitiveProcurementAudit(unittest.TestCase):
    def test_procurement_stable_ties_and_isolated_score_context(self):
        from rpg_world.characters import procurement_candidates
        ch={'needs':{'hunger':60},'activity_preferences':{'work':0,'family_duty':50}}
        seen=[]
        def score(character,world,action):
            if action['name']=='quest':
                self.assertEqual(character['activity_preferences']['work'],50)
                seen.append(world.get('seen',False));world['seen']=True
                return 10
            seen.append(world.get('seen',False));return 5
        runtime=N(score_action=score)
        world={'day':4,'hour':10}
        candidates=[(645,ch,.5),(140,ch,.5)]
        result=procurement_candidates(runtime,world,candidates)
        self.assertEqual(result['winner'],140)
        self.assertEqual(result['candidates'][0],{'actor':645,'scores':{'quest':10,'family':5},'choice':'quest'})
        self.assertEqual(seen,[False]*4)
        self.assertEqual(world,{'day':4,'hour':10})
        self.assertEqual(ch['activity_preferences']['work'],0)
        self.assertEqual(procurement_candidates(runtime,{},candidates)['winner'],140)
        self.assertIsNone(procurement_candidates(runtime,{},[])['winner'])

    def test_competitive_proposal_is_not_native_acceptance_or_settlement(self):
        from rpg_world.economy import competitive_procurement, project_ledger_purchase
        with connect(':memory:') as c:
            c.execute('create table evidence(value integer)')
            calls=[]
            def create(c,*a,**kw):
                calls.append(('draft',a,kw));c.execute('insert into evidence values(1)');return 5
            def term(c,*a,**kw):calls.append(('term',a,kw))
            def present(c,pid):calls.append(('present',pid));return 6
            service=N(create_proposal=create,add_term=term,present_proposal=present)
            with self.assertRaises(ValueError):competitive_procurement(c,service,142,645,'C-1',3,9,'food')
            c.execute('begin')
            self.assertIsNone(competitive_procurement(c,service,142,None,'C-1',3,9,'food'))
            result=competitive_procurement(c,service,142,645,'C-1',3,9,'food')
            self.assertEqual(result,{'proposal':5,'interaction':6,'actor':645})
            self.assertEqual(calls,[('draft',(142,'commission','trade','Competitive procurement C-1'),
                {'target_actor_id':645,'metadata':{'external_contract':'C-1','quantity':3,'reward':9}}),
                ('term',(5,'supply_commitment'),{'value':{'quantity':3,'good':'food','external_contract':'C-1'}}),
                ('present',5)])
            c.rollback();self.assertEqual(val(c,'select count(*) from evidence'),0)
            journal=[]
            ledger=N(transfer=lambda *args,**kw:journal.append((args,kw)))
            project_ledger_purchase(ledger,N(COIN='coin',FOOD='food'),'b','s',3,9,tick=7,reason='test')
            self.assertEqual(journal,[(('b','s','coin',9),{'tick':7,'reason':'test'}),
                                      (('s','b','food',3),{'tick':7,'reason':'test'})])

# Historical procurement
class ProcurementAsset(Enum):
    FOOD='food'
    COIN='coin'
class ProcurementLedger:
    def __init__(self): self.accounts={}; self.sealed=False
    def open_account(self,i,b): self.accounts[i]=b
    def seal(self): self.sealed=True
class Tracker:
    def update(self,w): self.last=w.tick
@dataclass
class Report:
    generated:int=0
class Board:
    def generate(self,w,report): report.generated=w.stats[-1].market[ProcurementAsset.FOOD].unfilled

class HistoricalProcurementTest(unittest.TestCase):
    def test_projection_and_observations(self):
        modules={}
        for name,attrs in {
            'questless.contracts.needs':dict(NeedTracker=Tracker),
            'questless.contracts.engine':dict(ContractBoard=Board,ContractTickReport=Report),
            'questless.contracts.validation':dict(check_board=lambda w,b: self.assertEqual(w.needs.last,w.tick)),
            'questless.sim.ledger':dict(Asset=ProcurementAsset,Ledger=ProcurementLedger),
            'questless.sim.entities':dict(ESCROW='escrow',TOWN='town',OUTSIDE='outside',Profession=N(MERCHANT='merchant')),
        }.items():
            modules[name]=ModuleType(name); vars(modules[name]).update(attrs)
        before={'1':{'food':9,'coin':0},'2':{'food':1,'coin':6}}
        with patch.dict('sys.modules',modules):
            w,b,t,l,n=historical_procurement_world(before,['1','2'],2,4)
            self.assertTrue(l.sealed)
            self.assertEqual(l.accounts['2'][ProcurementAsset.COIN],6)
            self.assertEqual(w.config.contracts.deadline_days,7)
            for tick,blocked,expected in [(4,False,0),(5,True,3)]:
                self.assertEqual(historical_procurement_observation(w,b,t,n,['1','2'],2,tick,before,blocked),{'generated':expected})
            self.assertEqual(len(w.stats),6)
            self.assertEqual(n[1].history[-1].unmet[ProcurementAsset.FOOD],5)
            self.assertEqual(n[0].history[-1].unmet[ProcurementAsset.FOOD],0)
            self.assertEqual(before['2'],{'food':1,'coin':6})

# Procurement fulfilment
class FulfilmentTests(unittest.TestCase):
    def test_order_and_identity(self):
        world, contract = object(), SimpleNamespace(id='C-1')
        calls = Mock()
        fulfil_historical_procurement(world, calls.board, contract, '87', calls.check)
        from unittest.mock import call
        self.assertEqual(calls.mock_calls, [call.board.fulfil(world, 'C-1', '87'), call.check(world, calls.board)])
    def test_failure_does_not_validate(self):
        board, check = Mock(), Mock()
        board.fulfil.side_effect = ValueError('not accepted')
        with self.assertRaises(ValueError):
            fulfil_historical_procurement(object(), board, SimpleNamespace(id='C-1'), '87', check)
        check.assert_not_called()
    def test_validation_failure_propagates(self):
        board, check = Mock(), Mock(side_effect=AssertionError('invalid board'))
        with self.assertRaises(AssertionError):
            fulfil_historical_procurement(object(), board, SimpleNamespace(id='C-1'), '87', check)
        board.fulfil.assert_called_once()

# Procurement helpers
class ProcurementTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.executescript('create table civilian_enterprises(id integer primary key,cash); create table commercial_stock(enterprise_id,good_id,quantity); create table merchant_trade_contracts(id,status); insert into civilian_enterprises values(1,10.5),(2,20); insert into commercial_stock values(1,2,2.5),(1,2,1),(1,3,99);')
    def test_exact_whole_unit_balances(self):
        before=digest(self.c)
        with self.assertRaises(ValueError):procurement_balances(self.c,[1])
        self.assertEqual(digest(self.c),before)
        self.assertEqual(procurement_balances(self.c,[2]),{'2':{'coin':20,'food':0}})
        self.c.execute('update civilian_enterprises set cash=10 where id=1')
        self.c.execute('update commercial_stock set quantity=3 where enterprise_id=1 and quantity=2.5')
        self.assertEqual(procurement_balances(self.c,[1]),{'1':{'coin':10,'food':4}})
    def test_settlement(self):
        class Merchant:
            def create_trade_contract(self,c,buyer,offer,quantity,metadata):
                self.args=(buyer,offer,quantity,metadata);c.execute("insert into merchant_trade_contracts values(1,'pending')");return 1
            def dispatch_trade_contract(self,c,cid):c.execute("update merchant_trade_contracts set status='fulfilled' where id=?",(cid,))
        m=Merchant();self.assertEqual(dispatch_trade(self.c,m,2,3,4,metadata={'x':1}),1);self.assertEqual(m.args,(2,3,4,{'x':1}));self.c.rollback();self.assertEqual(self.c.execute('select count(*) from merchant_trade_contracts').fetchone()[0],0)
    def test_unfulfilled(self):
        class Merchant:
            def create_trade_contract(self,c,*args,**kwargs):c.execute("insert into merchant_trade_contracts values(1,'pending')");return 1
            def dispatch_trade_contract(self,c,cid):pass
        with self.assertRaises(AssertionError):dispatch_trade(self.c,Merchant(),2,3,4,metadata={})

# Procurement ledger
class LedgerTests(unittest.TestCase):
    def test_matching_and_mismatching(self):
        balances={'1':{'coin':3,'food':4},'2':{'coin':7,'food':0}}
        class Ledger:
            def balance(self,i,k):return balances[i][k]
        ledger=Ledger()
        verify_procurement_ledger(balances,ledger,str,[1,2])
        verify_procurement_ledger(balances,ledger,str,['1','2'])
        with self.assertRaises(AssertionError):
            verify_procurement_ledger({'1':{'coin':4,'food':4},'2':{'coin':6,'food':0}},ledger,str,[1,2])
        with self.assertRaises(AssertionError):
            verify_procurement_ledger({'1':balances['1']},ledger,str,[1,2])

# Reservation reload profiles
ROOT=Path(__file__).resolve().parents[1]


class ReservationProfilesTests(unittest.TestCase):
    def test_shared_reservation_probe_contract(self):
        class Economy:
            def __init__(self):self.positions={};self.holdings={};self.reservations={}
        class DomainConflict(Exception):pass
        calls=[]
        def available(e,key):
            return e.holdings[key]['quantity']-sum(v['quantity'] for v in e.reservations.values() if v['target']==key)
        def operate(e,actor,process,tick,action):
            terms=action['terms'];calls.append((actor,process,tick,action))
            assert action['kind']=='reserve' and action['version']==1 and terms['start']==tick and terms['end']==tick+1
            if terms['kind']=='time':
                if any(v['kind']=='time' and v['target']==terms['target'] for v in e.reservations.values()):raise DomainConflict('busy')
            elif available(e,terms['target'])<terms['quantity']:raise DomainConflict('stock reserved')
            e.reservations[(process,terms['kind'])]=dict(terms)
        resources=types.ModuleType('popsim.resources');resources.Economy=Economy
        primitives=types.ModuleType('popsim.primitives');primitives.operate=operate;primitives.DomainConflict=DomainConflict;primitives.available=available
        package=types.ModuleType('popsim');package.__path__=[]
        with patch.dict(sys.modules,{'popsim':package,'popsim.resources':resources,'popsim.primitives':primitives}):
            with contextlib.closing(sqlite3.connect(':memory:')) as c:
                c.executescript('create table actors(id integer primary key,current_location_id integer); insert into actors values(645,10); create table civilian_enterprises(id integer primary key,location_id integer); insert into civilian_enterprises values(114,10);')
                h=digest(c);ct=types.SimpleNamespace(id='C-0001',qty=2);before={'113':{'food':12}}
                e1,r1=historical_reservation_probe(c,645,113,114,ct,303,before)
                tick=14544
                # Independent expectations for the two successful reservations and
                # the two rejected competing operations, including their envelopes.
                time_terms=dict(kind='time',target='645',quantity=1,start=tick,end=tick+1)
                stock_terms=dict(kind='stock',target='food:113',quantity=2,start=tick,end=tick+1)
                reservations={('C-0001','time'):time_terms,('C-0001','stock'):stock_terms}
                self.assertEqual(vars(e1),dict(positions={'645':{'node':'10'}},
                    holdings={'food:113':dict(id='food:113',owner='645',quantity=12,
                        resource='food',location='10',carrier=None)},reservations=reservations))
                self.assertEqual(r1,dict(actor=645,tick=tick,reservations=reservations,
                    rejected=['busy','stock reserved']))
                self.assertEqual(calls,[
                    ('645','C-0001',tick,dict(kind='reserve',version=1,terms=time_terms)),
                    ('645','C-0001',tick,dict(kind='reserve',version=1,terms=stock_terms)),
                    ('645','competing',tick,dict(kind='reserve',version=1,terms=time_terms)),
                    ('645','competing',tick,dict(kind='reserve',version=1,terms={**stock_terms,'quantity':12})),
                ])
                self.assertEqual(r1['rejected'],['busy','stock reserved']);self.assertEqual(available(e1,'food:113'),10);self.assertEqual(digest(c),h)
                c.execute('update actors set current_location_id=11')
                with self.assertRaises(AssertionError):historical_reservation_probe(c,645,113,114,ct,303,before)
                c.execute('update actors set current_location_id=10')
                def corrupt(e,actor,process,tick,action):
                    if process=='competing':
                        e.reservations['corrupt']={};raise DomainConflict('leaked state')
                    operate(e,actor,process,tick,action)
                primitives.operate=corrupt
                with self.assertRaises(AssertionError):historical_reservation_probe(c,645,113,114,ct,303,before)



@dataclass
class BoardEvidence:
    source: str


@dataclass
class BoardProvenance:
    chain: tuple


@dataclass
class BoardContract:
    id: str
    kind: str
    status: str
    good: str
    dedup_key: tuple
    provenance: BoardProvenance
    closed_tick: int


def work_board_adapter():
    from rpg_world.economy import WorkScheduler
    scheduler=WorkScheduler.__new__(WorkScheduler)
    scheduler.Board=lambda:N(contracts={},cooldowns={},next_id=1)
    scheduler.Contract=BoardContract
    scheduler.Evidence=BoardEvidence
    scheduler.Provenance=BoardProvenance
    from enum import StrEnum
    scheduler.Kind=StrEnum('Kind',{'WORK':'work'})
    scheduler.Status=StrEnum('Status',{'FULFILLED':'fulfilled','OPEN':'open'})
    scheduler.Asset=StrEnum('Asset',{'FOOD':'food'})
    return scheduler


def board_schema(c):
    c.executescript('create table work_contracts(id text primary key,payload text not null);'
                    'create table work_cooldowns(key text primary key,until_day integer not null);')


def board_fixture(c):
    scheduler=work_board_adapter()
    board=scheduler.Board()
    board.contracts['C-0001']=BoardContract('C-0001',scheduler.Kind.WORK,scheduler.Status.FULFILLED,
        scheduler.Asset.FOOD,('job','food'),BoardProvenance((BoardEvidence('native'),)),303)
    board.cooldowns[('job','food')]=304
    scheduler.save(c,board)
    return scheduler


class NativeBoardPersistenceTests(unittest.TestCase):
    def test_fresh_process_reload_invariants(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'world.db'
            with contextlib.closing(connect(path)) as c,c:
                board_schema(c);board_fixture(c)
            original=path.read_bytes()
            script="""from tests.test_economy import work_board_adapter
from rpg_world.state import connect,dump
from dataclasses import asdict
import sys
with connect(sys.argv[1]) as c:
    b=work_board_adapter().board(c)
    print(dump(dict(contract=asdict(b.contracts['C-0001']),next_id=b.next_id,cooldown=b.cooldowns[('job','food')])))
"""
            result=json.loads(subprocess.check_output([sys.executable,'-c',script,str(path)],text=True,cwd=ROOT))
            self.assertEqual(result['next_id'],2)
            self.assertEqual(result['cooldown'],304)
            self.assertEqual(result['contract']['status'],'fulfilled')
            self.assertEqual(result['contract']['closed_tick'],303)
            self.assertEqual(result['contract']['provenance']['chain'],[{'source':'native'}])
            self.assertEqual(path.read_bytes(),original)

    def test_reload_rejects_invalid_native_contract(self):
        with connect(':memory:') as c:
            board_schema(c);scheduler=board_fixture(c);c.commit()
            original=digest(c)
            for key,value in [('id','C-0099'),('status','invalid'),('provenance',{}),('kind','invalid'),('good','invalid')]:
                with self.subTest(key=key):
                    c.execute('begin')
                    raw=json.loads(c.execute('select payload from work_contracts').fetchone()[0])
                    raw[key]=value
                    c.execute('update work_contracts set payload=?',(dump(raw),))
                    with self.assertRaises((ValueError,KeyError)):scheduler.board(c)
                    c.rollback();self.assertEqual(digest(c),original)

    def test_malformed_board_payload_rejected(self):
        with connect(':memory:') as c:
            board_schema(c);scheduler=board_fixture(c)
            c.execute("update work_contracts set payload='not a JSON contract'")
            before=digest(c)
            with self.assertRaises(json.JSONDecodeError):scheduler.board(c)
            self.assertEqual(digest(c),before)

    def test_native_board_rollback_restores_contract_and_cooldown(self):
        with connect(':memory:') as c:
            board_schema(c);scheduler=board_fixture(c);c.commit()
            before=digest(c)
            c.execute('begin')
            board=scheduler.board(c)
            board.contracts['C-0001'].closed_tick=304
            board.cooldowns[('job','food')]=305
            scheduler.save(c,board)
            self.assertNotEqual(digest(c),before)
            c.rollback()
            self.assertEqual(digest(c),before)
            self.assertEqual(scheduler.board(c).contracts['C-0001'].closed_tick,303)
            self.assertEqual(scheduler.board(c).cooldowns[('job','food')],304)

# Trade preferences
class TradeTests(unittest.TestCase):
    def test_dispatch_order_and_status(self):
        with sqlite3.connect(':memory:') as c:
            c.execute('create table merchant_trade_contracts(id,status)')
            calls=[]
            def create(conn,buyer,offer,quantity):
                calls.append((buyer,offer,quantity));conn.execute("insert into merchant_trade_contracts values(1,'created')");return 1
            def send(conn,contract):
                calls.append(contract);conn.execute("update merchant_trade_contracts set status='dispatched' where id=?",(contract,))
            m=SimpleNamespace(create_trade_contract=create,dispatch_trade_contract=send)
            self.assertEqual(trade_dispatch(m,c,108,2,5),'dispatched')
            self.assertEqual(calls,[(108,2,5),1])
            c.rollback();self.assertEqual(c.execute('select count(*) from merchant_trade_contracts').fetchone()[0],0)
    def test_native_batch(self):
        with sqlite3.connect(':memory:') as c:
            c.execute('create table clock(day)');c.execute('insert into clock values(4)');c.commit()
            sim=SimpleNamespace(advance_connection=lambda conn,n:conn.execute('update clock set day=day+?',(n,)),current_day=lambda conn:conn.execute('select day from clock').fetchone()[0])
            self.assertEqual(finish(c,sim),dict(day=11,integrity='ok',fk=0))
            c.rollback();self.assertEqual(sim.current_day(c),4)

# Unified economy exit profiles
SCENARIO_ROOT=Path(__file__).resolve().parents[1]/'tests/scenarios'
VAL=N(POSITIVE='positive')
SIM=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0])
HEALTH=N(build_health_packet=lambda c,a:{'functional_capacity':79.6})

class Memory:
    def load(self,p,apply_decay):
        assert not apply_decay
        self.data=json.loads(Path(p).read_text())
    def observe(self,**kw):
        self.data[kw['event_signature']]=.72
        return N(predicted_value=.72)
    def get_links_for_event(self,key):return [N(predicted_value=self.data[key])]
    def save(self,p,overwrite):Path(p).write_text(json.dumps(self.data,sort_keys=True))

def person(actor):return dict(condition={},preferences={},competencies={'recipes':{}},routine={})
def view(actor,d,condition,vals,*rest):
    assert actor=='142' and all(v['tick']==d and v['source']=='Caerness projection' for v in vals.values())
    return N(condition=dict(condition),vals={k:v['value'] for k,v in vals.items()})
class Planner:
    def choose(self,v):
        assert v.condition['health']==80
        recipe='prepare' if v.vals['food'] else 'purchase' if v.vals['shop_stock'] else 'wait'
        return {'selected':{'steps':[{'recipe':recipe}]}}
def expand(v,i,step,h):
    assert step['recipe']=='prepare' and h==3
    return {'food':v.vals['food']-1,'nourishment':v.condition['nourishment']+20},None
def score(ch,w,a):return dict(score=ch['activity_preferences'][a['action_type']])

def create(c,buyer,offer,qty,metadata=None):
    return c.execute("insert into merchant_trade_contracts(buyer,offer,quantity,status,metadata) values(?,?,?,'pending',?)",(buyer,offer,qty,json.dumps(metadata))).lastrowid
def dispatch(c,cid):
    buyer,offer,qty=c.execute('select buyer,offer,quantity from merchant_trade_contracts where id=?',(cid,)).fetchone()
    seller,price=c.execute('select seller,unit_price from merchant_trade_offers where id=?',(offer,)).fetchone()
    c.execute('update civilian_enterprises set cash=cash+? where id=?',(qty*price,seller))
    c.execute('update civilian_enterprises set cash=cash-? where id=?',(qty*price,buyer))
    c.execute('update commercial_stock set quantity=quantity-? where enterprise_id=? and good_id=2',(qty,seller))
    c.execute('update commercial_stock set quantity=quantity+? where enterprise_id=? and good_id=2',(qty,buyer))
    c.execute("update merchant_trade_contracts set status='fulfilled' where id=?",(cid,))
    c.execute("insert into enterprise_accounts values('merchant_contract',?,'variable audit time')",(cid,))
MERCHANT=N(create_trade_contract=create,dispatch_trade_contract=dispatch)
AGRI=N(_stock_upsert=lambda c,b,l,g,q,d:c.execute('update commercial_stock set quantity=quantity+? where enterprise_id=? and good_id=?',(q,b,g)))

class Asset(Enum):
    COIN='coin'
    FOOD='food'
class Ledger:
    def __init__(self):self.accounts={}
    def open_account(self,k,v):self.accounts[k]=dict(v)
    def seal(self):pass
    def transfer(self,a,b,asset,q,**kw):
        self.accounts[a][asset]-=q;self.accounts[b][asset]+=q
    def balance(self,a,k):return self.accounts[a].get(k,0)

def fixture(c):
    c.executescript("""
    create table calendar(day);insert into calendar values(302);
    create table actors(id primary key,current_location_id);insert into actors values(142,5),(645,5);
    create table civilian_enterprises(id primary key,cash,owner_actor_id);insert into civilian_enterprises values(113,4,645),(114,12,142);
    create table commercial_stock(enterprise_id,good_id,quantity);insert into commercial_stock values(113,2,18),(114,2,2);
    create table merchant_trade_offers(id primary key,seller,unit_price);insert into merchant_trade_offers values(1,113,2);
    create table merchant_trade_contracts(id integer primary key,buyer,offer,quantity,status,metadata);
    create table enterprise_accounts(source_kind,source_id,created_at);
    create table integration_checkpoint(payload text not null); create table explore_memory(actor integer primary key,memory blob not null,sha256 text not null);
    create table integration_receipts(event_key primary key,day,result);
    """)
    b=b'{"purchase:294":0.57}'
    s=dict(day=302,location=5,trade_fixture=[113,114,1],current_projection={'plan_status':'ready'})
    c.execute('insert into integration_checkpoint values(?)',(json.dumps(s),));persist_memory(c,142,b);c.commit()

class EconomyProfiles(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close);fixture(self.c)

    def test_procurement_learning_updates_only_the_seller(self):
        from tests.scenarios.procurement import procurement_learning
        c=self.c
        class SupplierMemory(Memory):
            def __init__(self):self.data={}
        before=digest(c);investigator=actor_memory_record(c,142)
        c.execute('begin immediate')
        result=procurement_learning(c,113,302,'C-0001',SupplierMemory,VAL)
        self.assertEqual(result,{'learning':.72,'memory_owner':645})
        self.assertEqual(json.loads(actor_memory_record(c,645)[0]),{'procurement:C-0001':.72})
        self.assertEqual(actor_memory_record(c,142),investigator)
        c.rollback();self.assertEqual(digest(c),before)
        self.assertIsNone(actor_memory_record(c,645,required=False))
        with self.assertRaisesRegex(ValueError,'Missing memory for actor 645'):
            actor_memory_record(c,645)
        persist_memory(c,645,b'{"prior":0.4}')
        c.commit();before=digest(c)
        with self.assertRaises(AssertionError),c:
            c.execute('update explore_memory set sha256="bad" where actor=645')
            procurement_learning(c,113,302,'C-0001',SupplierMemory,VAL)
        self.assertEqual(digest(c),before)

    def test_plan_purchase_then_prepare_and_unavailable(self):
        c=self.c
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            for branch in ('available','unavailable'):
                c.execute('begin immediate')
                r=planned_purchase(c,branch,SIM,MERCHANT,HEALTH,Memory,VAL,score,Planner,view,person,lambda *a:a,p)
                reload_planned_purchase(c,r,SIM,Memory,p)
                if branch=='available':
                    self.assertEqual(r['before'],[{'recipe':'purchase'}]);self.assertEqual(r['after'],[{'recipe':'prepare'}])
                    self.assertEqual(r['final'],[8,8,16,4]);self.assertEqual(r['expectation'],.72)
                else:
                    self.assertIsNone(r['contract']);self.assertEqual(r['final'],[4,12,0,2])
                    self.assertIsNone(r['expectation'])
                self.assertEqual(sum(r['initial'][:2]),sum(r['final'][:2]))
                self.assertEqual(sum(r['initial'][2:]),sum(r['final'][2:]))
                c.rollback()

    def test_unified_meal_updates_same_state_and_reloads(self):
        with TemporaryDirectory() as tmp:
            c=self.c;p=Path(tmp)
            with c:
                c.execute('begin immediate')
                r=unified_meal(c,SIM,HEALTH,AGRI,Memory,VAL,Planner,view,expand,lambda x:x,person,lambda *a:a,p)
            reload_unified_meal(c,r,SIM,Memory,p)
            self.assertEqual((r['stock_before'],r['stock_after'],r['supplier_stock']),(2,1,18))
            self.assertEqual(r['condition']['nourishment'],55);self.assertEqual(r['cash'],[4,12])
            self.assertEqual(r['learning'],.72)
            self.assertEqual(c.execute('select day from calendar').fetchone()[0],302)
            self.assertNotIn('current_projection',json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]))
            self.assertEqual(c.execute('select event_key from integration_receipts').fetchone()[0],'meal:301:142')

    def test_motivation_is_projection_not_persistent_drift(self):
        c=self.c
        with c:initialize_motivation(c,SIM.current_day)
        before=digest(c)
        def awake(ch,h):self.assertEqual(h,4);ch['needs'].update(hunger=88,fatigue=65)
        def sleep(ch,h):self.assertEqual(h,8);ch['needs'].update(hunger=96,fatigue=0)
        r=project_motivation(c,score,awake,sleep)
        self.assertTrue(r['projection_only']);self.assertEqual(r['initial']['hunger'],80)
        self.assertEqual(r['after']['hunger'],96);self.assertEqual(digest(c),before)

    def test_settlement_and_readonly_need_projection(self):
        c=self.c
        for approved in (True,False):
            c.execute('begin immediate')
            r=council_settlement(c,approved,SIM,MERCHANT,Ledger,Asset,lambda ids,votes:'adopted' if votes[0]=='yes' else 'rejected')
            self.assertEqual(r['quantity'],3 if approved else 0)
            self.assertEqual(r['after']['114'],dict(coin=6,food=5) if approved else dict(coin=12,food=2))
            before=digest(c)
            self.assertIsNone(council_settlement(c,approved,SIM,MERCHANT,Ledger,Asset,lambda *a:self.fail('duplicate vote')))
            self.assertEqual(digest(c),before)
            observed=[]
            class Tracker:
                poverty_days={}
                def update(self,w):
                    npc=w.npcs_in_order()[0];r=npc.history[0]
                    observed.append(r.unmet[Asset.FOOD])
                    assert w.ledger.balance('114',Asset.FOOD)==(5 if approved else 2)
                def persistent(self,w):return []
            x=need_projection(c,Tracker,Ledger,Asset,object,lambda w,b:None,'escrow',SIM.current_day)
            self.assertEqual(x['gap'],0 if approved else 3);self.assertEqual(observed,[x['gap']])
            self.assertEqual(digest(c),before);c.rollback()

    def test_settlement_actual_process_crash_replay(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'source.db'
            with sqlite3.connect(source) as c:fixture(c)
            original=source.read_bytes()
            for name in ('engine','questless/src/questless','questless/src/questless/sim'):
                d=p/name;d.mkdir(parents=True,exist_ok=True);(d/'__init__.py').touch()
            (p/'engine/db.py').write_text('import sqlite3,os\ndef connect():return sqlite3.connect(os.environ["CAERNESS_DB_PATH"])\n')
            (p/'engine/simulation.py').write_text('def current_day(c):return c.execute("select day from calendar").fetchone()[0]\n')
            # Reuse the exact synthetic operations from this test, not native engine code.
            import inspect
            (p/'engine/merchant.py').write_text('import json\n'+inspect.getsource(create)+inspect.getsource(dispatch)+
                '\ncreate_trade_contract=create\ndispatch_trade_contract=dispatch\n')
            (p/'questless/src/questless/sim/ledger.py').write_text('from enum import Enum\n'+inspect.getsource(Asset)+inspect.getsource(Ledger))
            worker=p/'vote.py';worker.write_text('import sys,json\nassert sys.argv[1]=="vote"\nprint(json.dumps("adopted" if sys.argv[5]=="yes" else "rejected"))\n')
            dest=p/'out'
            r=subprocess.run([*scenario_command('quest_lifecycle'),'settlement','--fixtures',str(p),'--questless',str(p/'questless'),
                 '--caerness',str(p),'--database',str(source),'--output',str(dest),'--worker',str(worker)],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            result=json.loads((dest/'results.json').read_text())
            self.assertTrue(result['rollback'] and result['full_sql_equal'] and result['duplicate_noop'])
            self.assertEqual(result['continuous'],result['recovered'])
            self.assertEqual(result['continuous']['quantity'],3);self.assertEqual(result['rejected']['quantity'],0)
            self.assertEqual(source.read_bytes(),original)
            with sqlite3.connect(dest/'recovered.db') as c:
                self.assertEqual(c.execute('select created_at from enterprise_accounts').fetchone()[0],'campaign-day-302')

    def test_motivation_fresh_process_cli(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'source.db'
            with sqlite3.connect(source) as c:fixture(c)
            original=source.read_bytes()
            for name in ('aevum','aevum/character','aevum/axiom'):
                d=p/name;d.mkdir(parents=True,exist_ok=True);(d/'__init__.py').touch()
            (p/'aevum/character/decision.py').write_text('def score_self_directed_action(ch,w,a):return {"score":ch["activity_preferences"][a["action_type"]]}\n')
            (p/'aevum/axiom/resolution.py').write_text(
                'def apply_awake_need_drift(ch,h):assert h==4;ch["needs"].update(hunger=88,fatigue=65)\n'
                'def apply_sleep_need_recovery(ch,h):assert h==8;ch["needs"].update(hunger=96,fatigue=0)\n')
            (p/'engine').mkdir();(p/'engine/__init__.py').touch()
            (p/'engine/simulation.py').write_text('def current_day(c):return c.execute("select day from calendar").fetchone()[0]\n')
            dest=p/'out'
            r=subprocess.run([sys.executable,str(SCENARIO_ROOT/'meal_execution.py'),'--profile','motivation','--database',str(source),
                '--output',str(dest),'--source',str(p)],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            report=json.loads((dest/'results.json').read_text())
            self.assertEqual(report['after']['hunger'],96);self.assertTrue(report['projection_only'])
            with sqlite3.connect(dest/'world.db') as c:
                tick=c.execute('select tick from explore_clock').fetchone()[0]
                snapshot=c.execute('select payload from explore_minds where actor=645').fetchone()[0]
                self.assertEqual(tick,302*48)
                self.assertEqual(json.loads(snapshot)['needs']['hunger'],80)
            self.assertEqual(source.read_bytes(),original)

    def test_council_rejects_native_mismatch_and_rolls_back(self):
        c=self.c;before=digest(c)
        def bad_dispatch(c,cid):
            dispatch(c,cid);c.execute('update commercial_stock set quantity=quantity+1 where enterprise_id=114')
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate')
            council_settlement(c,True,SIM,N(create_trade_contract=create,dispatch_trade_contract=bad_dispatch),Ledger,Asset,lambda *a:'adopted')
        self.assertEqual(digest(c),before)


def exit_fixture(c):
    c.executescript("""
    create table actors(id primary key,current_location_id);insert into actors values(142,134);
    create table calendar(day);insert into calendar values(302);
    create table locations(id primary key,notes);
    create table integration_position(actor_id primary key,site_id,x,y,day);insert into integration_position values(142,134,19,20,302);
    create table integration_checkpoint(payload text not null);
    """)
    layout=json.dumps({'tiles':[[8]*30 for _ in range(30)],'rooms':[]})
    c.execute('insert into locations values(134,?)',(layout,))
    s=dict(location=134,exploration=dict(actor=142,site=134,parent=5,layout_hash=sha(layout)),
           current_projection=dict(locations=[134],interior_position=[19,20]))
    c.execute('insert into integration_checkpoint values(?)',(json.dumps(s),));c.commit()

class ExitProfiles(unittest.TestCase):
    def test_exit_path_invalid_rollback(self):
        with sqlite3.connect(':memory:') as c:
            exit_fixture(c);before=digest(c)
            ecology=N(_move_subject=lambda c,k,a,l:c.execute('update actors set current_location_id=? where id=?',(l,a)))
            with self.assertRaises(AssertionError),c:
                c.execute('begin immediate')
                exit_site(c,ecology,lambda *a:[(19,21)]*7+[(19,28)],lambda c:302)
            self.assertEqual(digest(c),before)

    def test_actual_exit_process_crash_and_recovery(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'source.db'
            with sqlite3.connect(source) as c:exit_fixture(c)
            before=source.read_bytes()
            for name in ('engine','brileta','brileta/util'):
                d=p/name;d.mkdir(parents=True,exist_ok=True);(d/'__init__.py').touch()
            (p/'engine/db.py').write_text('import sqlite3,os\ndef connect():return sqlite3.connect(os.environ["CAERNESS_DB_PATH"])\n')
            (p/'engine/simulation.py').write_text('def current_day(c):return c.execute("select day from calendar").fetchone()[0]\n')
            (p/'engine/ecology.py').write_text('def _move_subject(c,k,a,l):c.execute("update actors set current_location_id=? where id=?",(l,a))\n')
            (p/'brileta/util/pathfinding.py').write_text('def _astar(m,a,b):return [(19,y) for y in range(21,29)]\n')
            dest=p/'out'
            r=subprocess.run([*scenario_command('movement_profiles'),'--profile','exit','--database',str(source),
                '--output',str(dest),'--caerness-source',str(p),'--brileta-source',str(p)],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            result=json.loads((dest/'results.json').read_text())
            self.assertTrue(result['rollback'] and result['full_sql_dump_equal'] and result['duplicate_noop'])
            self.assertEqual(len(result['exit']['path']),8);self.assertEqual(source.read_bytes(),before)

# Work
class WorkMigrationTest(unittest.TestCase):
    def test_gameplay_digest_normalizes_only_historical_audit_fields(self):
        # The first four native tables were normalized by the original work
        # revision; the story revision added the two interaction tables.
        audit_tables = ('enterprise_accounts', 'events', 'world_state',
                        'process_execution_log', 'interactions', 'interaction_actions')
        tables = (*audit_tables, 'other_gameplay')
        stamp = '2026-12-23 01:02:03'
        later = '2026-12-23 05:06:07'
        with sqlite3.connect(':memory:') as c:
            for table in tables:
                c.execute(f'create table {table}(tick integer,payload text,audit text)')
                c.execute(f'insert into {table} values(?,?,?)', (40, stamp, stamp))
            c.commit()
            original_raw = digest(c)
            original_gameplay = gameplay_digest(c)
            for table in tables:
                with self.subTest(table=table):
                    c.execute('begin immediate')
                    c.execute(f'update {table} set audit=?', (later,))
                    changed = digest(c)
                    self.assertNotEqual(changed, original_raw)
                    if table in audit_tables:
                        self.assertEqual(gameplay_digest(c), original_gameplay)
                    else:
                        self.assertNotEqual(gameplay_digest(c), original_gameplay)
                    self.assertEqual(digest(c), changed)
                    c.rollback()
                    # A time-looking gameplay payload, or a tick, must not
                    # be discarded even in an audit-normalized native table.
                    for column, value in (('payload', later), ('tick', 41)):
                        c.execute('begin immediate')
                        c.execute(f'update {table} set {column}=?', (value,))
                        self.assertNotEqual(gameplay_digest(c), original_gameplay)
                        c.rollback()
                    self.assertEqual(digest(c), original_raw)

    def test_raw_budget_preserves_initial_grain_and_counts_only_allocated_supply(self):
        # Exercise the real work invariant and regional budget SQL, not
        # unrelated native board/craft/calendar validation (covered by replay).
        with sqlite3.connect(':memory:') as c:
            c.row_factory = sqlite3.Row
            c.executescript(economy.SCHEMA + """
                create table civilian_enterprises(id integer primary key,cash real);
                insert into civilian_enterprises values(1,8),(2,0);
                create table commercial_stock(enterprise_id integer,
                    good_id integer,quantity real);
                insert into commercial_stock values(1,12,8);
                insert into work_config values(1,'fixture',1,2,12,1,51,20,8);
            """)
            scheduler = SupplyScheduler.__new__(SupplyScheduler)
            scheduler.board = Mock(return_value=SimpleNamespace(
                contracts={}, live=lambda: []))
            scheduler.projection = Mock(return_value=(None, {}))
            scheduler.check_board = Mock()
            scheduler.sim = SimpleNamespace(current_day=lambda db: 2)
            with patch.object(economy.Scheduler, 'check'):
                self.assertEqual(scheduler.raw_budget(c), 8)
                before = digest(c)
                economy.WorkScheduler.check(scheduler, c)
                self.assertEqual(digest(c), before)
                for qty in (7, 9):
                    with self.subTest(raw=qty):
                        c.execute('update commercial_stock set quantity=?', (qty,))
                        before = digest(c)
                        with self.assertRaises(AssertionError):
                            economy.WorkScheduler.check(scheduler, c)
                        self.assertEqual(digest(c), before)
                c.executescript("""
                    create table supply_config(id integer);
                    create table supply_orders(quantity integer,status text);
                    insert into supply_orders values
                        (4,'allocated'),(4,'in_transit'),(4,'cancelled'),
                        (4,'lost'),(4,'quarantined');
                    update commercial_stock set quantity=12;
                """)
                before = digest(c)
                self.assertEqual(scheduler.raw_budget(c), 12)
                economy.WorkScheduler.check(scheduler, c)
                self.assertEqual(digest(c), before)
                for qty in (8, 16):
                    with self.subTest(regional_raw=qty):
                        c.execute('update commercial_stock set quantity=?', (qty,))
                        before = digest(c)
                        with self.assertRaises(AssertionError):
                            economy.WorkScheduler.check(scheduler, c)
                        self.assertEqual(digest(c), before)

    def test_work_cash_transfer_preserves_native_balance_and_metadata(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table civilian_enterprises(id integer primary key,
                    cash real, updated_day integer);
                insert into civilian_enterprises values(1,8.5,2),(2,0,2);
                create table commercial_cash_transfers(day integer,
                    from_enterprise_id integer,to_enterprise_id integer,
                    amount real,transfer_kind text,trade_contract_id integer,metadata_json text);
            """)
            c.commit()
            before = digest(c)
            for amount in (0, -1, 9):
                with self.subTest(amount=amount), self.assertRaises(AssertionError):
                    economy.transfer_cash(c, 3, 1, 2, amount, 'escrow_funded',
                                          {'questless_contract': 'C-0001'})
                self.assertEqual(digest(c), before)
            c.execute('begin immediate')
            economy.transfer_cash(c, 3, 1, 2, 4, 'escrow_funded',
                                  {'questless_contract': 'C-0001'})
            self.assertEqual(c.execute(
                'select id,cash,updated_day from civilian_enterprises order by id'
            ).fetchall(), [(1, 4.5, 3), (2, 4.0, 3)])
            self.assertEqual(c.execute(
                'select * from commercial_cash_transfers'
            ).fetchone(), (3, 1, 2, 4.0, 'escrow_funded', None,
                           dump({'questless_contract': 'C-0001'})))
            c.rollback()
            self.assertEqual(digest(c), before)

    def test_work_cli_refuses_later_layers_before_loading_engines(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'campaign.db'
            prefix = ['--sources', directory, '--db', str(path)]
            with sqlite3.connect(path) as c:
                c.execute('create table work_config(id integer)')
            for table, entrypoint in (
                ('story_config', 'python -m rpg_world.story'),
                ('supply_config', 'python -m rpg_world --layer supply'),
                ('news_config', 'python -m rpg_world --layer news'),
            ):
                with sqlite3.connect(path) as c:
                    c.execute(f'create table {table}(id integer)')
                    before = digest(c)
                for command in (['run', '--prefix', 'probe'],
                                ['step', 'probe'], ['verify']):
                    with self.subTest(table=table, command=command[0]), \
                         patch.object(economy, 'WorkScheduler') as scheduler, \
                         contextlib.redirect_stderr(io.StringIO()) as err:
                        with self.assertRaises(SystemExit) as stopped:
                            economy.main(prefix + command)
                        self.assertEqual(stopped.exception.code, 2)
                        self.assertIn(entrypoint, err.getvalue())
                        scheduler.assert_not_called()
                        with connect(path) as c:
                            self.assertEqual(digest(c), before)
                # Test the published module command with no upstream engines.
                result = subprocess.run(
                    [sys.executable, '-S', '-m', 'rpg_world.economy',
                     *prefix, 'step', 'probe'], capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn(entrypoint, result.stderr)
                with connect(path) as c:
                    self.assertEqual(digest(c), before)

if __name__ == "__main__":
    unittest.main()
