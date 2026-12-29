"""Historical reservations and board reload, with synthetic specialist implementations."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from rpg_world.economy import historical_reservation_probe,load_historical_board
from rpg_world.state import digest

ROOT=Path(__file__).resolve().parents[1]
RESTORE=ROOT/'tests/scenarios/restore_checkpoint.py'


class ReservationProfilesTests(unittest.TestCase):
    def test_shared_reservation_probe_contract(self):
        class Economy:
            def __init__(self):self.positions={};self.holdings={};self.reservations={}
        class DomainConflict(Exception):pass
        calls=[]
        def available(e,key):
            return e.holdings[key]['quantity']-sum(v['quantity'] for v in e.reservations.values() if v['target']==key)
        def operate(e,actor,process,tick,action):
            terms=action['terms'];calls.append((actor,process,tick,action))
            assert action['kind']=='reserve' and action['version']==1 and terms['start']==tick and terms['end']==tick+1
            if terms['kind']=='time':
                if any(v['kind']=='time' and v['target']==terms['target'] for v in e.reservations.values()):raise DomainConflict('busy')
            elif available(e,terms['target'])<terms['quantity']:raise DomainConflict('stock reserved')
            e.reservations[(process,terms['kind'])]=dict(terms)
        resources=types.ModuleType('popsim.resources');resources.Economy=Economy
        primitives=types.ModuleType('popsim.primitives');primitives.operate=operate;primitives.DomainConflict=DomainConflict;primitives.available=available
        package=types.ModuleType('popsim');package.__path__=[]
        with patch.dict(sys.modules,{'popsim':package,'popsim.resources':resources,'popsim.primitives':primitives}):
            with contextlib.closing(sqlite3.connect(':memory:')) as c:
                c.executescript('create table actors(id integer,current_location_id integer); insert into actors values(645,10); create table civilian_enterprises(id integer,location_id integer); insert into civilian_enterprises values(114,10);')
                h=digest(c);ct=types.SimpleNamespace(id='C-0001',qty=2);before={'113':{'food':12}}
                e1,r1=historical_reservation_probe(c,645,113,114,ct,303,before)
                tick=14544
                # Independent expectations for the two successful reservations and
                # the two rejected competing operations, including their envelopes.
                time_terms=dict(kind='time',target='645',quantity=1,start=tick,end=tick+1)
                stock_terms=dict(kind='stock',target='food:113',quantity=2,start=tick,end=tick+1)
                reservations={('C-0001','time'):time_terms,('C-0001','stock'):stock_terms}
                self.assertEqual(vars(e1),dict(positions={'645':{'node':'10'}},
                    holdings={'food:113':dict(id='food:113',owner='645',quantity=12,
                        resource='food',location='10',carrier=None)},reservations=reservations))
                self.assertEqual(r1,dict(actor=645,tick=tick,reservations=reservations,
                    rejected=['busy','stock reserved']))
                self.assertEqual(calls,[
                    ('645','C-0001',tick,dict(kind='reserve',version=1,terms=time_terms)),
                    ('645','C-0001',tick,dict(kind='reserve',version=1,terms=stock_terms)),
                    ('645','competing',tick,dict(kind='reserve',version=1,terms=time_terms)),
                    ('645','competing',tick,dict(kind='reserve',version=1,terms={**stock_terms,'quantity':12})),
                ])
                self.assertEqual(r1['rejected'],['busy','stock reserved']);self.assertEqual(available(e1,'food:113'),10);self.assertEqual(digest(c),h)
                c.execute('update actors set current_location_id=11')
                with self.assertRaises(AssertionError):historical_reservation_probe(c,645,113,114,ct,303,before)
                c.execute('update actors set current_location_id=10')
                def corrupt(e,actor,process,tick,action):
                    if process=='competing':
                        e.reservations['corrupt']={};raise DomainConflict('leaked state')
                    operate(e,actor,process,tick,action)
                primitives.operate=corrupt
                with self.assertRaises(AssertionError):historical_reservation_probe(c,645,113,114,ct,303,before)

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.sources=self.root/'sources';self.checkout=self.sources/'questless-fixture'
        self.src=self.checkout/'src'
        self.write('questless/sim/ledger.py',"""from enum import Enum
class Asset(Enum):
    COIN='coin'
    FOOD='food'
class Ledger:
    def __init__(self,ok=True):self.ok=ok
    def check_conservation(self):assert self.ok
    def balance(self,owner,asset):
        return {('113','coin'):4,('113','food'):12,('114','coin'):8,('114','food'):2}[(owner,asset.value)]
""")
        self.write('questless/contracts/model.py',"""from enum import Enum
class Status(Enum):
    FULFILLED='fulfilled'
    ACCEPTED='accepted'
class Board:
    def __init__(self,contract,next_id=2,active=False):
        self.contracts={'C-0001':contract};self.next_id=next_id;self.active=active
    def live(self):return [self.contracts['C-0001']] if self.active else []
""")
        self.provenance=self.root/'reviewed.json';self.provenance.write_text(json.dumps({self.checkout.name:{'revision':'f'*40}}))
    def write(self,rel,data):
        path=self.src/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(data)
    def fixture(self,variant='good'):
        db=self.root/f'{variant}.db'
        script="""import hashlib,sqlite3,sys,pickle
from types import SimpleNamespace
from questless.contracts.model import Status,Board
from questless.sim.ledger import Ledger
path,variant=sys.argv[1:]
ct=SimpleNamespace(status=Status.ACCEPTED if variant=='status' else Status.FULFILLED,closed_tick=302 if variant=='close' else 303)
b=pickle.dumps((Board(ct,next_id=3 if variant=='next_id' else 2,active=variant=='live'),{'history':[1]},Ledger(variant!='conservation'),[],{}),protocol=4)
with sqlite3.connect(path) as c:
    c.executescript('create table integration_questless(day integer primary key,snapshot blob,sha256 text); create table integration_checkpoint(day integer); insert into integration_checkpoint values(303); create table civilian_enterprises(id integer primary key,cash real); insert into civilian_enterprises values(113,4),(114,8); create table commercial_stock(enterprise_id integer,quantity real,good_id integer); insert into commercial_stock values(113,4,2),(113,8,2),(114,2,2),(114,99,3);')
    c.execute('insert into integration_questless values(?,?,?)',(302 if variant=='calendar' else 303,b,'bad' if variant=='checksum' else hashlib.sha256(b).hexdigest()))
    if variant=='cash':c.execute('update civilian_enterprises set cash=4.5 where id=113')
    if variant=='stock':c.execute('update commercial_stock set quantity=3 where enterprise_id=114 and good_id=2')
"""
        env=os.environ.copy();env['PYTHONPATH']=str(self.src)
        subprocess.run([sys.executable,'-c',script,str(db),variant],check=True,env=env)
        return db
    def run_reload(self,db,output,*,provenance=None):
        return subprocess.run([sys.executable,str(RESTORE),'reserve-board-reload','--sources',str(self.sources),'--provenance',str(provenance or self.provenance),'--db',str(db),'--output',str(output)],capture_output=True,text=True)
    def test_fresh_process_reload_invariants(self):
        db=self.fixture();raw=db.read_bytes()
        with contextlib.closing(sqlite3.connect(db)) as c:
            expected_size=c.execute('select length(snapshot) from integration_questless').fetchone()[0]
        out=self.root/'restored';proc=self.run_reload(db,out)
        self.assertEqual(proc.returncode,0,proc.stderr);result=json.loads(proc.stdout)
        self.assertEqual(result,json.loads((out/'results.json').read_text()))
        self.assertEqual(result['snapshot_bytes'],expected_size)
        self.assertEqual((result['contract'],result['status'],result['live_contracts']),('C-0001','fulfilled',False))
        self.assertEqual((result['day'],result['closed_tick'],result['next_id']),(303,303,2))
        self.assertEqual(result['balances'],{'113':{'coin':4,'food':12},'114':{'coin':8,'food':2}})
        self.assertFalse(result['qualified']);self.assertEqual(db.read_bytes(),raw)
        manifest=json.loads((out/'source-manifest.json').read_text());self.assertEqual(manifest['input_sql_digest'],result['sql_digest'])
        self.assertNotEqual(self.run_reload(db,out).returncode,0)
    def test_reload_rejects_every_original_invariant(self):
        for variant in ('status','close','next_id','live','conservation','calendar','checksum','cash','stock'):
            with self.subTest(variant=variant):
                db=self.fixture(variant);raw=db.read_bytes();out=self.root/f'out-{variant}'
                proc=self.run_reload(db,out)
                self.assertNotEqual(proc.returncode,0,proc.stdout)
                self.assertFalse((out/'results.json').exists());self.assertEqual(db.read_bytes(),raw)
    def test_provenance_required_before_pickle_restore(self):
        db=self.fixture();bad=self.root/'bad.json';bad.write_text('{}')
        out=self.root/'bad-out';result=self.run_reload(db,out,provenance=bad)
        self.assertNotEqual(result.returncode,0);self.assertFalse(out.exists())
    def test_snapshot_hash_and_day_checked_before_deserialization(self):
        with contextlib.closing(sqlite3.connect(':memory:')) as c:
            c.execute('create table integration_questless(day integer,snapshot blob,sha256 text)')
            blob=b'invalid pickle';h=hashlib.sha256(blob).hexdigest()
            c.execute('insert into integration_questless values(302,?,?)',(blob,h))
            with self.assertRaisesRegex(ValueError,'calendar'):load_historical_board(c,303)
            c.execute("update integration_questless set day=303,sha256='bad'")
            with self.assertRaisesRegex(ValueError,'checksum'):load_historical_board(c,303)
            c.execute('insert into integration_questless values(303,?,?)',(blob,h))
            with self.assertRaisesRegex(ValueError,'one historical board'):load_historical_board(c,303)


if __name__=='__main__':unittest.main()
