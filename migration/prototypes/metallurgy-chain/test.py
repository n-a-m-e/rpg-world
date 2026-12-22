import os,sys,json,sqlite3,subprocess
from pathlib import Path
p=Path(__file__).parent;root=p.parent
physical=json.loads(subprocess.check_output([sys.executable,str(p/'physical.py')],env={**os.environ,'PYTHONPATH':str(root/'newtests/genesis-engine-main/runtime')}))
sys.path.insert(0,str(root/'newtests/Caerness-master'))
from engine import db,simulation,craft,civilian,agriculture
out=[]
for spec in physical+[dict(physical[-1],name='missing_fuel')]:
 dest=p/(spec['name']+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(root/'chain_next/success.db') as a,sqlite3.connect(dest) as z:a.backup(z)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  day=simulation.current_day(c);loc=15
  ent=civilian.create_enterprise(c,'Experimental smelter','merchant_house',location_id=loc,cash=100,owner_actor_id=99)
  def good(key):return c.execute('insert into market_goods(good_key,name,category,base_price,unit) values(?,?,?,?,?)',(key,key,'material',2,'kg')).lastrowid
  ore,fuel,iron=[good('lab-'+k) for k in ['hematite','charcoal','iron']]
  agriculture._stock_upsert(c,ent,loc,ore,5,day)
  if spec['name']!='missing_fuel':agriculture._stock_upsert(c,ent,loc,fuel,spec['fuel'],day)
  rid=craft.create_recipe(c,'lab-smelt','Smelt hematite',iron,output_quantity=spec['iron'])
  for g,k,q in [(ore,'ore',5),(fuel,'fuel',spec['fuel'])]:craft.add_recipe_input(c,rid,g,group_key=k,units_per_batch=q)
  site=civilian.add_production_site(c,ent,iron,capacity_per_30=300,efficiency=100,skilled_labor=100);craft.bind_recipe_to_site(c,site,rid)
  oid=craft.create_production_order(c,site,spec['iron'],recipe_id=rid);craft.process_order(c,oid,day);simulation.advance_connection(c,3)
  r=dict(spec,order=dict(c.execute('select status,blocked_reason from craft_production_orders where id=?',(oid,)).fetchone()),consumed=c.execute('select sum(quantity_consumed) from craft_input_reservations where order_id=?',(oid,)).fetchone()[0],produced=c.execute('select sum(quantity) from craft_output_lots where order_id=?',(oid,)).fetchone()[0],integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
  out.append(r);print(r,flush=True)
(p/'results.json').write_text(json.dumps(out,indent=2))
