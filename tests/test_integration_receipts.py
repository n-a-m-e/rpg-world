import sqlite3
import unittest
from rpg_world.state import has_integration_receipt, record_integration_receipt, digest

class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.execute('create table integration_receipts(event_key text primary key, day integer not null, result text not null)')
        self.c.execute('create table stock(quantity integer)')
        self.c.execute('insert into stock values(5)')
        self.c.commit()

    def test_exact_receipt_and_lookup(self):
        self.assertFalse(has_integration_receipt(self.c, 'a'))
        record_integration_receipt(self.c, 'a', 303, 'prepare')
        self.assertTrue(has_integration_receipt(self.c, 'a'))
        self.assertFalse(has_integration_receipt(self.c, 'b'))
        self.assertEqual(self.c.execute('select * from integration_receipts').fetchall(), [('a',303,'prepare')])

    def test_atomic_rollback(self):
        before = digest(self.c)
        self.c.execute('begin immediate')
        record_integration_receipt(self.c, 'a', 303, 'prepare')
        self.c.execute('update stock set quantity=4')
        self.c.rollback()
        self.assertEqual(digest(self.c), before)

    def test_duplicate_rejected_without_replacement(self):
        record_integration_receipt(self.c, 'a', 303, 'prepare')
        self.c.commit()
        before = digest(self.c)
        with self.assertRaises(sqlite3.IntegrityError):
            record_integration_receipt(self.c, 'a', 304, 'other')
        self.c.rollback()
        self.assertEqual(digest(self.c), before)
