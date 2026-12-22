import hashlib
import json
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
                    self.assertTrue(e.get('dependency_lock'))
                    self.assertTrue(e.get('test_command'))


    def test_autonomous_world_probe_lock(self):
        root = Path(__file__).resolve().parents[1]
        registry = json.loads((root / 'configuration/engines.json').read_text())
        engine = next(e for e in registry['engines'] if e['id'] == 'autonomous-world')
        probe = engine['probe']
        self.assertFalse(engine['execution_enabled'])
        self.assertFalse(engine['historical_revision_verified'])
        self.assertEqual(engine['revision'], 'ac786586a5189bd8129abf1f117f67100153160c')
        lock = (root / probe['dependency_lock']).read_bytes()
        original = (root / 'finished-migration/legacy/locks/autonomous-world-probe.txt').read_bytes()
        self.assertEqual(lock, original)
        self.assertEqual(hashlib.sha256(lock).hexdigest(), probe['lockfile_sha256'])
        pins = lock.decode('ascii').splitlines()
        self.assertEqual(len(pins), 23)
        names = set()
        for pin in pins:
            self.assertRegex(pin, r'^[A-Za-z0-9_.-]+==[A-Za-z0-9.+!-]+$')
            names.add(pin.split('==')[0].lower().replace('_', '-'))
        self.assertEqual(len(names), len(pins))
        self.assertTrue((root / probe['evidence']).is_file())
        self.assertFalse((root / 'migration/legacy/locks/autonomous-world-probe.txt').exists())


    def test_historical_revision_provenance(self):
        root = Path(__file__).resolve().parents[1]
        registry = json.loads((root / 'configuration/engines.json').read_text())
        original = json.loads((root / 'finished-migration/historical-revisions.json').read_text())
        self.assertEqual(registry['historical_revision_provenance'],
                         {'source': original['source'], 'note': original['note']})
        records = {e['id']: e for e in registry['engines'] if 'historical_revision' in e}
        self.assertEqual({k: e['historical_revision'] for k, e in records.items()},
                         original['revisions'])
        for key, engine in records.items():
            with self.subTest(engine=key):
                self.assertRegex(engine['historical_revision'], r'^[0-9a-f]{40}$')
                # Filename provenance is not a verified repository or execution pin.
                self.assertIsNone(engine['revision'])
                self.assertFalse(engine['historical_revision_verified'])
                self.assertFalse(engine['execution_enabled'])
        self.assertFalse((root / 'migration/historical-revisions.json').exists())
