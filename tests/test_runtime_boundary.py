"""Enforce the active runtime's package and dependency boundary."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULES = {'__init__', '__main__', 'characters', 'economy', 'environment',
           'information', 'runtime', 'state', 'story', 'supply', 'upstream', 'world'}


class RuntimeBoundaryTest(unittest.TestCase):
    def test_clean_runtime_boundary(self):
        self.assertFalse((ROOT/'migration').exists())
        self.assertFalse((ROOT/'finished-migration').exists())
        self.assertFalse((ROOT/'docs/evidence').exists())
        self.assertFalse((ROOT/'configuration/implementation-checksums.json').exists())
        modules = list((ROOT/'rpg_world').glob('*.py'))
        self.assertEqual({p.stem for p in modules}, MODULES)
        for p in modules:
            for node in ast.walk(ast.parse(p.read_text())):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or '']
                else:
                    continue
                for name in names:
                    self.assertNotIn(name.split('.')[0], ('migration', 'finished_migration', 'tests'))
