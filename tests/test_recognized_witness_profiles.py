"""Candidate-level checks using synthetic identity, belief and mystery engines."""
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as N

from migration.consolidated.witness_inference import recognized_accounts,witness_chain,injury_mystery
from rpg_world.state import digest

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/'migration/consolidated/witness_inference.py'

IDENTITY_WORKER="""
from copy import deepcopy
def transmitted_subject_account(account, *,channel,source_eid,confidence,propagation_depth,corruption_kind):
    assert (channel,source_eid,confidence)==('rumor',99,.9)
    assert corruption_kind==('actor_blur' if propagation_depth==4 else '')
    out=deepcopy(account)
    out['identity_confidence']=.9-propagation_depth*.15 if propagation_depth<4 else 0
    if propagation_depth==4:out['suspect_eid']=None
    out['transmission']={'depth':propagation_depth}
    return out
def description_match_score(a,b):
    assert a['hair']['style']=='braid' and b['hair']=={'color':'red'}
    return .25
def subject_account_conflict_read(a,b):
    return {'conflicting':a['suspect_eid']!=b['suspect_eid']}
"""

BELIEF_WORKER="""
import json
from types import SimpleNamespace
def ensure_claim(c,key,text):
    c.execute('insert or ignore into claims(key,text) values(?,?)',(key,text))
    return c.execute('select id from claims where key=?',(key,)).fetchone()[0]
def add_claim_evidence(c,cid,*,evidence_kind,summary,reliability,source_actor_id=None,polarity='supports',metadata=None):
    return c.execute('insert into evidence(claim,kind,summary,reliability,source,polarity,metadata) values(?,?,?,?,?,?,?)',
        (cid,evidence_kind,summary,reliability,source_actor_id,polarity,json.dumps(metadata))).lastrowid
def observe_claim(c,actor,cid,e):
    polarity,reliability=c.execute('select polarity,reliability from evidence where id=?',(e,)).fetchone()
    c.execute('insert into observations values(?,?,?)',(actor,cid,e))
    rows=actor_belief_envelope(c,actor,limit=1000)
    value=next(r for r in rows if r['claim_id']==cid)
    return SimpleNamespace(as_dict=lambda:value)
def actor_belief_envelope(c,actor,limit):
    ids=[r[0] for r in c.execute('select distinct claim from observations where actor=? order by claim limit ?',(actor,limit))]
    out=[]
    for cid in ids:
        es=c.execute('select polarity,reliability from evidence join observations on evidence.id=observations.evidence where actor=? and observations.claim=?',(actor,cid)).fetchall()
        strength=sum(r if p=='supports' else -r for p,r in es)
        out.append(dict(claim_id=cid,stance='accepts' if strength>0 else 'rejects' if strength<0 else 'uncertain',confidence=abs(strength)))
    return out
"""

SIM_WORKER="""
from collections import namedtuple
SimEvent=namedtuple('SimEvent','day kind title data source_actor_id visibility')
def current_day(c):return c.execute('select day from calendar').fetchone()[0]
def log_event(c,e):return c.execute('insert into events(day,kind,title,data,actor,visibility) values(?,?,?,?,?,?)',e).lastrowid
"""

MYSTERY_WORKER="""
from types import SimpleNamespace
class MysteryGraph:
    @staticmethod
    def infer_events(state,actor,tick):
        assert actor=='player' and tick==1
        assert set(state.facts)=={'allegation','record','confirmed'}
        assert state.inference_rules['verify'].premises=={'allegation','record'}
        return [SimpleNamespace(fact_id=rule.conclusion) for rule in state.inference_rules.values() if rule.premises<=state.player_known_facts]
"""


def namespace(source):
    ns={};exec(source,ns);return N(**{k:v for k,v in ns.items() if not k.startswith('__')})


def fixture(c):
    c.executescript("""
        create table actors(id integer primary key,name text);
        insert into actors values(99,'Source'),(140,'Teren'),(142,'Aven'),(143,'R1'),(144,'R2'),(145,'R3'),(146,'R4'),(147,'Conflicting'),(645,'Sable');
        create table calendar(day integer);insert into calendar values(230);
        create table health_conditions(id integer primary key,actor_id integer references actors(id),label text,onset_day integer,severity real);
        insert into health_conditions values(77,645,'Injury',222,20);
        create table claims(id integer primary key,key text unique,text text);
        create table evidence(id integer primary key,claim integer references claims(id),kind text,summary text,reliability real,source integer references actors(id),polarity text,metadata text);
        create table observations(actor integer references actors(id),claim integer references claims(id),evidence integer references evidence(id));
        create table events(id integer primary key,day integer,kind text,title text,data text,actor integer references actors(id),visibility text);
    """)


def evidence():
    ident=namespace(IDENTITY_WORKER)
    return recognized_accounts(ident.transmitted_subject_account,ident.description_match_score,ident.subject_account_conflict_read)


def write(root,name,body):
    p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body)


class RecognizedWitnessTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close)
        self.c.execute('pragma foreign_keys=on');fixture(self.c)
        self.belief=namespace(BELIEF_WORKER)
        self.sim=namespace(SIM_WORKER)
        self.mystery=namespace(MYSTERY_WORKER).MysteryGraph
        self.world=lambda:N(player_id='player')

    def test_native_worker_fixture_and_exact_arguments(self):
        physical=evidence()
        self.assertEqual(physical['conflict'],{'conflicting':True})
        self.assertEqual(physical['similarity'],.25)
        self.assertEqual([r['transmission']['depth'] for r in physical['reports']],[1,2,3,4])
        self.assertEqual([r['suspect_eid'] for r in physical['reports']],[140,140,140,None])
        self.assertEqual(physical['original']['description']['worn_items'][0]['item_id'],'secret-1')
        with tempfile.TemporaryDirectory() as d:
            path=Path(d);write(path,'game/__init__.py','');write(path,'game/identity_evidence.py',IDENTITY_WORKER)
            cmd=[sys.executable,str(CANDIDATE),'--profile','evidence-worker','--source',d]
            self.assertEqual(json.loads(subprocess.check_output(cmd)),physical)

    def test_witness_chain_no_anonymous_claim_and_conflict_metadata(self):
        physical=evidence();r=witness_chain(self.c,physical,self.belief)
        self.assertEqual(list(r['beliefs']),list(map(str,(99,143,144,145,146,147))))
        self.assertEqual([r['beliefs'][str(a)][0]['confidence'] for a in (143,144,145)],
                         [x['identity_confidence'] for x in physical['reports'][:3]])
        self.assertEqual(r['beliefs']['146'],[])
        self.assertEqual(r['beliefs']['147'][0]['stance'],'uncertain')
        contradictory=self.c.execute("select metadata from evidence where polarity='contradicts'").fetchone()[0]
        self.assertEqual(json.loads(contradictory),physical['conflicting'])
        self.assertEqual(self.c.execute('select count(*) from evidence').fetchone()[0],6)

    def test_false_attribution_and_zero_confidence_roll_back(self):
        original=digest(self.c)
        for mutation in [lambda p:p['reports'][1].update(suspect_eid=142),
                         lambda p:p['reports'][1].update(identity_confidence=0),
                         lambda p:p['reports'].pop()]:
            physical=evidence();mutation(physical)
            with self.assertRaises(AssertionError),self.c:
                self.c.execute('begin immediate');witness_chain(self.c,physical,self.belief)
            self.assertEqual(digest(self.c),original)

    def test_record_documents_only_injury(self):
        physical=evidence()
        for branch in ('testimony_only','medical_record'):
            self.c.execute('begin immediate')
            r=injury_mystery(self.c,branch,physical,self.sim,self.belief,self.world,N,N,self.mystery)
            expect=['confirmed'] if branch=='medical_record' else []
            self.assertEqual(r['inferred'],expect)
            self.assertEqual(r['day'],230)
            self.assertEqual(r['injury'],[77,'Injury',222,20])
            self.assertEqual(r['responsibility']['confidence'],physical['reports'][0]['identity_confidence'])
            kinds=self.c.execute('select claims.key,evidence.kind,evidence.reliability,evidence.metadata from evidence join claims on claims.id=evidence.claim order by evidence.id').fetchall()
            self.assertEqual(kinds[0][:3],('injury:645:140:responsibility','testimony',physical['reports'][0]['identity_confidence']))
            self.assertEqual(json.loads(kinds[0][3]),physical['reports'][0])
            self.assertEqual(len(kinds),1+bool(expect))
            if expect:self.assertEqual(kinds[1][:3],('injury:645:documented','observation',1.0))
            event=self.c.execute('select kind,visibility,data from events').fetchone()
            self.assertEqual(event[:2],('injury_investigation','private'))
            self.assertEqual(json.loads(event[2])['inferred'],expect)
            self.c.rollback()

    def test_invalid_inference_missing_record_or_unknown_subject_rejected(self):
        original=digest(self.c);physical=evidence()
        for branch,fact in [('testimony_only','confirmed'),('medical_record','culprit')]:
            bad=N(infer_events=lambda *args:[N(fact_id=fact)])
            with self.assertRaises(AssertionError),self.c:
                self.c.execute('begin immediate')
                injury_mystery(self.c,branch,physical,self.sim,self.belief,self.world,N,N,bad)
            self.assertEqual(digest(self.c),original)
        for mutate in [lambda:self.c.execute('delete from health_conditions'),
                       lambda:physical['reports'][0].update(suspect_eid=None)]:
            with self.assertRaises(AssertionError),self.c:
                self.c.execute('begin immediate');mutate()
                injury_mystery(self.c,'medical_record',physical,self.sim,self.belief,self.world,N,N,self.mystery)
            self.assertEqual(digest(self.c),original)

    def test_real_profile_processes_and_source_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);caerness=p/'caerness';bakerrrr=p/'bakerrrr';emergent=p/'emergent'
            write(caerness,'engine/__init__.py','')
            write(caerness,'engine/db.py',"""import os,sqlite3
def connect():return sqlite3.connect(os.environ['CAERNESS_DB_PATH'])
""")
            write(caerness,'engine/belief.py',BELIEF_WORKER)
            write(caerness,'engine/simulation.py',SIM_WORKER)
            write(bakerrrr,'game/__init__.py','')
            write(bakerrrr,'game/identity_evidence.py',IDENTITY_WORKER)
            write(bakerrrr,'engine/__init__.py','raise AssertionError("wrong engine selected")')
            write(emergent,'emergent_rpg/world/demo.py','from types import SimpleNamespace as N\ndef build_demo_world():return N(player_id="player")\n')
            write(emergent,'emergent_rpg/domain/models.py','from types import SimpleNamespace as Fact\nFactInferenceRule=Fact\n')
            write(emergent,'emergent_rpg/engine/mystery.py',MYSTERY_WORKER)
            source=p/'source.db'
            with sqlite3.connect(source) as c:fixture(c)
            original=source.read_bytes()
            def run(profile):
                dest=p/profile
                cmd=[sys.executable,str(CANDIDATE),'--profile',profile,'--source',str(caerness),
                     '--source',str(emergent),'--witness-source',str(bakerrrr),'--database',str(source),'--output',str(dest)]
                r=subprocess.run(cmd,capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertEqual(source.read_bytes(),original)
                return dest,json.loads((dest/'results.json').read_text())
            witness,r=run('witness-chain')
            self.assertEqual(r['beliefs']['146'],[])
            injury,r=run('injury-mystery')
            self.assertEqual(r['testimony_only']['inferred'],[])
            self.assertEqual(r['medical_record']['inferred'],['confirmed'])
            self.assertEqual(r['testimony_only']['responsibility'],r['medical_record']['responsibility'])
            for f,expected in [(witness/'witness.db',6),(injury/'testimony_only.db',1),(injury/'medical_record.db',2)]:
                with sqlite3.connect(f) as c:
                    self.assertEqual(c.execute('select count(*) from evidence').fetchone()[0],expected)
                    self.assertEqual(c.execute('pragma integrity_check').fetchone()[0],'ok')
                    self.assertEqual(c.execute('select day from calendar').fetchone()[0],230)
