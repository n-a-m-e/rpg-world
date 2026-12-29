import hashlib
import json
import tempfile
import unittest
from pathlib import Path


def archived_files(root):
    return json.loads((root / "docs/evidence/archived-tree-pass86.json").read_text())["files"]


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
        original = archived_files(root)['finished-migration/legacy/locks/autonomous-world-probe.txt']
        self.assertEqual(hashlib.sha256(lock).hexdigest(), original['sha256'])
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
        raw = (root / 'docs/evidence/source-pages/historical-revisions.json').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), archived_files(root)['finished-migration/historical-revisions.json']['sha256'])
        original = json.loads(raw)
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


    def test_historical_implementation_checksums(self):
        root = Path(__file__).resolve().parents[1]
        active = (root / 'configuration/implementation-checksums.json').read_bytes()
        original = archived_files(root)['finished-migration/implementation-checksums.json']
        self.assertEqual(hashlib.sha256(active).hexdigest(), original['sha256'])
        checksums = json.loads(active)
        self.assertEqual(len(checksums), 9)
        for name, expected in checksums.items():
            with self.subTest(file=name):
                self.assertRegex(name, r'^[A-Za-z0-9_]+\.py$')
                self.assertRegex(expected, r'^[0-9a-f]{64}$')
                matches = [v for k,v in archived_files(root).items() if k in (f'migration/recovered/{name}', f'finished-migration/recovered/{name}')]
                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0]['sha256'], expected)
                self.assertRegex(matches[0]['git_blob'], r'^[0-9a-f]{40}$')
        self.assertFalse((root / 'migration/implementation-checksums.json').exists())

    def check_recovered_implementation(self, root, name, expected):
        paths = [root / directory / 'recovered' / name
                 for directory in ('migration', 'finished-migration')]
        matches = [p for p in paths if p.is_file()]
        self.assertEqual(len(matches), 1, f'{name}: expected exactly one historical original')
        self.assertEqual(hashlib.sha256(matches[0].read_bytes()).hexdigest(), expected,
                         f'{name}: historical implementation changed')

    def test_historical_implementation_rejects_missing_changed_or_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root / 'migration/recovered/example.py'
            archived = root / 'finished-migration/recovered/example.py'
            original = b'original historical source'
            expected = hashlib.sha256(original).hexdigest()
            with self.assertRaisesRegex(AssertionError, 'exactly one'):
                self.check_recovered_implementation(root, 'example.py', expected)
            old.parent.mkdir(parents=True)
            old.write_bytes(original)
            self.check_recovered_implementation(root, 'example.py', expected)
            archived.parent.mkdir(parents=True)
            old.rename(archived)
            self.check_recovered_implementation(root, 'example.py', expected)
            archived.write_bytes(b'changed')
            with self.assertRaisesRegex(AssertionError, 'historical implementation changed'):
                self.check_recovered_implementation(root, 'example.py', expected)
            archived.write_bytes(original)
            old.write_bytes(original)
            with self.assertRaisesRegex(AssertionError, 'exactly one'):
                self.check_recovered_implementation(root, 'example.py', expected)
