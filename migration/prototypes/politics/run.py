import sys,os,json,sqlite3,subprocess,hashlib
from pathlib import Path
p=Path(__file__).parent;r=p.parent;q=next((r/'quest_bridge/src').iterdir());sys.path[:0]=[str(r/'retest/src/Caerness-master'),str(q/'src')]
from engine import db,simulation,opportunity
from questless import Simulation
out=[]
for difficulty in [1,5]:
 dest=p/f'{difficulty}.db';dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_explore/100.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);assert d==simulation.current_day(c);assert hashlib.sha256(blob).hexdigest()==h
  seller,buyer,offer=s['trade_fixture'];stock=c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(seller,)).fetchone()[0]
  mission=json.loads(subprocess.check_output([sys.executable,str(p/'worker.py'),'spy',str(difficulty)]));success=bool(mission['rewards'].get('intel_gathered'));vote=json.loads(subprocess.check_output([sys.executable,str(p/'worker.py'),'vote','142','645','140','yes' if success else 'no','yes','no']))
  # Questless is a proposal generator, not an authoritative economy. Restore same scenario snapshot in both branches.
  qs=Simulation.load(r/'quest_bridge/shortfall.quest');offset=d-qs.day;qs.step(7);simulation.advance_connection(c,7);end=simulation.current_day(c);assert end==qs.day+offset
  candidates=[x for x in qs.contracts() if str(x.status)=='open' and str(x.good)=='food'];posted=[]
  if vote=='adopted':
   for ct in candidates[:1]:
    cid=ct.id;pid=opportunity.create_proposal(c,142,'commission','trade',f'Council procurement {cid}',target_actor_id=645,metadata={'external_contract':cid,'quantity':ct.qty,'reward':ct.reward});posted.append(pid)
  qs.save(p/f'{difficulty}.quest');qb=(p/f'{difficulty}.quest').read_bytes();assert Simulation.load(p/f'{difficulty}.quest').summary()['state_hash']==qs.summary()['state_hash']
  result=dict(start=d,end=end,mission=mission,vote=vote,stock_at_start=stock,quest_day=qs.day,offset=offset,candidates=len(candidates),posted=posted,quest_hash=hashlib.sha256(qb).hexdigest());s['politics']=result;s['quest_save_hex']=qb.hex();s['day']=end;s['location']=c.execute('select current_location_id from actors where id=142').fetchone()[0];simulation.log_event(c,simulation.SimEvent(end,'council_procurement','Council procurement',json.dumps(result),source_actor_id=142,visibility='private'));c.execute('update integration_checkpoint set day=?,payload=? where id=1',(end,json.dumps(s)));c.commit()
 with db.connect() as c:
  day,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();assert day==simulation.current_day(c)==end;assert hashlib.sha256(blob).hexdigest()==h;assert hashlib.sha256(bytes.fromhex(json.loads(raw)['quest_save_hex'])).hexdigest()==result['quest_hash'];assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
 out.append(result);print(result,flush=True)
(p/'results.json').write_text(json.dumps(out,indent=2))
