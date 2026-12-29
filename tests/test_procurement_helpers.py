import sqlite3, unittest
from rpg_world.economy import procurement_balances, settle_native_trade

class ProcurementTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.executescript('create table civilian_enterprises(id,cash); create table commercial_stock(enterprise_id,good_id,quantity); create table merchant_trade_contracts(id,status); insert into civilian_enterprises values(1,10.5),(2,20); insert into commercial_stock values(1,2,2.5),(1,2,1),(1,3,99);')
    def test_policies(self):
        self.assertEqual(procurement_balances(self.c,[1],policy='raw'),{'1':{'coin':10.5,'food':3.5}})
        self.assertEqual(procurement_balances(self.c,[1],policy='truncate'),{'1':{'coin':10,'food':3}})
        with self.assertRaises(ValueError):procurement_balances(self.c,[1])
        self.assertEqual(procurement_balances(self.c,[2]),{'2':{'coin':20,'food':0}})
        self.assertIsNone(procurement_balances(self.c,[2],policy='raw')['2']['food'])
    def test_settlement(self):
        class Merchant:
            def create_trade_contract(self,c,buyer,offer,quantity,metadata):
                self.args=(buyer,offer,quantity,metadata);c.execute("insert into merchant_trade_contracts values(1,'pending')");return 1
            def dispatch_trade_contract(self,c,cid):c.execute("update merchant_trade_contracts set status='fulfilled' where id=?",(cid,))
        m=Merchant();self.assertEqual(settle_native_trade(self.c,m,2,3,4,{'x':1}),1);self.assertEqual(m.args,(2,3,4,{'x':1}));self.c.rollback();self.assertEqual(self.c.execute('select count(*) from merchant_trade_contracts').fetchone()[0],0)
    def test_unfulfilled(self):
        class Merchant:
            def create_trade_contract(self,c,*args,**kwargs):c.execute("insert into merchant_trade_contracts values(1,'pending')");return 1
            def dispatch_trade_contract(self,c,cid):pass
        with self.assertRaises(AssertionError):settle_native_trade(self.c,Merchant(),2,3,4,{})
