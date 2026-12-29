"""Routine state verification."""
import json
import sqlite3
import os
import unittest
from unittest.mock import patch
from rpg_world.state import persist_checkpoint_payload, sha
from rpg_world.state import has_integration_receipt, record_integration_receipt, digest
from rpg_world.state import advance_native_day
import tempfile
from contextlib import closing
from pathlib import Path
from rpg_world.state import backup
from rpg_world.state import verify_checkpoint
import hashlib
from rpg_world.state import verify_projection_registry, assert_database_integrity, database_integrity_report, integrity
from tests.scenarios import preserve_database_path

# Checkpoint persist
class CheckpointPersistTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.execute('create table integration_checkpoint(id integer, day integer, payload text, memory blob, sha256 text)')
        self.c.executemany('insert into integration_checkpoint values (?,?,?,?,?)', [(i, 1, '{}', b'old', sha(b'old')) for i in (1,2)])
        self.c.commit()

    def test_encoding_and_scope(self):
        payload = {'z': 'é', 'a': 2}
        persist_checkpoint_payload(self.c, payload, sort_keys=True, checkpoint_id=1)
        self.assertEqual(self.c.execute('select payload from integration_checkpoint order by id').fetchall(), [(json.dumps(payload,sort_keys=True),), ('{}',)])

    def test_day_memory_and_rollback(self):
        persist_checkpoint_payload(self.c, {'day':2}, day=2, memory=b'new')
        self.assertEqual(self.c.execute('select day,memory,sha256 from integration_checkpoint').fetchall(), [(2,b'new',sha(b'new'))]*2)
        self.c.rollback()
        self.assertEqual(self.c.execute('select day,memory from integration_checkpoint').fetchall(), [(1,b'old')]*2)

    def test_default_encoding_preserves_other_fields(self):
        payload = {'z': object()}
        persist_checkpoint_payload(self.c,payload,default=str)
        self.assertEqual(self.c.execute('select day,payload,memory from integration_checkpoint').fetchall(), [(1,json.dumps(payload,default=str),b'old')]*2)

# Integration receipts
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

# Native day
class NativeDayTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.execute('create table calendar(day integer)')
        self.c.execute('insert into calendar values(10)')
        self.c.commit()
        self.calls = []
        self.events = ['native event']

    def advance_connection(self, c, n):
        self.calls.append(n)
        c.execute('update calendar set day=day+?', (n,))
        return self.events

    def current_day(self, c):
        return c.execute('select day from calendar').fetchone()[0]

    def test_events_and_single_advance(self):
        self.assertIs(advance_native_day(self,self.c,11),self.events)
        self.assertEqual(self.calls,[1])
        self.assertEqual(self.current_day(self.c),11)

    def test_mismatch_and_caller_rollback(self):
        with self.assertRaises(AssertionError):
            with self.c:
                advance_native_day(self,self.c,12)
        self.assertEqual(self.current_day(self.c),10)

    def test_no_implicit_commit(self):
        advance_native_day(self,self.c,11)
        self.c.rollback()
        self.assertEqual(self.current_day(self.c),10)

# State backup
class BackupTests(unittest.TestCase):
    def test_copy_is_independent_and_source_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'source #?.db'
            target = Path(tmp) / 'target.db'
            with closing(sqlite3.connect(source)) as conn, conn:
                conn.execute('create table sample(value)')
                conn.execute('insert into sample values (42)')
            before = source.read_bytes()
            backup(source, target)
            with closing(sqlite3.connect(target)) as conn, conn:
                self.assertEqual(conn.execute('select * from sample').fetchall(), [(42,)])
                conn.execute('delete from sample')
            self.assertEqual(source.read_bytes(), before)
            with self.assertRaises(FileExistsError):
                backup(source, target)
            with self.assertRaises(FileExistsError):
                backup(source, source)

    def test_missing_source_does_not_create_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / 'missing.db', Path(tmp) / 'target.db'
            with self.assertRaises(FileNotFoundError):
                backup(source, target)
            self.assertFalse(source.exists())
            self.assertFalse(target.exists())

# State checkpoint
class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.execute('create table integration_checkpoint(day integer,payload text,memory blob,sha256 text)')
        self.memory = b'{"saved_at":123}'
        self.c.execute('insert into integration_checkpoint values (?,?,?,?)', (308, '{"day":308}', self.memory, sha(self.memory)))

    def test_valid_read_only(self):
        before = list(self.c.iterdump())
        self.assertEqual(verify_checkpoint(self.c,308), (308, {'day':308}, self.memory))
        self.assertEqual(before,list(self.c.iterdump()))

    def test_wrong_day(self):
        with self.assertRaises(AssertionError):
            verify_checkpoint(self.c,309)

    def test_corrupt_memory(self):
        self.c.execute('update integration_checkpoint set memory=?',(b'bad',))
        with self.assertRaises(AssertionError):
            verify_checkpoint(self.c,308)

# State hashes
class StateHashes(unittest.TestCase):
    def test_hash_encodings(self):
        for value in ('', 'café', b'\x00\xff'):
            raw = value.encode() if isinstance(value, str) else value
            self.assertEqual(sha(value), hashlib.sha256(raw).hexdigest())

    def test_sql_dump(self):
        with sqlite3.connect(':memory:') as c:
            c.execute('create table t (value text)')
            c.execute('insert into t values (?)', ('café',))
            raw = '\n'.join(c.iterdump()).encode()
            self.assertEqual(digest(c), hashlib.sha256(raw).hexdigest())

    def test_projection_legacy_encoding_and_rejection(self):
        payload = {'p': {'z': 'café', 'a': 1}}
        with sqlite3.connect(':memory:') as c:
            c.execute('create table integration_projection_registry (key text, sha256 text)')
            c.execute('insert into integration_projection_registry values (?,?)', ('p', hashlib.sha256(json.dumps(payload['p'], sort_keys=True).encode()).hexdigest()))
            verify_projection_registry(c, payload)
            with self.assertRaises(AssertionError):
                verify_projection_registry(c, {'p': {'a': 2}})
            with self.assertRaises(KeyError):
                verify_projection_registry(c, {})

class SharedIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.executescript('create table parent(id primary key);'
                             'create table child(parent references parent(id));')

    def test_schema_independent_read_only(self):
        digest_before = digest(self.c)
        assert_database_integrity(self.c)
        self.assertEqual(database_integrity_report(self.c), {'integrity': 'ok', 'fk': 0})
        self.assertEqual(digest(self.c), digest_before)

    def test_foreign_key_violation_rejected(self):
        self.c.execute('insert into child values(7)')
        digest_before = digest(self.c)
        with self.assertRaises(AssertionError):
            assert_database_integrity(self.c)
        with self.assertRaises(ValueError):
            database_integrity_report(self.c)
        self.assertEqual(digest(self.c), digest_before)

    def test_integrity_failure_rejected(self):
        class CorruptDatabase:
            def execute(self, sql, args=()):
                if sql == 'pragma integrity_check':
                    return self
                raise RuntimeError('Must stop on failed integrity check')
            def fetchone(self):
                return ('corrupt',)
        with self.assertRaises(AssertionError):
            assert_database_integrity(CorruptDatabase())

    def test_campaign_specific_invariant_retained(self):
        self.c.execute('create table explore_position(actor)')
        integrity(self.c)
        self.c.execute('insert into explore_position values(1)')
        assert_database_integrity(self.c)
        with self.assertRaises(AssertionError):
            integrity(self.c)


class DatabasePathScopeTests(unittest.TestCase):
    def test_nested_scopes_restore_exact_value(self):
        key = 'CAERNESS_DB_PATH'
        with patch.dict(os.environ, {key: 'initial.db'}):
            with preserve_database_path(Path('temporary.db')):
                self.assertEqual(os.environ[key], 'temporary.db')
                with preserve_database_path():
                    os.environ[key] = 'another.db'
                self.assertEqual(os.environ[key], 'temporary.db')
            self.assertEqual(os.environ[key], 'initial.db')

    def test_missing_path_restored_on_exception(self):
        key = 'CAERNESS_DB_PATH'
        with patch.dict(os.environ):
            os.environ.pop(key, None)
            with self.assertRaisesRegex(RuntimeError, 'failed'):
                with preserve_database_path('temporary.db'):
                    self.assertEqual(os.environ[key], 'temporary.db')
                    raise RuntimeError('failed')
            self.assertNotIn(key, os.environ)


if __name__ == "__main__":
    unittest.main()
