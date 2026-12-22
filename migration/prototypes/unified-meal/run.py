import sys,os,json,sqlite3,hashlib,tempfile
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src']]+[str(r/'replan/popsim-main/src')]
from engine import db,simulation,health,agriculture
from maxim.decisions.nac import NAc,Valence
from popsim.planning import BoundedPlanner,PerceivedState,expand,initial
from popsim.people import new_person,goal
dest=p/'world.db';dest.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_refresh/continuous.db') as a,sqlite3.connect(dest) as b:a.backup(b)
os.environ['CAERNESS_DB_PATH']=str(dest)
with db.connect() as c:
 c.execute('begin immediate');d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);seller,buyer,_=s['trade_fixture'];assert d==simulation.current_day(c)
 stock=lambda x:c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(x,)).fetchone()[0]
 cash=lambda x:c.execute('select cash from civilian_enterprises where id=?',(x,)).fetchone()[0]
 person=new_person('142');person['condition'].update(nourishment=35,rest=100,health=round(health.build_health_packet(c,142)['functional_capacity']))
 def view():
  vals={'cash':cash(buyer),'food':stock(buyer),'raw':0,'position':'bakery','shop_stock':stock(seller),'household_food':0,'social_partners':[],'worker':False}
  return PerceivedState('142',d,person['condition'],{k:{'value':v,'tick':d,'source':'Caerness projection','confidence':1} for k,v in vals.items()},[goal('142','nourishment','pressure',30,70)],person['preferences'],person['competencies']['recipes'],3,person['routine'],{'due':32,'fulfilled':True})
 v=view();plan=BoundedPlanner().choose(v)['selected']['steps'];assert plan[0]['recipe']=='prepare',plan
 before=stock(buyer);state,err=expand(v,initial(v),plan[0],3);assert state is not None,err
 c.execute('insert into integration_receipts values(?,?,?)',('meal:301:142',d,'prepare'));agriculture._stock_upsert(c,buyer,5,2,-1,d);assert stock(buyer)==state['food']==before-1
 person['condition'].update({k:state[k] for k in person['condition'] if k in state});after=BoundedPlanner().choose(view())['selected']['steps']
 f=p/'memory.json';f.write_bytes(blob);n=NAc();n.load(str(f),apply_decay=False);learn=n.observe(event_type='social',event_signature='meal:142',outcome_type='result',outcome_signature='prepared',outcome_valence=Valence.POSITIVE,delta_seconds=1.).predicted_value;n.save(str(f),overwrite=True);blob=f.read_bytes()
 result=dict(day=d,stock_before=before,stock_after=stock(buyer),supplier_stock=stock(seller),cash=[cash(seller),cash(buyer)],plan=plan,after=after,condition=person['condition'],learning=learn);s['meal']=result;s.pop('current_projection',None);c.execute('update integration_checkpoint set payload=?,memory=?,sha256=? where id=1',(json.dumps(s),blob,hashlib.sha256(blob).hexdigest()));c.commit()
with db.connect() as c:
 raw,b,h=c.execute('select payload,memory,sha256 from integration_checkpoint').fetchone();assert json.loads(raw)['meal']==result;assert hashlib.sha256(b).hexdigest()==h;f.write_bytes(b);n=NAc();n.load(str(f),apply_decay=False);assert n.get_links_for_event('meal:142')[0].predicted_value==learn;assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
(p/'results.json').write_text(json.dumps(result,indent=2));print(result)
