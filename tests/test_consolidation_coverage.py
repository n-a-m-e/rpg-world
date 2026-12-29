"""Check mapped coverage against the immutable archive inventory.

Coverage here means a documented candidate/adapter mapping, not native qualification.
"""
import copy
import ast
import json
from pathlib import Path
import unittest
import tempfile
from tests.archive_provenance import record, verify_archive

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=ROOT/'docs/evidence/consolidation-coverage.json'
SCOPE='historical Python files under migration excluding migration/consolidated'


class ConsolidationCoverageTest(unittest.TestCase):
    def validate(self,manifest):
        self.assertEqual(manifest['schema_version'],2)
        self.assertEqual(manifest['scope'],SCOPE)
        self.assertEqual(manifest['qualification'],'outstanding')
        archive=json.loads((ROOT/manifest['archive_inventory']).read_text())
        self.assertEqual(archive['archive_commit'],'1e3127a0db0eeaf8e95409e1dd3940aa7e63073a')
        self.assertEqual(archive['qualification'],'outstanding')
        originals={k:v['sha256'] for k,v in archive['files'].items()
                   if k.startswith('migration/') and k.endswith('.py')}
        candidates={p.relative_to(ROOT).as_posix() for p in (ROOT/'tests/scenarios').glob('*.py')
                    if p.name!='__init__.py'}
        self.assertEqual(len(originals),180)
        self.assertEqual(len(candidates),32)
        paths=[entry['original'] for entry in manifest['entries']]
        self.assertEqual(len(paths),len(set(paths)),'Duplicate original mapping')
        self.assertEqual(set(paths),set(originals),'Historical Python inventory changed')
        self.assertEqual(manifest['original_count'],len(paths))
        used=set()
        for entry in manifest['entries']:
            self.assertEqual(entry['sha256'],originals[entry['original']])
            with self.subTest(original=entry['original']):
                self.assertEqual(entry['status'],'mapped-not-qualified')
                targets=entry['targets']
                self.assertTrue(targets)
                self.assertEqual(len(set(targets)),len(targets))
                for target in targets:
                    p=ROOT/target
                    self.assertTrue(p.resolve().is_relative_to(ROOT))
                    self.assertTrue(p.is_file())
                    self.assertTrue(target.startswith(('tests/scenarios/','rpg_world/','tests/')))
                    if target.startswith('tests/scenarios/'):used.add(target)
        self.assertEqual(used,candidates)
        self.assertEqual(manifest['candidate_module_count'],len(candidates))
    def test_every_original_has_documented_candidate_or_adapter(self):
        self.validate(json.loads(MANIFEST.read_text()))
    def test_duplicate_and_missing_mapping_are_rejected(self):
        manifest=json.loads(MANIFEST.read_text())
        for alter in ('duplicate','missing','checksum'):
            bad=copy.deepcopy(manifest)
            if alter=='duplicate':bad['entries'].append(copy.deepcopy(bad['entries'][0]))
            elif alter=='missing':bad['entries'].pop()
            else:bad['entries'][0]['sha256']='0'*64
            with self.assertRaises(AssertionError):self.validate(bad)

    def test_opt_in_archive_byte_verifier(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            p=root/'migration'/'original.py';p.parent.mkdir()
            p.write_bytes(b'example archived bytes')
            inventory={'migration/original.py':record(p.read_bytes())}
            self.assertEqual(verify_archive(root,inventory),1)
            p.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'file changed'):verify_archive(root,inventory)
            p.unlink()
            with self.assertRaisesRegex(ValueError,'missing='):verify_archive(root,inventory)
            p.write_bytes(b'example archived bytes')
            (p.parent/'duplicate.py').write_bytes(p.read_bytes())
            with self.assertRaisesRegex(ValueError,'extra='):verify_archive(root,inventory)

    def test_clean_runtime_boundary(self):
        self.assertFalse((ROOT/'migration').exists())
        self.assertFalse((ROOT/'finished-migration').exists())
        modules=list((ROOT/'rpg_world').glob('*.py'))
        self.assertEqual(len(modules),12)
        for p in modules:
            for node in ast.walk(ast.parse(p.read_text())):
                names=[a.name for a in node.names] if isinstance(node,ast.Import) else [node.module or ''] if isinstance(node,ast.ImportFrom) else []
                for name in names:
                    self.assertNotIn(name.split('.')[0],('migration','finished_migration','tests'))


if __name__=='__main__':unittest.main()
