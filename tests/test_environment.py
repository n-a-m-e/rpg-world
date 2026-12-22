import sqlite3
import tempfile
import unittest
from pathlib import Path


class EnvironmentTest(unittest.TestCase):
    def test_sqlite_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'probe.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE probe (id INTEGER PRIMARY KEY)')
                db.execute('INSERT INTO probe VALUES (1)')
            db.close()
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone(), ('ok',))
                self.assertEqual(db.execute('SELECT id FROM probe').fetchall(), [(1,)])
            db.close()
