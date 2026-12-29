"""Shared accounting and reservation behavior; synthetic engines, not native qualification."""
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
    AccountOperations, native_stock_quantity, native_offer_trade, offer_and_dispatch_trade,
    create_dispatch_trade, transfer_cash, write_action_economy_journal, local_market_lot,
    local_actor_sellers, procurement_balances, historical_need_world, historical_market_stat,
    reserve_procurement, reject_reservation_conflicts, persist_reservations,
    restore_reservations, expire_reservations,
)
from rpg_world.supply import RegionalSupplyOperations
from rpg_world.state import connect, digest, dump, val, sha


class AccountingAudit(unittest.TestCase):
    def test_native_stock_scope_and_missing_conventions(self):
        with connect(':memory:') as c:
            c.executescript("""
            create table civilian_enterprises(id integer,cash real,location_id integer);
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
            self.assertIsNone(native_stock_quantity(c,2,2,zero_missing=False))
            self.assertEqual(procurement_balances(c,[1],policy='truncate'),{'1':{'coin':7,'food':5}})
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
            self.assertEqual(native_offer_trade(c,m,1,2,8,3,12),2)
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
            create table actors(id integer,current_location_id integer,status text);
            insert into actors values(142,5,'active'),(645,5,'active'),(700,6,'active');
            create table civilian_enterprises(id integer,cash real,location_id integer,status text);
            insert into civilian_enterprises values(11,1,5,'active'),(12,2,5,'strained'),(13,3,6,'active'),
                (14,4,5,'closed'),(15,5,5,'active'),(16,6,5,'active');
            create table commercial_stock(id integer,enterprise_id integer,good_id integer,location_id integer,quantity real);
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
            create table civilian_enterprises(id integer,cash real,updated_day integer);
            insert into civilian_enterprises values(1,10.5,2),(2,0,2);
            create table commercial_cash_transfers(day integer,from_enterprise_id integer,to_enterprise_id integer,
                amount real,transfer_kind text,trade_contract_id integer,metadata_json text);
            """)
            before=digest(c)
            for target,amount in ((99,2),(2,float('inf')),(2,float('nan'))):
                with self.assertRaises(AssertionError):transfer_cash(c,3,1,target,amount,'test',{},regional=True)
                self.assertEqual(digest(c),before)
            transfer_cash(c,3,1,2,2.5,'test',{'x':1},regional=True,contract=33)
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
                create table integration_checkpoint(day integer);insert into integration_checkpoint values(303);
                create table actors(id integer,current_location_id integer);insert into actors values(645,7);
                create table commercial_stock(enterprise_id integer,good_id integer,quantity integer);
                insert into commercial_stock values(113,2,12);
                """)
                before=digest(c)
            script=Path(__file__).resolve().parents[1]/'migration/consolidated/contract_board_replay.py'
            out=root/'result'
            proc=subprocess.run([sys.executable,str(script),'--source-root',str(root/'sources'),'--output',str(out),
                                 '--database',str(base),'--profile','reservation-restore'],capture_output=True,text=True,timeout=20)
            self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
            result=json.loads((out/'results.json').read_text())
            self.assertEqual(result['conflicts'],['busy','stock reserved'])
            self.assertEqual((result['stock'],result['reserved'],result['available']),(12,2,10))
            with connect(base) as c:self.assertEqual(digest(c),before)
            with connect(out/'world.db') as c:
                self.assertEqual(val(c,'select day from integration_popsim'),303)
                self.assertGreater(result['snapshot_bytes'],0)

class CompetitiveProcurementAudit(unittest.TestCase):
    def test_historical_ties_and_memory_fields_preserved(self):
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
        old=procurement_candidates(runtime,world,candidates,historical=True)
        self.assertEqual(old['winner'],645)
        self.assertEqual(old['candidates'][0],{'actor':645,'memory':.5,'scores':{'quest':10,'family':5},'choice':'quest'})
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
