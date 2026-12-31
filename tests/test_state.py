"""Routine state verification."""
import json
import sqlite3
import os
import unittest
from unittest.mock import patch
from rpg_world.state import sha
from tests.scenarios import persist_checkpoint_payload
from rpg_world.state import digest
from tests.scenarios import has_integration_receipt, record_integration_receipt
from rpg_world.state import advance_native_day
import tempfile
from contextlib import closing
from pathlib import Path
from rpg_world.state import backup
from tests.scenarios import checkpoint_payload
from rpg_world.characters import actor_memory_record, persist_memory
import hashlib
from rpg_world.state import assert_database_integrity, database_integrity_report, integrity
from tests.scenarios import preserve_database_path
from rpg_world.state import (actor_location, actor_mind, actor_mind_payload,
    persist_actor_mind, schema_installed, begin_layer_install)
from rpg_world.environment import current_actor_location

# Scenario reports
class ScenarioReportTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.executescript('create table integration_checkpoint(payload text not null); create table explore_memory(actor integer primary key,memory blob,sha256 text);')
        self.c.execute('insert into integration_checkpoint values(?)',('{}',))
        persist_memory(self.c,142,b'old')
        self.c.commit()

    def test_encoding_and_duplicate_rejection(self):
        payload = {'z': 'é', 'a': 2}
        persist_checkpoint_payload(self.c,payload,sort_keys=True)
        self.assertEqual(self.c.execute('select payload from integration_checkpoint').fetchone()[0],json.dumps(payload,sort_keys=True))
        self.c.execute("insert into integration_checkpoint values('{}')")
        before=digest(self.c)
        with self.assertRaisesRegex(ValueError,'exactly one'):persist_checkpoint_payload(self.c,payload)
        self.assertEqual(digest(self.c),before)

    def test_report_and_actor_memory_rollback(self):
        persist_checkpoint_payload(self.c, {'event':'prepare'})
        persist_memory(self.c,142,b'new')
        self.assertEqual(checkpoint_payload(self.c),{'event':'prepare'})
        self.assertEqual(actor_memory_record(self.c,142),(b'new',sha(b'new')))
        self.c.rollback()
        self.assertEqual(checkpoint_payload(self.c),{})
        self.assertEqual(actor_memory_record(self.c,142),(b'old',sha(b'old')))

    def test_report_encoding_preserves_actor_state(self):
        payload = {'z': object()}
        persist_checkpoint_payload(self.c,payload,default=str)
        self.assertEqual(self.c.execute('select payload from integration_checkpoint').fetchone()[0],json.dumps(payload,default=str))
        self.assertEqual(actor_memory_record(self.c,142),(b'old',sha(b'old')))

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

# Native actor state and report independence
class ActorReportTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.executescript('create table integration_checkpoint(payload text not null); create table explore_memory(actor integer primary key,memory blob,sha256 text);')
        self.memory = b'{"saved_at":123}'
        self.c.execute('insert into integration_checkpoint values (?)', ('{"event":"observed"}',))
        persist_memory(self.c,142,self.memory)

    def test_valid_read_only(self):
        before = list(self.c.iterdump())
        self.assertEqual(checkpoint_payload(self.c), {'event':'observed'})
        self.assertEqual(actor_memory_record(self.c,142),(self.memory,sha(self.memory)))
        self.assertEqual(before,list(self.c.iterdump()))

    def test_missing_report_does_not_invalidate_actor_memory(self):
        self.c.execute('delete from integration_checkpoint')
        with self.assertRaisesRegex(ValueError,'exactly one'):
            checkpoint_payload(self.c)
        self.assertEqual(actor_memory_record(self.c,142),(self.memory,sha(self.memory)))

    def test_corrupt_memory(self):
        self.c.execute('update explore_memory set memory=? where actor=142',(b'bad',))
        with self.assertRaises(AssertionError):
            actor_memory_record(self.c,142)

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

    def test_native_memory_checksums_are_actor_scoped(self):
        from rpg_world.characters import persist_memory, validate_actor_memories
        class Memory:
            def load(self, path, *, apply_decay):
                assert not apply_decay
                json.loads(Path(path).read_bytes())
        with sqlite3.connect(':memory:') as c:
            c.execute('create table explore_memory(actor integer primary key,memory blob,sha256 text)')
            for actor in (1,2):
                persist_memory(c,actor,json.dumps({'actor':actor,'label':'café'}).encode())
            c.commit()
            before=digest(c)
            records=lambda: c.execute('select actor,memory,sha256 from explore_memory order by actor').fetchall()
            self.assertEqual(validate_actor_memories(Memory,records()),[1,2])
            self.assertEqual(digest(c),before)
            c.execute('update explore_memory set memory=? where actor=2',(b'{}',))
            with self.assertRaises(AssertionError):
                validate_actor_memories(Memory,records())
            c.rollback()
            self.assertEqual(digest(c),before)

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


class CanonicalProjectionTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.executescript('create table actors(id integer primary key, current_location_id integer);'
                             'insert into actors values(1,7),(2,null);'
                             'create table explore_minds(actor integer primary key, payload text);')
        self.raw = '{"z": 1, "a": "café"}'
        self.c.executemany('insert into explore_minds values(?,?)', [(1,self.raw),(2,'{}')])
        self.c.commit()

    def test_location_required_optional_and_null(self):
        self.assertEqual(actor_location(self.c,1),7)
        self.assertIsNone(actor_location(self.c,2))
        self.assertIsNone(actor_location(self.c,3,required=False))
        self.assertIsNone(current_actor_location(self.c,3))
        with self.assertRaises(TypeError):
            actor_location(self.c,3)

    def test_mind_read_and_write_preserve_exact_storage_and_transaction(self):
        before = digest(self.c)
        self.assertEqual(actor_mind_payload(self.c,1),self.raw)
        self.assertEqual(actor_mind(self.c,1),{'z':1,'a':'café'})
        persist_actor_mind(self.c,1,{'z':2,'a':'café'})
        self.assertEqual(actor_mind_payload(self.c,1),json.dumps({'a':'café','z':2},sort_keys=True,separators=(',',':')))
        self.assertEqual(actor_mind(self.c,2),{})
        persist_actor_mind(self.c,3,{'z':3})
        self.assertEqual(self.c.execute('select count(*) from explore_minds').fetchone()[0],2)
        self.assertTrue(self.c.in_transaction)
        self.c.rollback()
        self.assertEqual(digest(self.c),before)

    def test_layer_install_refuses_invalid_parent_without_mutation(self):
        before=digest(self.c)
        def verify(c):
            self.assertTrue(c.in_transaction)
            raise AssertionError('invalid native state')
        with self.assertRaisesRegex(AssertionError,'invalid native state'):
            begin_layer_install(self.c,'create table layer_config(id);',verify)
        self.assertFalse(schema_installed(self.c,'layer_config'))
        self.assertFalse(self.c.in_transaction)
        self.assertEqual(digest(self.c),before)

    def test_layer_install_is_transactional_and_schema_lookup_is_literal(self):
        before=digest(self.c)
        self.assertTrue(schema_installed(self.c,'actors'))
        self.assertFalse(schema_installed(self.c,"actors' or 1=1 --"))
        self.assertEqual(begin_layer_install(self.c,'create table layer_config(id);',lambda c:self.assertTrue(c.in_transaction)),before)
        self.assertTrue(schema_installed(self.c,'layer_config'))
        self.assertTrue(self.c.in_transaction)
        self.c.execute('insert into layer_config values(1)')
        self.c.rollback()
        self.assertFalse(schema_installed(self.c,'layer_config'))
        self.assertEqual(digest(self.c),before)

    def test_layer_install_rejects_mutating_validator(self):
        before=digest(self.c)
        with self.assertRaisesRegex(ValueError,'Parent validation changed'):
            begin_layer_install(self.c,'create table layer_config(id);',lambda c:c.execute("update actors set current_location_id=99"))
        self.assertFalse(self.c.in_transaction)
        self.assertEqual(digest(self.c),before)

    def test_layer_install_schema_failure_rolls_back(self):
        before=digest(self.c)
        with self.assertRaises(sqlite3.OperationalError):
            begin_layer_install(self.c,'create table first_layer(id); create table first_layer(id);',lambda c:None)
        self.assertFalse(self.c.in_transaction)
        self.assertEqual(digest(self.c),before)



class WorldClockTests(unittest.TestCase):
    def test_sql_defaults_and_replay(self):
        from rpg_world.state import install_world_clock
        with closing(sqlite3.connect(':memory:')) as c:
            c.execute('create table event(stamp text default CURRENT_TIMESTAMP)')
            for tick in (0, 1, 48, 1):
                stamp=install_world_clock(c,tick)
                c.execute('insert into event default values')
                self.assertEqual(c.execute('select stamp from event order by rowid desc limit 1').fetchone()[0],stamp)
            self.assertEqual(c.execute('select stamp from event order by rowid').fetchall(), [('2000-01-01 00:00:00',),('2000-01-01 00:30:00',),('2000-01-02 00:00:00',),('2000-01-01 00:30:00',)])
            for invalid in (-1, True, 1.5):
                with self.assertRaises(ValueError): install_world_clock(c,invalid)

    def test_checkpoint_rebinds_connection_clock_after_speculative_rollback(self):
        from rpg_world.state import commit_world_tick,install_world_clock
        with closing(sqlite3.connect(':memory:')) as c:
            # Exercise the already-checkpointed fast path, with the same
            # SQLite CURRENT_TIMESTAMP override used on the native connection.
            c.executescript("""
                create table explore_clock(tick integer);insert into explore_clock values(0);
                create table world_state(id integer primary key,current_day integer);insert into world_state values(1,0);
                create table dolt_status(table_name text);
                create table dolt_log(commit_hash text,message text);
                insert into dolt_log values('opening','world tick 0');
                create table event(stamp text default CURRENT_TIMESTAMP);
            """)
            install_world_clock(c,0)
            c.execute('begin')
            c.execute('update explore_clock set tick=4')
            install_world_clock(c,4)
            c.rollback()
            self.assertEqual(c.execute('select tick from explore_clock').fetchone()[0],0)
            self.assertEqual(c.execute('select CURRENT_TIMESTAMP').fetchone()[0],'2000-01-01 02:00:00')
            self.assertEqual(commit_world_tick(c),'opening')
            c.execute('insert into event default values')
            self.assertEqual(c.execute('select stamp from event').fetchone()[0],'2000-01-01 00:00:00')

    def test_reopen_uses_persisted_tick(self):
        from rpg_world.state import connect
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"world.db"
            with closing(sqlite3.connect(path)) as c:
                c.executescript("create table explore_clock(tick integer); insert into explore_clock values(49);")
            with closing(connect(path)) as c:
                self.assertEqual(c.execute("select CURRENT_TIMESTAMP").fetchone()[0],"2000-01-02 00:30:00")

if __name__ == "__main__":
    unittest.main()
