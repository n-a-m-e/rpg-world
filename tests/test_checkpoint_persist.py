import json
import sqlite3
import unittest
from rpg_world.state import persist_checkpoint_payload, sha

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
