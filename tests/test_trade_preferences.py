import sqlite3, unittest
from types import SimpleNamespace
from migration.consolidated.trade_preferences import dispatch, finish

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
            self.assertEqual(dispatch(m,c,108,2,5),'dispatched')
            self.assertEqual(calls,[(108,2,5),1])
            c.rollback();self.assertEqual(c.execute('select count(*) from merchant_trade_contracts').fetchone()[0],0)
    def test_native_batch(self):
        with sqlite3.connect(':memory:') as c:
            c.execute('create table clock(day)');c.execute('insert into clock values(4)');c.commit()
            sim=SimpleNamespace(advance_connection=lambda conn,n:conn.execute('update clock set day=day+?',(n,)),current_day=lambda conn:conn.execute('select day from clock').fetchone()[0])
            self.assertEqual(finish(c,sim),dict(day=11,integrity='ok',fk=0))
            c.rollback();self.assertEqual(sim.current_day(c),4)
