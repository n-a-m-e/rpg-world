import json
import sqlite3
import unittest
from types import SimpleNamespace as N
from migration.consolidated.witness_inference import investigation_attempt
from rpg_world.state import digest, sha


class InvestigationAttemptTest(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.executescript('''
        create table integration_clock(day,tick); insert into integration_clock values(306,14690);
        create table integration_aevum(tick); insert into integration_aevum values(14690);
        create table actors(id,current_location_id); insert into actors values(142,12);
        create table integration_checkpoint(payload);
        create table integration_projection_registry(key,sha256);
        create table integration_receipts(event_key primary key,day,result);
        ''')
        self.payload={'current_projection':{'witness_inference':{'inferred':['followup'],'identity_verified':False,'anonymous_key':'unknown:142:14690','claim':93}},'other':{'food':8}}
        self.c.execute('insert into integration_checkpoint values(?)',(json.dumps(self.payload),))
        self.c.execute('insert into integration_projection_registry values(?,?)',('other',sha(json.dumps(self.payload['other'],sort_keys=True))))
        self.c.commit()
        self.steps=['observe']; self.expanded={'elapsed':2,'trajectory':['observed']}; self.views=[]

    def args(self):
        def choose(v,horizon):
            self.assertEqual(horizon,1)
            return {'selected':{'steps':self.steps}}
        def view(*args):
            self.views.append(args)
            return args
        def expand(v,state,step,horizon):
            self.assertEqual((state,step,horizon),('initial','observe',1))
            return self.expanded,'blocked'
        return (lambda:N(choose=choose),view,expand,lambda v:'initial',lambda s:s,
                lambda a:{'routine':{},'condition':{'hunger':1},'preferences':{},'competencies':{'recipes':[]}})

    def test_observation_persists_unresolved_and_rolls_back(self):
        before=digest(self.c)
        self.c.execute('begin immediate')
        x=investigation_attempt(self.c,*self.args())
        self.assertEqual((x['source_claim'],x['end_tick'],x['identity_verified']),(93,14692,False))
        self.assertEqual(x['trajectory'],['observed'])
        self.assertEqual(self.views[0][3]['position']['value'],'12')
        self.assertEqual(self.views[0][3]['anonymous_report']['value'],'unknown:142:14690')
        self.assertEqual(self.c.execute('select tick from integration_clock').fetchone(),(14692,))
        self.assertEqual(self.c.execute('select tick from integration_aevum').fetchone(),(14692,))
        self.assertEqual(self.c.execute('select * from integration_receipts').fetchone(),('investigate:142:14690',306,'observe'))
        s=json.loads(self.c.execute('select payload from integration_checkpoint').fetchone()[0])
        self.assertEqual(s['current_projection']['witness_inference'],self.payload['current_projection']['witness_inference'])
        self.assertEqual(s['current_projection']['investigation_attempt'],x)
        self.assertEqual(s['current_projection']['plan_status'],'invalidated')
        self.assertEqual(s['other'],self.payload['other'])
        self.c.rollback()
        self.assertEqual(digest(self.c),before)

    def test_rejects_invalid_plan_and_missing_evidence(self):
        for mutation in ('plan','expand','identity','registry','receipt'):
            with self.subTest(mutation=mutation):
                self.steps=['observe']; self.expanded={'elapsed':2,'trajectory':[]}
                self.c.execute('begin immediate')
                if mutation=='plan': self.steps=['travel']
                if mutation=='expand': self.expanded=None
                if mutation=='identity':
                    self.payload['current_projection']['witness_inference']['identity_verified']=True
                    self.c.execute('update integration_checkpoint set payload=?',(json.dumps(self.payload),))
                    self.payload['current_projection']['witness_inference']['identity_verified']=False
                if mutation=='registry': self.c.execute("update integration_projection_registry set sha256='wrong'")
                if mutation=='receipt': self.c.execute("insert into integration_receipts values('investigate:142:14690',306,'observe')")
                with self.assertRaises((AssertionError,sqlite3.IntegrityError)):
                    investigation_attempt(self.c,*self.args())
                self.c.rollback()
                self.assertEqual(self.c.execute('select tick from integration_clock').fetchone(),(14690,))
                self.assertEqual(self.c.execute('select count(*) from integration_receipts').fetchone(),(0,))
