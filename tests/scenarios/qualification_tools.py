"""Opt-in source preparation and independent historical qualification diagnostics.

No upstream source or native fixture is distributed in this repository.
A passing report validator does not establish independent reproducibility.
"""
import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path,PurePosixPath
import platform
import random
import re
import stat
import subprocess
import sys
import zipfile
from contextlib import ExitStack
from datetime import datetime

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from rpg_world.upstream import plan_source,archive_members,prepare_reviewed_sources

HISTORICAL_MANIFEST=ROOT/'docs'/'evidence'/'source-pages'/'recovered-source-manifest.json'
RUMOR_PASS='PASS: transmission, listener isolation, provenance, explicit clock, confidence decay'


def qualify(report,expected):
    """Do not rely on the upstream suite process exit status."""
    expected=set(expected)
    if not expected or any(not isinstance(n,str) or not n for n in expected):
        raise ValueError('No valid expected tests')
    rows=Path(report).read_text().splitlines()
    if not rows or not rows[-1].startswith('TOTAL '):
        raise ValueError('Incomplete report')
    seen={}
    for line in rows[:-1]:
        row=json.loads(line)
        name=row['test']
        if not isinstance(name,str) or not name:raise ValueError('Invalid test name')
        if name in seen:raise ValueError('Duplicate test: '+name)
        seen[name]=row['status']
    if set(seen)!=expected or any(s!='PASS' for s in seen.values()):
        raise ValueError('Missing, unexpected or unsuccessful tests')
    totals=json.loads(rows[-1][6:])
    if totals!={'PASS':len(expected)} or type(totals['PASS']) is not int:
        raise ValueError('Inconsistent totals')
    return len(seen)


def prepare_sources(archives,destination,manifest_path=HISTORICAL_MANIFEST):
    return prepare_reviewed_sources(archives,destination,manifest_path)


def rumor_probe(checkout):
    """The original native Age of Scribes isolation/decay expectations."""
    if not __debug__:raise RuntimeError('Assertions must be enabled')
    sys.path.insert(0,str(checkout))
    from rumor_engine import Rumor
    from memory_core import MemoryNode
    random.seed(42)
    clock=datetime(2000,1,1)
    truth=MemoryNode('A merchant left',(0,0),['merchant'],['witnessed'],event_id='event-1',timestamp=clock)
    origin=Rumor('A merchant might return','witness',(0,0),source_memory=truth,rumor_id='rumor-1',timestamp_created=clock)
    heard=origin.spread('witness','listener',mutation_chance=0)
    assert heard.heard_by=={'witness','listener'}
    assert origin.heard_by=={'witness'}
    assert heard.source_memory is truth and heard.timestamp_created==clock
    assert heard.spread_count==1 and heard.content==origin.content
    heard.decay(time_passed_hours=24)
    assert math.isclose(heard.confidence_level,math.exp(-0.05*24))
    assert origin.confidence_level==1.0
    assert truth.description=='A merchant left'
    print(RUMOR_PASS)


def run_rumor_probe(sources,provenance,output):
    sources=Path(sources).resolve(strict=True)
    checkout,declared=plan_source(sources,'age-of-scribes-*','',provenance)
    output=Path(output).resolve()
    output.mkdir(parents=True,exist_ok=False)
    (output/'source-manifest.json').write_text(json.dumps(dict(source=declared,
        python=sys.version,platform=platform.platform(),qualified=False),indent=2))
    env=os.environ.copy();env['PYTHONPATH']=str(checkout);env.pop('CAERNESS_DB_PATH',None)
    with (output/'stdout.log').open('w') as out,(output/'stderr.log').open('w') as err:
        proc=subprocess.run([sys.executable,__file__,'_rumor-child',str(checkout)],cwd=checkout,
                            env=env,stdout=out,stderr=err)
    observed=(output/'stdout.log').read_text().splitlines()
    passed=proc.returncode==0 and bool(observed) and observed[-1]==RUMOR_PASS
    result=dict(exit=proc.returncode,passed=passed,qualified=False)
    (output/'results.json').write_text(json.dumps(result,indent=2))
    if not passed:raise RuntimeError('Age of Scribes probe failed; inspect logs')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    prep=sub.add_parser('prepare-sources')
    prep.add_argument('archives',type=Path);prep.add_argument('destination',type=Path)
    prep.add_argument('--manifest',type=Path,default=HISTORICAL_MANIFEST)
    validate=sub.add_parser('validate-report')
    validate.add_argument('report',type=Path)
    group=validate.add_mutually_exclusive_group(required=True)
    group.add_argument('--expected',type=Path,help='Reviewed JSON list of expected test names')
    group.add_argument('--tests-dir',type=Path,help='Discover names from historical *_test.py suite')
    probe=sub.add_parser('rumor-probe')
    probe.add_argument('--sources',required=True,type=Path)
    probe.add_argument('--provenance',required=True,type=Path)
    probe.add_argument('--output',required=True,type=Path)
    child=sub.add_parser('_rumor-child',help=argparse.SUPPRESS)
    child.add_argument('checkout',type=Path)
    a=p.parse_args()
    if not __debug__:p.error('Assertions must be enabled')
    if a.command=='prepare-sources':
        result=prepare_sources(a.archives,a.destination,a.manifest)
    elif a.command=='validate-report':
        names=json.loads(a.expected.read_text()) if a.expected else [x.stem for x in a.tests_dir.glob('*_test.py') if x.is_file()]
        if not isinstance(names,list):p.error('Expected test names must be a JSON list')
        result=dict(report_valid=True,expected_count=qualify(a.report,names),qualified=False)
    elif a.command=='rumor-probe':
        result=run_rumor_probe(a.sources,json.loads(a.provenance.read_text()),a.output)
    else:
        rumor_probe(a.checkout.resolve(strict=True));return
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
