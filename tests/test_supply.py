"""Dependency-free checks of historical supply migration boundaries."""
import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from rpg_world import information
from rpg_world.economy import RegionalSupplyOperations
from rpg_world.state import connect, digest, val
from tests import native_supply


class SupplyFixture(RegionalSupplyOperations):
    """SQL fixture for reconciliation; native-engine verification is separate."""
    def __init__(self):
        self.sim = SimpleNamespace(current_day=lambda c: 12)

    def cfg(self, c):
        return {'employer': 1, 'raw_good': 12}

    def supply_cfg(self, c):
        return {'receiving': 2}

    def clock(self, c):
        return 576

    def cash(self, c, enterprise):
        return val(c, 'select cash from civilian_enterprises where id=?', (enterprise,))

    def qty(self, c, enterprise, good):
        return val(c, 'select quantity from stock where enterprise=? and good=?',
                   (enterprise, good))

    def stock(self, c, enterprise, good, quantity):
        c.execute('update stock set quantity=quantity+? where enterprise=? and good=?',
                  (quantity, enterprise, good))

    def raw_available(self, c):
        return self.qty(c, 1, 12)


class SupplyMigrationTest(unittest.TestCase):
    def test_native_verifier_copies_inputs_and_preserves_report(self):
        # Test only wrapper isolation; the explicit native verifier exercises
        # the actual historical campaign, not this artificial fixture.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base, db, result = (root / name for name in
                                ('parent.db', 'supply.db', 'report.json'))
            for path, tick in ((base, 40), (db, 44)):
                with sqlite3.connect(path) as c:
                    c.execute('create table clock(tick integer)')
                    c.execute('insert into clock values(?)', (tick,))
            before = {p: p.read_bytes() for p in (base, db)}
            report = {'passed': 1, 'tests': ['wrapper fixture only']}

            def mutate_copies(args):
                for source, copy in ((base, args.base), (db, args.db)):
                    self.assertNotEqual(source, Path(copy))
                    with sqlite3.connect(copy) as c:
                        c.execute('update clock set tick=tick+1')
                return report

            with patch.object(native_supply, 'run_checks',
                              side_effect=mutate_copies) as checks, \
                 contextlib.redirect_stdout(io.StringIO()):
                native_supply.main(['--sources', directory, '--base', str(base),
                                    '--db', str(db), '--results', str(result)])
            checks.assert_called_once()
            self.assertEqual(json.loads(result.read_text()), report)
            self.assertEqual({p: p.read_bytes() for p in (base, db)}, before)

            # An alias of either input must not be opened as the output report.
            for invalid in (base, db):
                with self.subTest(invalid=invalid), \
                     patch.object(native_supply, 'run_checks') as checks, \
                     contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as stopped:
                        native_supply.main(['--sources', directory, '--base', str(base),
                                            '--db', str(db), '--results', str(invalid)])
                    self.assertEqual(stopped.exception.code, 2)
                    checks.assert_not_called()
            self.assertEqual({p: p.read_bytes() for p in (base, db)}, before)

    def make_db(self, ship, trade, paid, cash, stock):
        c = sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.row_factory = sqlite3.Row
        c.executescript("""
            create table civilian_enterprises(id integer primary key, cash real, updated_day integer);
            insert into civilian_enterprises values(1,10,10),(2,0,10);
            create table stock(enterprise integer, good integer, quantity real);
            insert into stock values(1,12,2),(2,2,0);
            create table supply_orders(contract integer, shipment integer, quantity integer,
                                       cost real, status text, allocated_tick integer);
            insert into supply_orders values(3,4,4,8,'in_transit',null);
            create table commercial_shipments(id integer, status text, arrived_day integer);
            create table merchant_trade_contracts(id integer, status text, amount_paid real);
            create table commercial_cash_transfers(day integer, from_enterprise_id integer,
                to_enterprise_id integer, amount real, transfer_kind text,
                trade_contract_id integer, metadata_json text);
            create table supply_events(tick integer, kind text, contract integer, payload text);
        """)
        c.execute('insert into commercial_shipments values (4,?,12)', (ship,))
        c.execute('insert into merchant_trade_contracts values (3,?,?)', (trade, paid))
        c.execute('update civilian_enterprises set cash=? where id=2', (cash,))
        c.execute('update stock set quantity=? where enterprise=2', (stock,))
        c.commit()
        return c

    def test_native_shipment_outcomes_preserve_cash_and_grain(self):
        s = SupplyFixture()
        for ship, trade, paid, cash, food, status, employer_raw, receiver_cash in [
            ('delivered', 'fulfilled', 8, 0, 4, 'allocated', 6, 0),
            ('cancelled', 'in_transit', 0, 8, 0, 'cancelled', 2, 0),
            ('lost', 'in_transit', 0, 8, 0, 'lost', 2, 0),
            ('delivered', 'breached', 0, 8, 4, 'quarantined', 2, 8),
            ('in_transit', 'in_transit', 0, 8, 0, 'in_transit', 2, 8),
        ]:
            with self.subTest(ship=ship, trade=trade):
                c = self.make_db(ship, trade, paid, cash, food)
                c.execute('begin immediate')
                before_cash = s.cash(c, 1) + s.cash(c, 2)
                s.collect_supply(c)
                self.assertEqual(val(c, 'select status from supply_orders'), status)
                self.assertEqual(s.raw_available(c), employer_raw)
                self.assertEqual(s.cash(c, 2), receiver_cash)
                self.assertEqual(s.cash(c, 1) + s.cash(c, 2), before_cash)
                self.assertEqual(s.qty(c, 2, 2), 0 if status == 'allocated' else food)
                if status in ('lost', 'cancelled'):
                    self.assertEqual(val(c, 'select status from merchant_trade_contracts'), 'cancelled')
                    transfer = c.execute('select * from commercial_cash_transfers').fetchone()
                    self.assertEqual(tuple(transfer)[:6], (12, 2, 1, 8, 'supply_reserve_return', 3))
                if status != 'in_transit':
                    self.assertEqual(val(c, 'select kind from supply_events'), status)
                else:
                    self.assertEqual(val(c, 'select count(*) from supply_events'), 0)
                before = digest(c)
                s.collect_supply(c)
                self.assertEqual(digest(c), before)
                c.rollback()

    def test_reject_inconsistent_paid_delivery_and_unfunded_transfer(self):
        s = SupplyFixture()
        c = self.make_db('delivered', 'fulfilled', 7, 0, 4)
        c.execute('begin immediate')
        before = digest(c)
        with self.assertRaises(AssertionError):
            s.collect_supply(c)
        with self.assertRaises(AssertionError):
            s.move_money(c, 1, 2, 11, 'supply_reserved')
        self.assertEqual(digest(c), before)
        c.rollback()

    def test_supply_cli_selects_layer_and_refuses_news_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'supply.db'
            with sqlite3.connect(path):
                pass
            prefix = ['--sources', directory, '--db', str(path)]
            with patch.object(information, 'SupplyScheduler') as supply, \
                 patch.object(information, 'NewsScheduler') as news:
                supply.return_value.summary_supply.return_value = {'layer': 'supply'}
                news.return_value.summary_news.return_value = {'layer': 'news'}
                for args, layer in [(['--layer', 'supply'], 'supply'), ([], 'news')]:
                    with contextlib.redirect_stdout(io.StringIO()) as out:
                        information.main(prefix + args + ['verify'])
                    self.assertEqual(json.loads(out.getvalue()), {'layer': layer})
                supply.return_value.verify_full.assert_called_once()
                news.return_value.verify_full.assert_called_once()
            with sqlite3.connect(path) as c:
                c.execute('create table news_config(id integer)')
                before = digest(c)
            for command in (['run', '--prefix', 'probe'], ['step', 'probe'],
                            ['view', '--actor', '1'], ['verify']):
                with self.subTest(command=command[0]), \
                     patch.object(information, 'SupplyScheduler') as supply:
                    with contextlib.redirect_stderr(io.StringIO()) as err:
                        with self.assertRaises(SystemExit) as stopped:
                            information.main(prefix + ['--layer', 'supply'] + command)
                    self.assertEqual(stopped.exception.code, 2)
                    self.assertIn('supply CLI is disabled', err.getvalue())
                    supply.assert_not_called()
                    with connect(path) as c:
                        self.assertEqual(digest(c), before)
