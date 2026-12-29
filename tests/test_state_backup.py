import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from rpg_world.state import backup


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
