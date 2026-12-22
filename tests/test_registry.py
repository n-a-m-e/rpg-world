import json
import re
import unittest
from pathlib import Path


class RegistryTest(unittest.TestCase):
    def test_registry(self):
        registry = json.loads((Path(__file__).resolve().parents[1] / 'configuration/engines.json').read_text())
        self.assertEqual(registry['schema_version'], 1)
        engines = registry['engines']
        self.assertEqual(len(engines), 19)
        self.assertEqual(len({e['id'] for e in engines}), len(engines))
        for e in engines:
            with self.subTest(engine=e['id']):
                if e['revision'] is not None:
                    self.assertRegex(e['revision'], r'^[0-9a-f]{40}$')
                    self.assertTrue(e['repository'].startswith('https://github.com/'))
                if e['execution_enabled']:
                    self.assertIsNotNone(e['revision'])
                    self.assertTrue(e.get('license_reviewed', False))
                    self.assertTrue(e.get('dependency_lock'))
                    self.assertTrue(e.get('test_command'))
