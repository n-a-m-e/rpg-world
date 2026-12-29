"""Check recorded artifact metadata without contacting Library or loading campaign data."""
import copy
import hashlib
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'docs/evidence/recovered-artifact-catalog.json'
PAGES = tuple(f'library-inventory-page-{n}.json' for n in range(1, 4))


class ArtifactCatalogTest(unittest.TestCase):
    def original_page(self, root, filename):
        matches = [root / directory / filename
                   for directory in ('source-pages', 'alternate-source-pages')
                   if (root / directory / filename).is_file()]
        self.assertEqual(len(matches), 1, f'{filename}: expected exactly one historical original')
        return matches[0]

    def assert_catalog_preserved(self, root, catalog):
        self.assertEqual(set(catalog), {'schema_version', 'complete', 'source_pages', 'artifacts'})
        self.assertEqual(catalog['schema_version'], 1)
        self.assertIs(catalog['complete'], False)
        pages = catalog['source_pages']
        self.assertEqual(tuple(p['filename'] for p in pages), PAGES)
        records = {n: [] for n in range(1, len(pages) + 1)}
        for name, entry in catalog['artifacts'].items():
            with self.subTest(artifact=name):
                self.assertTrue(name)
                self.assertEqual(set(entry), {'bytes', 'created', 'page', 'position'})
                self.assertIs(type(entry['bytes']), int)
                self.assertGreater(entry['bytes'], 0)
                self.assertIsNotNone(datetime.fromisoformat(entry['created']).utcoffset())
                self.assertIn(entry['page'], records)
                records[entry['page']].append((entry['position'], {
                    'name': name, 'bytes': entry['bytes'], 'created': entry['created']}))
        for n, page in enumerate(pages, 1):
            self.assertEqual(set(page), {'filename', 'complete', 'records', 'git_blob', 'sha256'})
            self.assertIs(page['complete'], False)
            original = self.original_page(root, page['filename']).read_bytes()
            self.assertEqual(hashlib.sha256(original).hexdigest(), page['sha256'])
            blob = b'blob ' + str(len(original)).encode('ascii') + b'\0' + original
            self.assertEqual(hashlib.sha1(blob).hexdigest(), page['git_blob'])
            source = json.loads(original)
            ordered = sorted(records[n], key=lambda item: item[0])
            self.assertEqual(len(ordered), page['records'])
            self.assertEqual([pos for pos, _ in ordered], list(range(1, page['records'] + 1)))
            self.assertEqual({'complete': page['complete'],
                              'files': [record for _, record in ordered]}, source)

    def test_catalog_preserves_every_historical_record(self):
        self.assert_catalog_preserved(ROOT / 'docs/evidence', json.loads(CATALOG.read_text()))

    def test_catalog_rejects_changed_metadata_missing_record_and_false_completeness(self):
        original = json.loads(CATALOG.read_text())
        name = next(iter(original['artifacts']))
        changed = copy.deepcopy(original)
        changed['artifacts'][name]['bytes'] += 1
        with self.assertRaises(AssertionError):
            self.assert_catalog_preserved(ROOT / 'docs/evidence', changed)
        missing = copy.deepcopy(original)
        del missing['artifacts'][name]
        with self.assertRaises(AssertionError):
            self.assert_catalog_preserved(ROOT / 'docs/evidence', missing)
        complete = copy.deepcopy(original)
        complete['complete'] = True
        with self.assertRaises(AssertionError):
            self.assert_catalog_preserved(ROOT / 'docs/evidence', complete)

    def test_catalog_rejects_missing_changed_and_duplicate_original(self):
        original = json.loads(CATALOG.read_text())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for directory in ('source-pages', 'alternate-source-pages'):
                (root / directory).mkdir()
            for filename in PAGES:
                (root / 'source-pages' / filename).write_bytes(
                    self.original_page(ROOT / 'docs/evidence', filename).read_bytes())
            self.assert_catalog_preserved(root, original)
            pending = root / 'source-pages' / PAGES[0]
            archived = root / 'alternate-source-pages' / PAGES[0]
            pending.rename(archived)
            self.assert_catalog_preserved(root, original)
            raw = archived.read_bytes()
            archived.write_bytes(raw + b'\n')
            with self.assertRaisesRegex(AssertionError, original['source_pages'][0]['sha256']):
                self.assert_catalog_preserved(root, original)
            archived.write_bytes(raw)
            pending.write_bytes(raw)
            with self.assertRaisesRegex(AssertionError, 'exactly one'):
                self.assert_catalog_preserved(root, original)
            pending.unlink()
            archived.unlink()
            with self.assertRaisesRegex(AssertionError, 'exactly one'):
                self.assert_catalog_preserved(root, original)
