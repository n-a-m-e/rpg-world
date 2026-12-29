import tempfile
import unittest
from pathlib import Path
from rpg_world.characters import restore_memory
from rpg_world.state import sha

class Memory:
    def load(self, path, *, apply_decay):
        self.blob = Path(path).read_bytes()
        self.decay = apply_decay

class RestoreTests(unittest.TestCase):
    def test_restore(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'memory.json'
            blob = b'{"saved_at":123}'
            n = restore_memory(Memory, (blob, sha(blob)), p)
            self.assertEqual(n.blob, blob)
            self.assertFalse(n.decay)
    def test_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'memory.json'
            with self.assertRaises(AssertionError):
                restore_memory(Memory, (b'bad', sha(b'good')), p)
            self.assertFalse(p.exists())
    def test_empty(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'memory.json'
            self.assertIsInstance(restore_memory(Memory, None, p), Memory)
            self.assertFalse(p.exists())
