import sys,os,json,sqlite3,hashlib,tempfile
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src']]+[str(r/'replan/popsim-main/src')]
from engine import db,simulation,health
from maxim.decisions.nac import NAc
from popsim.planning import BoundedPlanner,PerceivedState
from popsim.people import new_person,goal
out=[]
for mode in ['continuous','restart']:
 dest=p/(mode+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_discovery/1.0.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 def cycle(c):
  d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);assert d==simulation.current_day(c)
  memories=[(142,blob,h)]+c.execute('select actor_id,memory,sha256 from integration_actor_memory').fetchall()
  for actor,b,sha in memories:
   assert hashlib.sha256(b).hexdigest()==sha
   with tempfile.TemporaryDirectory() as tmp:
    f=Path(tmp)/'memory.json';f.write_bytes(b);n=NAc();n.load(str(f),apply_decay=False)
  seller,buyer,_=s['trade_fixture'];cash=lambda x:c.execute('select cash from civilian_enterprises where id=?',(x,)).fetchone()[0];stock=lambda x:c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(x,)).fetchone()[0];loc=lambda x:c.execute('select current_location_id from actors where id=?',(x,)).fetchone()[0]
  person=new_person('142');person['condition'].update(nourishment=35,rest=100,health=round(health.build_health_packet(c,142)['functional_capacity']))
  vals={'cash':cash(buyer),'food':0,'raw':stock(buyer),'position':'bakery' if loc(142)==loc(645) else 'home','shop_stock':stock(seller) if loc(142)==loc(645) else 0,'household_food':0,'social_partners':[],'worker':False}
  view=PerceivedState('142',d,person['condition'],{k:{'value':v,'tick':d,'source':'Caerness projection','confidence':1} for k,v in vals.items()},[goal('142','nourishment','pressure',30,70)],person['preferences'],person['competencies']['recipes'],3,person['routine'],{'due':32,'fulfilled':True});plan=BoundedPlanner().choose(view)['selected']['steps']
  projection=dict(day=d,locations=[loc(142),loc(645)],balances=[cash(seller),cash(buyer),stock(seller),stock(buyer)],plan=plan,restored_actors=[a for a,_,_ in memories],interior_status='invalidated: no authoritative interior entry',quest_status='historical: independent economy',knowledge_seen_day=s['memory']['645']['seen_day'])
  s['current_projection']=projection;c.execute('update integration_checkpoint set payload=? where id=1',(json.dumps(s),));c.commit();return projection
 if mode=='continuous':
  with db.connect() as c: a=cycle(c);b=cycle(c)
 else:
  with db.connect() as c:a=cycle(c)
  with db.connect() as c:b=cycle(c)
 assert a==b
 with db.connect() as c:assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
 out.append(b)
assert out[0]==out[1];(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
