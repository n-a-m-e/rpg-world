import sys,os,sqlite3,json
from pathlib import Path
p=Path(__file__).parent;b=p.parent/'quest_bridge';r=p.parent/'retest/src';q=next((b/'src').iterdir());sys.path[:0]=[str(r/'Caerness-master'),str(q/'src'),str(r/'Aevum-main/src'),str(r/'Maxim-main/src')]
from engine import db,simulation,opportunity
from engine.interactions import apply_player_response
from questless import Simulation
from maxim.decisions.nac import NAc
from aevum.character.decision import score_self_directed_action
out={}
for branch,needs in [('equal',{140:60,645:60}),('urgent',{140:60,645:90})]:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(b/'shortfall.db') as a,sqlite3.connect(dest) as z:a.backup(z)
 os.environ['CAERNESS_DB_PATH']=str(dest);s=Simulation.load(b/'shortfall.quest');rows=json.loads((b/'results.json').read_text())['shortfall']['food'];row=max([x for x in rows if str(s.contract(x['id']).status)=='open'],key=lambda x:s.quote(x['id']).profit);cid=row['id'];ct=s.contract(cid)
 with db.connect() as c:
  day=simulation.current_day(c);scores=[]
  for actor in needs:
   n=NAc();path=p.parent/('delayed/delayed-memory.json' if actor==140 else 'buyer_response/loyalty-645.json');n.load(str(path),apply_decay=False);links=n.get_links_for_event('partner:142' if actor==140 else 'supplier:140');v=links[0].predicted_value if links else .5
   char={'needs':{'hunger':needs[actor],'connection':50},'traits':{'rule_obedience':0},'activity_preferences':{'work':100*v,'family_duty':50},'recent_actions':[]};actions=[{'name':'quest','action_type':'work','satisfies':{'hunger':40}},{'name':'family','action_type':'family_duty','satisfies':{'connection':40}}];sc={a['name']:score_self_directed_action(char,{'day':day,'hour':10},a)['score'] for a in actions};scores.append(dict(actor=actor,memory=v,scores=sc,choice=max(sc,key=sc.get)))
  eligible=[x for x in scores if x['choice']=='quest'];winner=max(eligible,key=lambda x:x['scores']['quest']-x['scores']['family'])['actor'];pid=opportunity.create_proposal(c,142,'commission','trade',f'Competitive procurement {cid}',target_actor_id=winner,metadata={'external_contract':cid,'quantity':ct.qty,'reward':ct.reward});opportunity.add_term(c,pid,'supply_commitment',value={'quantity':ct.qty,'good':'food','external_contract':cid});iid=opportunity.present_proposal(c,pid);apply_player_response(c,iid,winner,'accept',day);s.accept(cid)
  cash=s.player()['coin'];s.caravan('food',ct.qty);cost=cash-s.player()['coin'];expired=[]
  for i in range(30):
   s.step();simulation.advance_connection(c,1);d=simulation.current_day(c)
   if str(s.contract(cid).status)=='accepted' and s.player()['goods'].get('food',0)>=ct.qty:s.deliver(cid)
   for x in rows:
    if str(s.contract(x['id']).status)=='expired' and x['id'] not in expired:
     expired.append(x['id']);c.execute("update opportunity_proposals set status='expired' where id=? and status='draft'",(x['proposal'],))
   if str(s.contract(cid).status)=='fulfilled':c.execute("update opportunity_proposals set status='fulfilled',fulfilled_day=? where id=? and status!='fulfilled'",(d,pid));c.execute("update opportunity_agreements set status='fulfilled',end_day=? where proposal_id=? and status='active'",(d,pid))
  s.save(p/(branch+'.quest'));out[branch]=dict(scores=scores,winner=winner,contract=cid,qty=ct.qty,reward=ct.reward,cost=cost,status=str(s.contract(cid).status),expired=expired,day=d,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()),reload=Simulation.load(p/(branch+'.quest')).summary()['state_hash']==s.summary()['state_hash']);print(out[branch],flush=True)
(p/'results.json').write_text(json.dumps(out,indent=2))
