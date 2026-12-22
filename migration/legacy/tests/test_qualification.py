import tempfile
import unittest
from pathlib import Path
from qualification import qualify

class QualificationTests(unittest.TestCase):
    def check(self, body, expected):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "progress.jsonl"
            p.write_text(body)
            return qualify(p, expected)

    def test_pass(self):
        self.assertEqual(self.check('{"test":"a","status":"PASS"}\nTOTAL {"PASS":1}', ["a"]), 1)

    def test_rejections(self):
        for body, expected in [
            ('TOTAL {}', []),
            ('{"test":"a","status":"PASS"}', ["a"]),
            ('{"test":"a","status":"FAIL"}\nTOTAL {"FAIL":1}', ["a"]),
            ('{"test":"a","status":"TIMEOUT"}\nTOTAL {"TIMEOUT":1}', ["a"]),
            ('{"test":"a","status":"PASS"}\nTOTAL {"PASS":1}', ["a","b"]),
            ('{"test":"a","status":"PASS"}\n{"test":"a","status":"PASS"}\nTOTAL {"PASS":2}', ["a"]),
            ('{"test":"a","status":"PASS"}\nTOTAL {"PASS":2}', ["a"]),
        ]:
            with self.subTest(body=body), self.assertRaises(ValueError):
                self.check(body, expected)
