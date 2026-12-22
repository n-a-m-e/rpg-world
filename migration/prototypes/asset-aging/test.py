import sys,os,sqlite3,json,types
from pathlib import Path
p=Path(__file__).parent
sys.path.insert(0,'/mnt/data/newtests/genesis-engine-main/runtime')
from engine.material_aging import MaterialAgingRegistry,save_aging_state,load_aging_state
# Both upstream packages use the name engine; retain imported objects, isolate namespace.
for k in list(sys.modules):
 if k=='engine' or k.startswith('engine.'): del sys.modules[k]
sys.path.insert(0,'/mnt/data/newtests/Caerness-master')
from engine import db,opportunity,simulation
out={}
for branch in ['continuous','restored']:
 folder=p/branch;folder.mkdir(exist_ok=True);dest=folder/'world.db';dest.unlink(missing_ok=True)
 with sqlite3.connect('/mnt/data/chain_next/success.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 reg=MaterialAgingRegistry(); sim=types.SimpleNamespace(_aging_registry=reg)
 with db.connect() as c:
  mapping={}; rows=[]
  for i,(name,mat,exposure,owner) in enumerate([('plain iron','alloy_Fe98C2','humid_air',1),('oiled iron','alloy_Fe98C2','humid_air',2),('coastal iron','alloy_Fe98C2','salt_water',1),('bronze','alloy_Cu70Sn30','humid_air',1),('oak','wood_oak','wet_soil',1)]):
   inst=reg.spawn(i+1,mat,owner,0,exposure); aid=opportunity.register_asset(c,'test_equipment',name,owner_actor_id=99,location_id=15,quality=100,public_visibility=100,offered_for_sale=True,metadata={'aging_instance':inst.instance_id});mapping[aid]=inst.instance_id
  reg.teach_practice(2,'oiling')
  for year in [1,2,5]:
   reg.tick(year*365*86400)
   for aid,iid in mapping.items():
    inst=reg.instance(iid);c.execute('update strategic_assets set quality=? where id=?',(100*inst.integrity,aid))
   sid=opportunity.create_search(c,140,'asset','test_equipment',min_quality=80)
   found=opportunity.discover_search(c,sid)
   rows.append({'year':year,'quality':{r[0]:r[1] for r in c.execute('select name,quality from strategic_assets where id in (%s)'%','.join(map(str,mapping)))},'eligible':[r['name'] for r in found]})
   c.commit();assert save_aging_state(sim,str(folder))
   if branch=='restored':
    sim=types.SimpleNamespace(_aging_registry=MaterialAgingRegistry());assert load_aging_state(sim,str(folder));reg=sim._aging_registry
  out[branch]={'rows':rows,'integrity':c.execute('pragma integrity_check').fetchone()[0],'fk':len(c.execute('pragma foreign_key_check').fetchall())}
out['equal']=out['continuous']==out['restored'];assert out['equal'];(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
