import sqlite3
import unittest
from rpg_world.state import sha, verify_checkpoint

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
