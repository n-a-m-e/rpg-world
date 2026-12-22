import sys,os,sqlite3,json
from pathlib import Path
p=Path(__file__).parent;b=p.parent/'quest_bridge';q=next((b/'src').iterdir());sys.path[:0]=[str(p.parent/'retest/src/Caerness-master'),str(q/'src')]
from engine import db,simulation,opportunity
from questless import Simulation
s=Simulation.load(b/'shortfall.quest'); dest=p/'world.db';dest.unlink(missing_ok=True)
with sqlite3.connect(b/'shortfall.db') as a,sqlite3.connect(dest) as z:a.backup(z)
os.environ['CAERNESS_DB_PATH']=str(dest)
rows=json.loads((b/'results.json').read_text())['shortfall']['food']; out={};
with db.connect() as c:
 day=simulation.current_day(c); print('day',day,'quest',s.day,'player',s.player(),flush=True)
 r=max(rows,key=lambda r:s.quote(r['id']).profit);cid=r['id'];pid=r['proposal'];ct=s.contract(cid)
 opportunity.add_term(c,pid,'supply_commitment',value={'quantity':ct.qty,'good':'food','external_contract':cid});iid=opportunity.present_proposal(c,pid);from engine.interactions import apply_player_response; a=apply_player_response(c,iid,99,'accept',day);s.accept(cid)
 try:s.accept(cid);raise AssertionError('duplicate accepted')
 except Exception as e:
  if isinstance(e,AssertionError):raise
  out['duplicate_rejected']=str(e)
 cash=s.player()['coin'];arrival=s.caravan('food',ct.qty);out.update(contract=cid,quantity=ct.qty,reward=ct.reward,cost=cash-s.player()['coin'],arrival=arrival,agreement=str(a))
 timeline=[]
 for i in range(10):
  s.step();simulation.advance_connection(c,1);d=simulation.current_day(c)
  if str(s.contract(cid).status)=='accepted' and s.player()['goods'].get('food',0)>=ct.qty:s.deliver(cid)
  for r in rows:
   status=str(s.contract(r['id']).status); target={'expired':'expired','fulfilled':'fulfilled'}.get(status)
   if target:
    c.execute('update opportunity_proposals set status=?,fulfilled_day=case when ?=\'fulfilled\' then ? else fulfilled_day end where id=? and status!=?',(target,target,d,r['proposal'],target))
    if target=='fulfilled':c.execute("update opportunity_agreements set status='fulfilled',end_day=? where proposal_id=? and status='active'",(d,r['proposal']))
  timeline.append({'day':d,'quest_day':s.day,'status':str(s.contract(cid).status),'expired':sum(str(s.contract(r['id']).status)=='expired' for r in rows)})
 out.update(timeline=timeline,cash=s.player()['coin'],statuses=[dict(x) for x in c.execute('select status,count(*) n from opportunity_proposals group by status')],integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()),interaction_status=c.execute('select status from interactions where id=?',(iid,)).fetchone()[0]);s.save(p/'final.quest');out['reload']=Simulation.load(p/'final.quest').summary()['state_hash']==s.summary()['state_hash']
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out),flush=True)
