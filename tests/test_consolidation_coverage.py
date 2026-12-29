"""Ensure every pending historical Python file remains represented and unchanged.

Coverage here means a documented candidate/adapter mapping, not native qualification.
"""
import copy
import hashlib
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=ROOT/'docs/evidence/consolidation-coverage.json'
SCOPE='historical Python files under migration excluding migration/consolidated'


class ConsolidationCoverageTest(unittest.TestCase):
    def validate(self,manifest):
        self.assertEqual(manifest['schema_version'],1)
        self.assertEqual(manifest['scope'],SCOPE)
        self.assertEqual(manifest['qualification'],'outstanding')
        originals={p.relative_to(ROOT).as_posix() for p in (ROOT/'migration').rglob('*.py')
                   if not p.is_relative_to(ROOT/'migration/consolidated')}
        candidates={p.relative_to(ROOT).as_posix() for p in (ROOT/'migration/consolidated').glob('*.py')}
        paths=[entry['original'] for entry in manifest['entries']]
        self.assertEqual(len(paths),len(set(paths)),'Duplicate original mapping')
        self.assertEqual(set(paths),originals,'Historical Python inventory changed')
        self.assertEqual(manifest['original_count'],len(paths))
        used=set()
        for entry in manifest['entries']:
            with self.subTest(original=entry['original']):
                self.assertEqual(entry['sha256'],hashlib.sha256((ROOT/entry['original']).read_bytes()).hexdigest())
                self.assertEqual(entry['status'],'mapped-not-qualified')
                targets=entry['targets']
                self.assertTrue(targets)
                self.assertEqual(len(set(targets)),len(targets))
                for target in targets:
                    p=ROOT/target
                    self.assertTrue(p.resolve().is_relative_to(ROOT))
                    self.assertTrue(p.is_file())
                    self.assertTrue(target.startswith(('migration/consolidated/','rpg_world/','tests/')))
                    if target.startswith('migration/consolidated/'):used.add(target)
        self.assertEqual(used,candidates)
        self.assertEqual(manifest['candidate_module_count'],len(candidates))
    def test_every_original_has_documented_candidate_or_adapter(self):
        self.validate(json.loads(MANIFEST.read_text()))
    def test_duplicate_and_missing_mapping_are_rejected(self):
        manifest=json.loads(MANIFEST.read_text())
        for alter in ('duplicate','missing'):
            bad=copy.deepcopy(manifest)
            if alter=='duplicate':bad['entries'].append(copy.deepcopy(bad['entries'][0]))
            else:bad['entries'].pop()
            with self.assertRaises(AssertionError):self.validate(bad)


if __name__=='__main__':unittest.main()
