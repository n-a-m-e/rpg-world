import json, sqlite3, unittest
from types import SimpleNamespace as N
from migration.consolidated.loom_checks import identity_review
from rpg_world.state import sha,digest

class IdentityReview(unittest.TestCase):
    def test_branches(self):
        for confidence,degree,expected in [(0,'success',False),(.8,'failure',False),(.8,'success',True)]:
            with self.subTest(confidence=confidence,degree=degree), sqlite3.connect(':memory:') as c:
                c.executescript('create table actors(id,current_location_id); insert into actors values(142,5),(645,5); create table integration_checkpoint(id,day,payload,memory,sha256); create table integration_receipts(key primary key,day,result);')
                c.execute('insert into integration_checkpoint values(1,7,?,?,?)',(json.dumps({'location':5}),b'm',sha(b'm'))); c.commit()
                calls=[]
                belief=N(ensure_claim=lambda *a: calls.append('claim') or 1,add_claim_evidence=lambda *a,**k:2,observe_claim=lambda *a:N(as_dict=lambda:{'stance':'accepts'}))
                sim=N(current_day=lambda c:7,SimEvent=lambda *a,**k:None,log_event=lambda *a:3)
                def evaluate(state,check,context):
                    self.assertEqual((state['worldSeed'],context,check['roll']['equation']),(0,5,'1d20+8')); return {'degree':degree,'roll':15}
                before=digest(c); c.execute('begin immediate')
                result,s,h=identity_review(c,{'reports':[{'identity_confidence':confidence}]},1,sim,belief,evaluate,lambda s,a,seed:seed)
                self.assertEqual(bool(calls),expected); self.assertFalse(result['cause_proven']); self.assertEqual(h,sha(b'm')); self.assertEqual(json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]),s)
                c.rollback(); self.assertEqual(digest(c),before)
