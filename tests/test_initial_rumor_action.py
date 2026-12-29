import json
import sqlite3
import unittest
from types import SimpleNamespace as N
from migration.consolidated.rumor_feedback import initial_rumor_action, rumor_scores


class InitialRumorActionTest(unittest.TestCase):
    def test_branches_and_first_option_ties(self):
        for value,expected in ((.8,'a'),(.2,'z'),(.5,'a')):
            with self.subTest(value=value):
                c=sqlite3.connect(':memory:'); self.addCleanup(c.close)
                c.row_factory=sqlite3.Row
                c.executescript('''create table calendar(day);insert into calendar values(306);
                  create table model_requests(id,input_json);
                  create table interactions(id,proposer_actor_id,recipient_actor_id,status);
                  insert into interactions values(1,140,99,'accepted');''')
                opts=[{'candidate_key':'a','target_actor_id':99,'utility_hint':2},
                      {'candidate_key':'z','target_actor_id':142,'utility_hint':2},
                      {'candidate_key':'rest','target_actor_id':None,'utility_hint':1}]
                proposals=[]; signatures=[]
                def create(c,actor,phase,provider):
                    self.assertEqual((actor,phase,provider),(140,'ACTIVE','chatgpt'))
                    c.execute('insert into model_requests values(1,?)',(json.dumps({'candidate_options':opts}),))
                    return {'request_id':1}
                def import_response(c,rid,response):
                    self.assertEqual(rid,1); proposals.append(json.loads(response))
                def apply(c,rid):
                    chosen=proposals[-1]['proposal']['candidate_key']
                    c.execute('insert into interactions values(2,140,?,?)',(99 if chosen=='a' else 142,'accepted'))
                    c.execute("insert into interactions values(3,645,140,'accepted')")
                    return {'applied':True}
                def advance(c,n):
                    self.assertEqual(n,7); c.execute('update calendar set day=day+?',(n,))
                def links(sig):
                    signatures.append(sig); return [N(predicted_value=value)]
                def score(char,world,action):
                    self.assertEqual(world,{'day':306,'hour':10})
                    self.assertEqual(char['needs'],{'connection':57,'fatigue':30})
                    self.assertEqual(action['satisfies'],{'fatigue':40} if action['name']=='rest' else {'connection':40})
                    return {'score':0 if action['name']=='rest' else char['activity_preferences']['socialize']}
                sim=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],advance_connection=advance)
                mg=N(create_decision_request=create,import_response=import_response,apply_model_request=apply)
                result=initial_rumor_action(c,sim,mg,N(get_links_for_event=links),score)
                self.assertEqual(signatures,['mediator:99'])
                self.assertEqual(result['choice']['key'],expected)
                self.assertEqual(proposals[-1]['proposal'],{'candidate_key':expected,'rationale':'Aevum score using saved report memory'})
                self.assertEqual((result['day_start'],result['day_end']),(306,313))
                self.assertEqual([i['id'] for i in result['interactions']],[2])
                self.assertEqual((result['integrity'],result['fk']),('ok',0))
                self.assertEqual(result['scores'][1]['score'],50)
                self.assertTrue(result['result']['applied'])

    def test_shared_scores_preserve_feedback_tie_policy(self):
        opts=[{'candidate_key':'a','target_actor_id':99,'utility_hint':2},
              {'candidate_key':'z','target_actor_id':142,'utility_hint':2}]
        scores=rumor_scores(None,N(current_day=lambda c:1),opts,lambda _:0.5,lambda *a:{'score':10})
        self.assertEqual(max(scores,key=lambda x:(x['score'],x['utility']))['key'],'a')
        self.assertEqual(max((x['score'],x['utility'],x['key']) for x in scores)[2],'z')

    def test_transmission_correction_and_local_memory(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from migration.consolidated.rumor_feedback import initial_rumor_branch
        for label in ('correction','no_correction'):
            with self.subTest(label=label), TemporaryDirectory() as root:
                c=sqlite3.connect(':memory:'); self.addCleanup(c.close)
                evidence=[]; learned=[]; logs=[]; relations={}; transmissions=[]
                class Rumor:
                    def __init__(self,content,actor,position,confidence_level):
                        self.content=content; self.confidence_level=confidence_level
                    def spread(self,sender,recipient,mutation_chance):
                        transmissions.append((sender,recipient,mutation_chance))
                        return self
                    def decay(self,n): self.confidence_level-=.1*n
                class Memory:
                    def observe(self,**kw):
                        self.value=1 if kw['outcome_valence']=='pos' else 0
                        learned.append(kw)
                    def get_links_for_event(self,event):
                        return [N(predicted_value=self.value)]
                    def save(self,path,overwrite):
                        Path(path).write_text(json.dumps({'value':self.value}))
                def add(c,cid,**kw):
                    evidence.append(kw); return len(evidence)
                def observe(c,actor,cid,eid):
                    stance='rejects' if evidence[eid-1].get('polarity')=='contradicts' else 'accepts'
                    return N(as_dict=lambda:{'stance':stance})
                def log(c,event):
                    logs.append(event); return len(logs)
                def effect(c,actor,target,day,**kw):
                    relations[actor]=kw['trust_delta']
                belief=N(ensure_claim=lambda *a:1,add_claim_evidence=add,observe_claim=observe)
                sim=N(current_day=lambda c:306,SimEvent=lambda *a,**kw:(a,kw),log_event=log)
                rel=N(relationship_view=lambda c,a,b:relations.get(a,0),record_relationship_effect=effect)
                result=initial_rumor_branch(c,label,Path(root),sim,belief,rel,Rumor,Memory,N(POSITIVE='pos',NEGATIVE='neg'))
                self.assertEqual(transmissions,[('437','140',0),('140','142',0),('142','143',0)])
                self.assertEqual(len(evidence),5 if label=='correction' else 3)
                self.assertEqual([round(x['reliability'],2) for x in evidence[:3]],[.8,.7,.6])
                self.assertEqual(result['memories'],{140:1 if label=='correction' else 0,142:0,143:0})
                self.assertEqual(relations,{140:4 if label=='correction' else -4,142:-4,143:-4})
                self.assertEqual([x[1]['visibility'] for x in logs],['private']*3)
                self.assertEqual(len(list(Path(root).glob('*.json'))),3)
                self.assertEqual(len(learned),3)
