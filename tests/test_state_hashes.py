import hashlib
import json
import sqlite3
import unittest
from rpg_world.state import sha, digest, verify_projection_registry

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
