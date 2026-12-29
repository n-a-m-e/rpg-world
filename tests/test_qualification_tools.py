"""Qualification tooling tests use synthetic archives/reports, never upstream code."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
import stat

from tests.scenarios import qualification_tools as tools


class QualificationToolsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.archives=self.root/'archives';self.archives.mkdir()
        self.manifest={}
        self.manifest_path=self.root/'manifest.json'
    def record(self,name):
        raw=(self.archives/name).read_bytes()
        self.manifest[name]=dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
        self.manifest_path.write_text(json.dumps(self.manifest))
        return raw
    def archive(self,name,members):
        with zipfile.ZipFile(self.archives/name,'w') as z:
            for member,content in members:z.writestr(member,content)
        return self.record(name)
    def good_sources(self,setup=None):
        if setup is None:setup="""from pathlib import Path
import sys,os
assert sys.argv[1:]==['build_ext','--inplace']
assert 'CAERNESS_DB_PATH' not in os.environ
assert Path('../source-manifest.json').exists()
assert Path('../reviewed-sources.json').exists()
Path('built.txt').write_text('built')
"""
        self.archive('brileta-synthetic.zip',[('brileta-synthetic/',b''),('brileta-synthetic/setup.py',setup)])
        self.archive('age-of-scribes-synthetic.zip',[('age-of-scribes-synthetic/README.md','fixture')])
        (self.archives/'caerness.db').write_bytes(b'fake database fixture')
        self.record('caerness.db')

    def test_report_original_positive_and_all_seven_negative_cases(self):
        p=self.root/'report.jsonl'
        positive='{"test":"a","status":"PASS"}\nTOTAL {"PASS":1}'
        p.write_text(positive);self.assertEqual(tools.qualify(p,['a']),1)
        cases=[
            ('TOTAL {}',[]),
            ('{"test":"a","status":"PASS"}',['a']),
            ('{"test":"a","status":"FAIL"}\nTOTAL {"FAIL":1}',['a']),
            ('{"test":"a","status":"TIMEOUT"}\nTOTAL {"TIMEOUT":1}',['a']),
            (positive,['a','b']),
            ('{"test":"a","status":"PASS"}\n{"test":"a","status":"PASS"}\nTOTAL {"PASS":2}',['a']),
            ('{"test":"a","status":"PASS"}\nTOTAL {"PASS":2}',['a']),
            ('{"test":"a","status":"PASS"}\nTOTAL {"PASS":true}',['a']),
            ('{"test":"a","status":"SKIP"}\nTOTAL {"SKIP":1}',['a']),
            (positive,['b']),
        ]
        for body,names in cases:
            with self.subTest(body=body,names=names):
                p.write_text(body)
                with self.assertRaises(ValueError):tools.qualify(p,names)
        p.write_text(positive)
        expected=self.root/'expected.json';expected.write_text('["a"]')
        payload=json.loads(subprocess.check_output([sys.executable,tools.__file__,'validate-report',str(p),'--expected',str(expected)],text=True))
        self.assertEqual(payload,dict(report_valid=True,expected_count=1,qualified=False))

    def test_prepare_sources_requires_explicit_reviewed_manifest(self):
        self.good_sources()
        dst=self.root/'unreviewed'
        proc=subprocess.run([sys.executable,tools.__file__,'prepare-sources',
                            str(self.archives),str(dst)],capture_output=True,text=True)
        self.assertNotEqual(proc.returncode,0)
        self.assertIn('--manifest',proc.stderr)
        self.assertFalse(dst.exists())

    def test_verified_archives_real_build_invocation_and_provenance(self):
        self.good_sources()
        before={p.name:p.read_bytes() for p in self.archives.iterdir()}
        dst=self.root/'src'
        result=json.loads(subprocess.check_output([sys.executable,tools.__file__,'prepare-sources',str(self.archives),str(dst),'--manifest',str(self.manifest_path)],text=True))
        self.assertEqual(result['archive_count'],2)
        self.assertEqual(result['verified_inputs'],3)
        self.assertFalse(result['qualified'])
        self.assertEqual((dst/'brileta-synthetic'/'built.txt').read_text(),'built')
        self.assertFalse((dst/'caerness.db').exists())
        self.assertEqual(json.loads((dst/'reviewed-sources.json').read_text())['brileta-synthetic']['sha256'],self.manifest['brileta-synthetic.zip']['sha256'])
        self.assertEqual(json.loads((dst/'ready.json').read_text()),result)
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.archives.iterdir()})
        with self.assertRaises(FileExistsError):
            tools.prepare_sources(self.archives,dst,self.manifest_path)

    def test_verify_every_input_before_build_and_path_rejections(self):
        self.good_sources()
        dst=self.root/'bad'
        (self.archives/'caerness.db').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'hash differs'):
            tools.prepare_sources(self.archives,dst,self.manifest_path)
        self.assertFalse(dst.exists())
        self.record('caerness.db')
        for name,member,regex in [('escape.zip','../escape.txt','Unsafe'),
                ('absolute.zip','/tmp/escape.txt','Unsafe'),
                ('windows.zip','bad\\escape.txt','Unsafe'),
                ('overlap.zip','brileta-synthetic/setup.py','Overlapping')]:
            self.archive(name,[(member,'bad')])
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError,regex):
                    tools.prepare_sources(self.archives,dst,self.manifest_path)
                self.assertFalse(dst.exists())
            del self.manifest[name];self.manifest_path.write_text(json.dumps(self.manifest))
        symlink=zipfile.ZipInfo('malicious/link');symlink.create_system=3
        symlink.external_attr=(stat.S_IFLNK|0o777)<<16
        self.archive('malicious.zip',[(symlink,'/tmp')])
        with self.assertRaisesRegex(ValueError,'Unsupported archive member type'):
            tools.prepare_sources(self.archives,dst,self.manifest_path)
        self.assertFalse(dst.exists())

    def test_failed_build_cannot_claim_ready(self):
        self.good_sources('raise SystemExit(9)')
        dst=self.root/'failed'
        with self.assertRaises(subprocess.CalledProcessError):
            tools.prepare_sources(self.archives,dst,self.manifest_path)
        self.assertTrue((dst/'build.log').is_file())
        self.assertTrue((dst/'source-manifest.json').is_file())
        self.assertFalse((dst/'ready.json').exists())

    def test_age_of_scribes_probe_subprocess_and_failures(self):
        sources=self.root/'sources';checkout=sources/'age-of-scribes-synthetic'
        checkout.mkdir(parents=True)
        (checkout/'memory_core.py').write_text("""class MemoryNode:
    def __init__(self,description,location,persons,tags,event_id,timestamp):
        assert (description,location,persons,tags,event_id)==('A merchant left',(0,0),['merchant'],['witnessed'],'event-1')
        self.description=description
""")
        correct="""import math
class Rumor:
    def __init__(self,content,source,location,source_memory,rumor_id,timestamp_created):
        assert rumor_id=='rumor-1'
        self.content=content;self.location=location;self.source_memory=source_memory
        self.timestamp_created=timestamp_created;self.confidence_level=1.;self.spread_count=0;self.heard_by={source}
    def spread(self,sender,listener,mutation_chance):
        assert mutation_chance==0
        result=Rumor(self.content,sender,self.location,self.source_memory,'rumor-1',self.timestamp_created)
        result.heard_by.add(listener);result.spread_count=self.spread_count+1
        return result
    def decay(self,time_passed_hours):
        self.confidence_level*=math.exp(-.05*time_passed_hours)
"""
        rumor=checkout/'rumor_engine.py';rumor.write_text(correct)
        provenance={checkout.name:{'revision':'a'*40}}
        with self.assertRaisesRegex(ValueError,'Missing declared'):
            tools.run_rumor_probe(sources,{},self.root/'missing')
        dst=self.root/'probe'
        self.assertTrue(tools.run_rumor_probe(sources,provenance,dst)['passed'])
        self.assertEqual((dst/'stdout.log').read_text(),
            'PASS: transmission, listener isolation, provenance, explicit clock, confidence decay\n')
        # Actual probe detects aliasing instead of mutating the original rumor.
        rumor.write_text(correct.replace('result.heard_by.add(listener)','self.heard_by.add(listener);result.heard_by.add(listener)'))
        failure=self.root/'broken'
        with self.assertRaisesRegex(RuntimeError,'probe failed'):
            tools.run_rumor_probe(sources,provenance,failure)
        self.assertFalse(json.loads((failure/'results.json').read_text())['passed'])
        self.assertIn('AssertionError',(failure/'stderr.log').read_text())
        # A zero exit without having run the assertions is not a pass.
        rumor.write_text('raise SystemExit(0)')
        skipped=self.root/'skipped'
        with self.assertRaisesRegex(RuntimeError,'probe failed'):
            tools.run_rumor_probe(sources,provenance,skipped)
        self.assertFalse(json.loads((skipped/'results.json').read_text())['passed'])


if __name__=='__main__':unittest.main()
