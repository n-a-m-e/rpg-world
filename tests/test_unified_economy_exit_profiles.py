"""Synthetic historical economy, physiology and atomic movement regressions."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
from enum import Enum
import unittest

from migration.consolidated.meal_execution import planned_purchase,reload_planned_purchase,unified_meal,reload_unified_meal,initialize_motivation,project_motivation
from migration.consolidated.quest_lifecycle import council_settlement,need_projection
from migration.consolidated.movement_profiles import exit_site
from rpg_world.state import sha,digest

ROOT=Path(__file__).resolve().parents[1]/'migration/consolidated'
VAL=N(POSITIVE='positive')
SIM=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0])
HEALTH=N(build_health_packet=lambda c,a:{'functional_capacity':79.6})

class Memory:
    def load(self,p,apply_decay):
        assert not apply_decay
        self.data=json.loads(Path(p).read_text())
    def observe(self,**kw):
        self.data[kw['event_signature']]=.72
        return N(predicted_value=.72)
    def get_links_for_event(self,key):return [N(predicted_value=self.data[key])]
    def save(self,p,overwrite):Path(p).write_text(json.dumps(self.data,sort_keys=True))

def person(actor):return dict(condition={},preferences={},competencies={'recipes':{}},routine={})
def view(actor,d,condition,vals,*rest):
    assert actor=='142' and all(v['tick']==d and v['source']=='Caerness projection' for v in vals.values())
    return N(condition=dict(condition),vals={k:v['value'] for k,v in vals.items()})
class Planner:
    def choose(self,v):
        assert v.condition['health']==80
        recipe='prepare' if v.vals['food'] else 'purchase' if v.vals['shop_stock'] else 'wait'
        return {'selected':{'steps':[{'recipe':recipe}]}}
def expand(v,i,step,h):
    assert step['recipe']=='prepare' and h==3
    return {'food':v.vals['food']-1,'nourishment':v.condition['nourishment']+20},None
def score(ch,w,a):return dict(score=ch['activity_preferences'][a['action_type']])

def create(c,buyer,offer,qty,metadata=None):
    return c.execute("insert into merchant_trade_contracts(buyer,offer,quantity,status,metadata) values(?,?,?,'pending',?)",(buyer,offer,qty,json.dumps(metadata))).lastrowid
def dispatch(c,cid):
    buyer,offer,qty=c.execute('select buyer,offer,quantity from merchant_trade_contracts where id=?',(cid,)).fetchone()
    seller,price=c.execute('select seller,unit_price from merchant_trade_offers where id=?',(offer,)).fetchone()
    c.execute('update civilian_enterprises set cash=cash+? where id=?',(qty*price,seller))
    c.execute('update civilian_enterprises set cash=cash-? where id=?',(qty*price,buyer))
    c.execute('update commercial_stock set quantity=quantity-? where enterprise_id=? and good_id=2',(qty,seller))
    c.execute('update commercial_stock set quantity=quantity+? where enterprise_id=? and good_id=2',(qty,buyer))
    c.execute("update merchant_trade_contracts set status='fulfilled' where id=?",(cid,))
    c.execute("insert into enterprise_accounts values('merchant_contract',?,'variable audit time')",(cid,))
MERCHANT=N(create_trade_contract=create,dispatch_trade_contract=dispatch)
AGRI=N(_stock_upsert=lambda c,b,l,g,q,d:c.execute('update commercial_stock set quantity=quantity+? where enterprise_id=? and good_id=?',(q,b,g)))

class Asset(Enum):
    COIN='coin'
    FOOD='food'
class Ledger:
    def __init__(self):self.accounts={}
    def open_account(self,k,v):self.accounts[k]=dict(v)
    def seal(self):pass
    def transfer(self,a,b,asset,q,**kw):
        self.accounts[a][asset]-=q;self.accounts[b][asset]+=q
    def balance(self,a,k):return self.accounts[a].get(k,0)

def fixture(c):
    c.executescript("""
    create table calendar(day);insert into calendar values(302);
    create table actors(id primary key,current_location_id);insert into actors values(142,5),(645,5);
    create table civilian_enterprises(id primary key,cash,owner_actor_id);insert into civilian_enterprises values(113,4,645),(114,12,142);
    create table commercial_stock(enterprise_id,good_id,quantity);insert into commercial_stock values(113,2,18),(114,2,2);
    create table merchant_trade_offers(id primary key,seller,unit_price);insert into merchant_trade_offers values(1,113,2);
    create table merchant_trade_contracts(id integer primary key,buyer,offer,quantity,status,metadata);
    create table enterprise_accounts(source_kind,source_id,created_at);
    create table integration_checkpoint(id integer primary key,day,payload,memory,sha256);
    create table integration_receipts(event_key primary key,day,result);
    """)
    b=b'{"purchase:294":0.57}'
    s=dict(day=302,location=5,trade_fixture=[113,114,1],current_projection={'plan_status':'ready'})
    c.execute('insert into integration_checkpoint values(1,302,?,?,?)',(json.dumps(s),b,sha(b)));c.commit()

class EconomyProfiles(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close);fixture(self.c)

    def test_plan_purchase_then_prepare_and_unavailable(self):
        c=self.c
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            for branch in ('available','unavailable'):
                c.execute('begin immediate')
                r=planned_purchase(c,branch,SIM,MERCHANT,HEALTH,Memory,VAL,score,Planner,view,person,lambda *a:a,p)
                reload_planned_purchase(c,r,SIM,Memory,p)
                if branch=='available':
                    self.assertEqual(r['before'],[{'recipe':'purchase'}]);self.assertEqual(r['after'],[{'recipe':'prepare'}])
                    self.assertEqual(r['final'],[8,8,16,4]);self.assertEqual(r['expectation'],.72)
                else:
                    self.assertIsNone(r['contract']);self.assertEqual(r['final'],[4,12,0,2])
                    self.assertIsNone(r['expectation'])
                self.assertEqual(sum(r['initial'][:2]),sum(r['final'][:2]))
                self.assertEqual(sum(r['initial'][2:]),sum(r['final'][2:]))
                c.rollback()

    def test_unified_meal_updates_same_state_and_reloads(self):
        with TemporaryDirectory() as tmp:
            c=self.c;p=Path(tmp)
            with c:
                c.execute('begin immediate')
                r=unified_meal(c,SIM,HEALTH,AGRI,Memory,VAL,Planner,view,expand,lambda x:x,person,lambda *a:a,p)
            reload_unified_meal(c,r,SIM,Memory,p)
            self.assertEqual((r['stock_before'],r['stock_after'],r['supplier_stock']),(2,1,18))
            self.assertEqual(r['condition']['nourishment'],55);self.assertEqual(r['cash'],[4,12])
            self.assertEqual(r['learning'],.72)
            self.assertEqual(c.execute('select day from calendar').fetchone()[0],302)
            self.assertNotIn('current_projection',json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]))
            self.assertEqual(c.execute('select event_key from integration_receipts').fetchone()[0],'meal:301:142')

    def test_motivation_is_projection_not_persistent_drift(self):
        c=self.c
        with c:initialize_motivation(c)
        before=digest(c)
        def awake(ch,h):self.assertEqual(h,4);ch['needs'].update(hunger=88,fatigue=65)
        def sleep(ch,h):self.assertEqual(h,8);ch['needs'].update(hunger=96,fatigue=0)
        r=project_motivation(c,score,awake,sleep)
        self.assertTrue(r['projection_only']);self.assertEqual(r['initial']['hunger'],80)
        self.assertEqual(r['after']['hunger'],96);self.assertEqual(digest(c),before)

    def test_settlement_and_readonly_need_projection(self):
        c=self.c
        for approved in (True,False):
            c.execute('begin immediate')
            r=council_settlement(c,approved,SIM,MERCHANT,Ledger,Asset,lambda ids,votes:'adopted' if votes[0]=='yes' else 'rejected')
            self.assertEqual(r['quantity'],3 if approved else 0)
            self.assertEqual(r['after']['114'],dict(coin=6,food=5) if approved else dict(coin=12,food=2))
            before=digest(c)
            self.assertIsNone(council_settlement(c,approved,SIM,MERCHANT,Ledger,Asset,lambda *a:self.fail('duplicate vote')))
            self.assertEqual(digest(c),before)
            observed=[]
            class Tracker:
                poverty_days={}
                def update(self,w):
                    npc=w.npcs_in_order()[0];r=npc.history[0]
                    observed.append(r.unmet[Asset.FOOD])
                    assert w.ledger.balance('114',Asset.FOOD)==(5 if approved else 2)
                def persistent(self,w):return []
            x=need_projection(c,Tracker,Ledger,Asset,object,lambda w,b:None,'escrow')
            self.assertEqual(x['gap'],0 if approved else 3);self.assertEqual(observed,[x['gap']])
            self.assertEqual(digest(c),before);c.rollback()

    def test_settlement_actual_process_crash_replay(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'source.db'
            with sqlite3.connect(source) as c:fixture(c)
            original=source.read_bytes()
            for name in ('engine','questless/src/questless','questless/src/questless/sim'):
                d=p/name;d.mkdir(parents=True,exist_ok=True);(d/'__init__.py').touch()
            (p/'engine/db.py').write_text('import sqlite3,os\ndef connect():return sqlite3.connect(os.environ["CAERNESS_DB_PATH"])\n')
            (p/'engine/simulation.py').write_text('def current_day(c):return c.execute("select day from calendar").fetchone()[0]\n')
            # Reuse the exact synthetic operations from this test, not native engine code.
            import inspect
            (p/'engine/merchant.py').write_text('import json\n'+inspect.getsource(create)+inspect.getsource(dispatch)+
                '\ncreate_trade_contract=create\ndispatch_trade_contract=dispatch\n')
            (p/'questless/src/questless/sim/ledger.py').write_text('from enum import Enum\n'+inspect.getsource(Asset)+inspect.getsource(Ledger))
            worker=p/'vote.py';worker.write_text('import sys,json\nassert sys.argv[1]=="vote"\nprint(json.dumps("adopted" if sys.argv[5]=="yes" else "rejected"))\n')
            dest=p/'out'
            r=subprocess.run([sys.executable,str(ROOT/'quest_lifecycle.py'),'settlement','--fixtures',str(p),'--questless',str(p/'questless'),
                 '--caerness',str(p),'--database',str(source),'--output',str(dest),'--worker',str(worker)],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            result=json.loads((dest/'results.json').read_text())
            self.assertTrue(result['rollback'] and result['full_sql_equal'] and result['duplicate_noop'])
            self.assertEqual(result['continuous'],result['recovered'])
            self.assertEqual(result['continuous']['quantity'],3);self.assertEqual(result['rejected']['quantity'],0)
            self.assertEqual(source.read_bytes(),original)
            with sqlite3.connect(dest/'recovered.db') as c:
                self.assertEqual(c.execute('select created_at from enterprise_accounts').fetchone()[0],'campaign-day-302')

    def test_motivation_fresh_process_cli(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'source.db'
            with sqlite3.connect(source) as c:fixture(c)
            original=source.read_bytes()
            for name in ('aevum','aevum/character','aevum/axiom'):
                d=p/name;d.mkdir(parents=True,exist_ok=True);(d/'__init__.py').touch()
            (p/'aevum/character/decision.py').write_text('def score_self_directed_action(ch,w,a):return {"score":ch["activity_preferences"][a["action_type"]]}\n')
            (p/'aevum/axiom/resolution.py').write_text(
                'def apply_awake_need_drift(ch,h):assert h==4;ch["needs"].update(hunger=88,fatigue=65)\n'
                'def apply_sleep_need_recovery(ch,h):assert h==8;ch["needs"].update(hunger=96,fatigue=0)\n')
            dest=p/'out'
            r=subprocess.run([sys.executable,str(ROOT/'meal_execution.py'),'--profile','motivation','--database',str(source),
                '--output',str(dest),'--source',str(p)],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            report=json.loads((dest/'results.json').read_text())
            self.assertEqual(report['after']['hunger'],96);self.assertTrue(report['projection_only'])
            with sqlite3.connect(dest/'world.db') as c:
                tick,snapshot,h=c.execute('select tick,snapshot,sha256 from integration_aevum').fetchone()
                self.assertEqual(tick,302*48);self.assertEqual(sha(snapshot),h)
                self.assertEqual(json.loads(snapshot)['needs']['hunger'],80)
            self.assertEqual(source.read_bytes(),original)

    def test_council_rejects_native_mismatch_and_rolls_back(self):
        c=self.c;before=digest(c)
        def bad_dispatch(c,cid):
            dispatch(c,cid);c.execute('update commercial_stock set quantity=quantity+1 where enterprise_id=114')
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate')
            council_settlement(c,True,SIM,N(create_trade_contract=create,dispatch_trade_contract=bad_dispatch),Ledger,Asset,lambda *a:'adopted')
        self.assertEqual(digest(c),before)


def exit_fixture(c):
    c.executescript("""
    create table actors(id primary key,current_location_id);insert into actors values(142,134);
    create table locations(id primary key,notes);
    create table integration_position(actor_id primary key,site_id,x,y,day);insert into integration_position values(142,134,19,20,302);
    create table integration_checkpoint(day,payload);
    """)
    layout=json.dumps({'tiles':[[8]*30 for _ in range(30)],'rooms':[]})
    c.execute('insert into locations values(134,?)',(layout,))
    s=dict(location=134,exploration=dict(actor=142,site=134,parent=5,layout_hash=sha(layout)),
           current_projection=dict(locations=[134],interior_position=[19,20]))
    c.execute('insert into integration_checkpoint values(302,?)',(json.dumps(s),));c.commit()

class ExitProfiles(unittest.TestCase):
    def test_exit_path_invalid_rollback(self):
        with sqlite3.connect(':memory:') as c:
            exit_fixture(c);before=digest(c)
            ecology=N(_move_subject=lambda c,k,a,l:c.execute('update actors set current_location_id=? where id=?',(l,a)))
            with self.assertRaises(AssertionError),c:
                c.execute('begin immediate')
                exit_site(c,ecology,lambda *a:[(19,21)]*7+[(19,28)])
            self.assertEqual(digest(c),before)

    def test_actual_exit_process_crash_and_recovery(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/'source.db'
            with sqlite3.connect(source) as c:exit_fixture(c)
            before=source.read_bytes()
            for name in ('engine','brileta','brileta/util'):
                d=p/name;d.mkdir(parents=True,exist_ok=True);(d/'__init__.py').touch()
            (p/'engine/db.py').write_text('import sqlite3,os\ndef connect():return sqlite3.connect(os.environ["CAERNESS_DB_PATH"])\n')
            (p/'engine/ecology.py').write_text('def _move_subject(c,k,a,l):c.execute("update actors set current_location_id=? where id=?",(l,a))\n')
            (p/'brileta/util/pathfinding.py').write_text('def _astar(m,a,b):return [(19,y) for y in range(21,29)]\n')
            dest=p/'out'
            r=subprocess.run([sys.executable,str(ROOT/'movement_profiles.py'),'--profile','exit','--database',str(source),
                '--output',str(dest),'--caerness-source',str(p),'--brileta-source',str(p)],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            result=json.loads((dest/'results.json').read_text())
            self.assertTrue(result['rollback'] and result['full_sql_dump_equal'] and result['duplicate_noop'])
            self.assertEqual(len(result['exit']['path']),8);self.assertEqual(source.read_bytes(),before)

if __name__=='__main__':unittest.main()
