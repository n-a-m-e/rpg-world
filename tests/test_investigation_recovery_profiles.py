"""Synthetic tests for historic information and process-recovery profiles."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
import unittest

from migration.consolidated.informant_search import search_lead,confront,dispute_followup,unified_search,reload_unified_search
from rpg_world.state import sha,digest

ROOT=Path(__file__).resolve().parents[1]/'migration/consolidated'
VAL=N(POSITIVE='positive',NEGATIVE='negative')

class Memory:
    def __init__(self):
        self.links={'lead:198':.8,'lead:199':.2}
    def get_links_for_event(self,k):
        return [N(predicted_value=self.links[k])] if k in self.links else []
    def observe(self,**kw):
        self.links[kw['event_signature']]=.9 if kw['outcome_valence']=='positive' else .1
        return N(predicted_value=self.links[kw['event_signature']])
    def save(self,path,overwrite):Path(path).write_text(json.dumps(self.links))
    def load(self,path,apply_decay):assert not apply_decay;self.links=json.loads(Path(path).read_text())

class Rumor:
    def __init__(self,content,source,pos,confidence_level):
        self.content=content;self.source=source;self.confidence_level=confidence_level
    def spread(self,source,target,mutation_chance):
        assert source==self.source and target=='142' and mutation_chance==0
        return self
    def decay(self,n):self.confidence_level-=n*.1

def perceive(mem,key,name,where,*args):
    mem[key]={'where':where,'name':name}
    return 'perceived'

def score(ch,w,a):
    return dict(score=ch['activity_preferences'][a['action_type']])

class InvestigationProfiles(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close)
        self.c.executescript("""
        create table actors(id primary key,current_location_id);
        insert into actors values(142,12),(645,5),(198,12),(199,12),(99,12);
        create table locations(id primary key,name);insert into locations values(12,'Home'),(5,'Isles'),(51,'Elsewhere');
        create table calendar(day);insert into calendar values(250);
        create table travel(actor,location);
        create table events(id integer primary key,day,kind,title,data,actor);
        create table relationships(actor_a_id,actor_b_id,stance,trust);insert into relationships values(142,199,0,0);
        create table health_conditions(id,actor_id,onset_day,severity);insert into health_conditions values(77,645,230,20);
        create table claims(id integer primary key,key,text);
        create table testimony(id integer primary key,claim,kind,summary,reliability,source);
        """)
        self.stance='accepts'
        def start(c,kind,actor,lead,metadata):
            assert kind=='actor';c.execute('insert into travel values(?,?)',(actor,lead));return lead
        def advance(c,n):
            c.execute('update calendar set day=day+?',(n,))
            c.execute('update actors set current_location_id=(select location from travel where actor=actors.id) where id in(select actor from travel)')
            c.execute('delete from travel')
        def log(c,event):
            d,k,title,data,actor=event
            return c.execute('insert into events(day,kind,title,data,actor) values(?,?,?,?,?)',(d,k,title,data,actor)).lastrowid
        def event(d,k,title,data,source_actor_id,visibility):
            assert visibility=='private';return d,k,title,data,source_actor_id
        self.sim=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],advance_connection=advance,log_event=log,SimEvent=event)
        self.eco=N(start_travel=start)
        def claim(c,key,text):return c.execute('insert into claims(key,text) values(?,?)',(key,text)).lastrowid
        def evidence(c,cid,*,evidence_kind,summary,reliability,source_actor_id=None):
            return c.execute('insert into testimony(claim,kind,summary,reliability,source) values(?,?,?,?,?)',(cid,evidence_kind,summary,reliability,source_actor_id)).lastrowid
        self.belief=N(ensure_claim=claim,add_claim_evidence=evidence,observe_claim=lambda *a:N(as_dict=lambda:{'stance':self.stance}))
        def effect(c,a,b,day,**kw):
            self.assertEqual((a,b),(142,199))
            self.assertEqual(kw['source_kind'],'mediation')
            c.execute('update relationships set stance=stance+?,trust=trust+? where actor_a_id=? and actor_b_id=?',(kw['stance_delta'],kw['trust_delta'],a,b))
        self.rel=N(record_relationship_effect=effect)

    def test_search_only_uses_local_presence_and_authored_leads(self):
        c=self.c
        for branch,stance,found,plan in [('accurate','accepts',True,5),('misleading','accepts',False,51),('none','accepts',False,None),('accurate','rejects',False,None)]:
            with self.subTest(branch=branch,stance=stance):
                self.stance=stance;c.execute('begin immediate')
                statements=[];c.set_trace_callback(statements.append)
                r=search_lead(c,branch,{'645':{'where':'12'}},self.sim,self.eco,self.belief,Rumor,perceive)
                c.set_trace_callback(None)
                self.assertTrue(all('current_location_id=?' in q or 'current_location_id=' in q and 'select 1 from actors' in q for q in statements if 'select' in q.lower() and 'id=645' in q))
                self.assertEqual(r['plan'],plan);self.assertEqual(r['found'],found)
                self.assertEqual(r['trace'][-1]['day'],269)
                self.assertEqual(r['memory']['645']['where'],'5' if found else '12')
                self.assertEqual(c.execute('select count(*) from testimony').fetchone()[0],int(branch!='none'))
                c.rollback()
        c.execute('update actors set current_location_id=12 where id=645')
        r=search_lead(c,'accurate',{'645':{'where':'12'}},self.sim,self.eco,self.belief,Rumor,perceive)
        self.assertTrue(r['found']);self.assertIsNone(r['plan']);self.assertEqual(len(r['trace']),2)

    def test_dispute_returns_then_updates_only_on_resolution(self):
        c=self.c
        for skill,full in [(1,False),(4,True)]:
            c.execute('begin immediate');c.execute('update actors set current_location_id=51 where id=142')
            n=Memory()
            r=confront(c,skill,n,self.sim,self.eco,self.rel,lambda x:{'resolution':['full_success' if full else 'partial','x']},VAL)
            self.assertEqual(r['relationship'],[8,5] if full else [-8,-5])
            self.assertEqual(r['expectation'],.9 if full else .1)
            r2=dispute_followup(c,n,self.sim,score)
            self.assertEqual(r2['choice'],'reconcile' if full else 'family')
            self.assertEqual(r2['day'],251)
            self.assertEqual(r2['values']['lead:199'],.2)
            c.rollback()

    def test_checkpoint_search_and_reload_strict_evidence(self):
        with TemporaryDirectory() as tmp:
            c=self.c;p=Path(tmp);n=Memory()
            def infer(w,actor,tick):
                self.assertEqual(tick,1)
                self.assertEqual(w.player_known_facts,{'record','presence'})
                self.assertEqual(set(w.facts),{'record','presence','confirmed'})
                self.assertEqual(w.inference_rules['verify'].conclusion,'confirmed')
                return [N(fact_id='confirmed')]
            args=(self.sim,self.eco,self.belief,Rumor,perceive,score,VAL,lambda:N(player_id='p'),N,N,N(infer_events=infer),p/'memory.json')
            with c:
                c.execute('begin immediate')
                start=unified_search(c,n,{'645':{'where':'12'}},*args)
            r=reload_unified_search(c,start,self.sim,Memory,p/'restored.json')
            self.assertEqual((r['start'],r['end']),(250,251))
            s=r['checkpoint'];self.assertEqual(s['source'],198)
            self.assertEqual(s['memory']['645']['where'],'5')
            self.assertEqual(s['inferred'],['confirmed'])
            self.assertEqual([x['kind'] for x in s['trace']],['source_selection','lead_received','search_result','medical_inference'])
            self.assertEqual(p.joinpath('memory.json').read_bytes(),p.joinpath('restored.json').read_bytes())
            self.assertEqual(c.execute("select text from claims where key='injury:645:documented'").fetchone()[0],'Injury documented; responsibility unresolved')
            c.execute("update integration_checkpoint set sha256='bad'")
            with self.assertRaises(AssertionError):reload_unified_search(c,start,self.sim,Memory,p/'restored.json')

    def test_checkpoint_rejects_false_lead_and_rolls_back(self):
        with TemporaryDirectory() as tmp:
            n=Memory();n.links={'lead:198':.2,'lead:199':.8}
            c=self.c;before=digest(c)
            with self.assertRaises(AssertionError),c:
                c.execute('begin immediate')
                unified_search(c,n,{'645':{'where':'12'}},self.sim,self.eco,self.belief,Rumor,perceive,score,VAL,
                    lambda:self.fail('no medical inference before encounter'),N,N,None,Path(tmp)/'memory.json')
            self.assertEqual(digest(c),before)

def checkpoint_fixture(c):
    c.executescript("""
    create table actors(id primary key,current_location_id);insert into actors values(142,5),(645,5);
    create table calendar(day);insert into calendar values(294);
    create table integration_checkpoint(id integer primary key,day,payload,memory,sha256);
    """)
    blob=b'{}';c.execute('insert into integration_checkpoint values(1,294,?,?,?)',(json.dumps(dict(day=294,location=5)),blob,sha(blob)))
    c.commit()

class AtomicProfiles(unittest.TestCase):
    def test_real_checkpoint_process_crashes_and_duplicate(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'source.db'
            with sqlite3.connect(source) as c:checkpoint_fixture(c)
            original=source.read_bytes()
            dest=p/'out'
            r=subprocess.run([sys.executable,str(ROOT/'verify_recovery.py'),'checkpoint-atomic','--base',str(source),'--output',str(dest)],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            d=json.loads((dest/'results.json').read_text())
            self.assertEqual([x['exit'] for x in d['cases'][:3]],[71,72,0])
            self.assertEqual(d['cases'][0]['state'],d['baseline'])
            self.assertEqual(d['cases'][1]['state'],d['baseline'])
            self.assertEqual(d['cases'][2]['state'],d['cases'][3]['state'])
            self.assertEqual(source.read_bytes(),original)

    def test_native_trade_real_process_crashes_with_synthetic_upstream(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'source.db'
            with sqlite3.connect(source) as c:
                checkpoint_fixture(c)
                c.executescript("""
                create table integration_receipts(event_key primary key,day,result);
                create table civilian_enterprises(id integer primary key,cash);
                create table commercial_stock(id integer primary key,enterprise_id,good_id,quantity);
                create table merchant_trade_offers(id integer primary key,seller,stock,quantity,price);
                create table merchant_trade_contracts(id integer primary key,offer_id,buyer,quantity);
                """)
            original=source.read_bytes();up=p/'up'
            for name in ('engine','maxim','maxim/decisions'):
                x=up/name;x.mkdir(parents=True,exist_ok=True);(x/'__init__.py').touch()
            (up/'engine/db.py').write_text('import sqlite3,os\ndef connect():return sqlite3.connect(os.environ["CAERNESS_DB_PATH"])\n')
            (up/'engine/simulation.py').write_text('def current_day(c):return c.execute("select day from calendar").fetchone()[0]\n')
            (up/'engine/civilian.py').write_text('def create_enterprise(c,*a,**kw):return c.execute("insert into civilian_enterprises(cash) values(?)",(kw["cash"],)).lastrowid\n')
            (up/'engine/agriculture.py').write_text('def _stock_upsert(c,seller,loc,good,qty,day):return c.execute("insert into commercial_stock(enterprise_id,good_id,quantity) values(?,?,?)",(seller,good,qty)).lastrowid\n')
            (up/'engine/merchant.py').write_text("""
def create_trade_offer(c,seller,stock,qty,price):
 return c.execute('insert into merchant_trade_offers(seller,stock,quantity,price) values(?,?,?,?)',(seller,stock,qty,price)).lastrowid
def create_trade_contract(c,buyer,offer,qty):
 return c.execute('insert into merchant_trade_contracts(offer_id,buyer,quantity) values(?,?,?)',(offer,buyer,qty)).lastrowid
def dispatch_trade_contract(c,cid):
 offer,buyer,qty=c.execute('select offer_id,buyer,quantity from merchant_trade_contracts where id=?',(cid,)).fetchone()
 seller,stock,price=c.execute('select seller,stock,price from merchant_trade_offers where id=?',(offer,)).fetchone()
 c.execute('update civilian_enterprises set cash=cash+? where id=?',(qty*price,seller))
 c.execute('update civilian_enterprises set cash=cash-? where id=?',(qty*price,buyer))
 c.execute('update commercial_stock set quantity=quantity-? where id=?',(qty,stock))
 c.execute('insert into commercial_stock(enterprise_id,good_id,quantity) values(?,2,?)',(buyer,qty))
""")
            (up/'maxim/decisions/nac.py').write_text("""
import json
from pathlib import Path
from types import SimpleNamespace as N
Valence=N(POSITIVE='positive')
class NAc:
 def load(self,p,apply_decay):self.m=json.loads(Path(p).read_text())
 def observe(self,**kw):
  assert kw['event_signature']=='purchase:294' and kw['outcome_signature']=='fulfilled'
  self.m[kw['event_signature']]=.57
  return N(predicted_value=.57)
 def save(self,p,overwrite):Path(p).write_text(json.dumps(self.m))
 def get_links_for_event(self,k):return [N(predicted_value=self.m[k])]
""")
            dest=p/'out'
            r=subprocess.run([sys.executable,str(ROOT/'verify_recovery.py'),'native-atomic','--source',str(up),'--base',str(source),'--output',str(dest)],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            d=json.loads((dest/'results.json').read_text())
            self.assertEqual([x['exit'] for x in d['cases'][:3]],[71,72,0])
            self.assertEqual(d['cases'][0]['state'],d['baseline'])
            self.assertEqual(d['cases'][1]['state'],d['baseline'])
            self.assertEqual(d['cases'][2]['state']['cash'],[4,12])
            self.assertEqual(d['cases'][2]['state']['stock'],[18,2])
            self.assertEqual(d['cases'][2]['state'],d['cases'][3]['state'])
            self.assertTrue(d['reload'])
            self.assertEqual(source.read_bytes(),original)

if __name__=='__main__':unittest.main()
