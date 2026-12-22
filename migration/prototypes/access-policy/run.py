import sqlite3,json,hashlib,sys,glob,subprocess,os
from pathlib import Path
import numpy as np
p=Path(__file__).parent;r=p.parent;f=p/'world.db'
sys.path.insert(0,glob.glob(str(r/'unified_explore/src/brileta-*'))[0]);from brileta.util.pathfinding import _astar
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
def project(c):
 raw=c.execute('select notes from locations where id=134').fetchone()[0];l=json.loads(raw);tick=c.execute('select tick from integration_clock').fetchone()[0];policy=json.loads(c.execute('select policy from integration_access_policy where site=134').fetchone()[0]);rooms=c.execute('select room_id,room_index,layout_hash,geometry from integration_rooms order by room_index').fetchall();assert all(h==sha(raw) and json.loads(g)==l['rooms'][i] for _,i,h,g in rooms);actors=[142,645];assert all(c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]==5 for a in actors)
 prop={'id':'134','kind':'building','owner_eid':policy['owner'],'x':0,'y':0,'z':0,'metadata':{'archetype':'tavern','public':True,'access_controller_hours':policy['hours'],'footprint':{'left':0,'top':0,'right':l['width']-1,'bottom':l['height']-1}}}
 rows=json.loads(subprocess.check_output([sys.executable,str(p/'worker.py')],input=json.dumps(dict(layout=l,prop=prop,actors=actors,hour=tick%48//2)).encode(),env={**os.environ,'PYTHONPATH':glob.glob(str(r/'injury_mystery/src/bakerrrr-*'))[0]}));paths={}
 for a in actors:
  mask=np.isin(np.array(l['tiles']).T,[8,14,20,21,22,49,50,57,58,59]).astype(np.int16)
  for row in rows:
   if row['actor']==a and not row['permitted']:
    g=l['rooms'][row['room']];mask[g['x']:g['x']+g['w'],g['y']:g['y']+g['h']]=0
  paths[str(a)]={}
  for name,end in [('common',(19,20)),('kitchen',(24,20))]:
   path=[list(map(int,q)) for q in _astar(mask,(19,28),end)] if mask[19,28] and mask[end] else []
   paths[str(a)][name]=path
 return dict(tick=tick,policy=policy,layout_hash=sha(raw),rows=rows,paths=paths)
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:assert project(c)==json.loads(c.execute('select payload from integration_access_projection').fetchone()[0]);print('fresh process identical')
 sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_room_paths/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('pragma foreign_keys=on');c.execute('create table integration_access_policy(site integer primary key references locations(id),policy text not null)');c.execute('create table integration_access_projection(site integer primary key references integration_access_policy(site),payload text not null)');policy=dict(owner=None,hours=[0,23],provenance='configured provisional public inn; no owner asserted');c.execute('insert into integration_access_policy values(134,?)',(json.dumps(policy),));v=project(c);c.execute('insert into integration_access_projection values(134,?)',(json.dumps(v,sort_keys=True),));c.commit();print('baseline',v['tick'],[(a,sum(x['permitted'] for x in v['rows'] if x['actor']==a)) for a in [142,645]],v['paths']);c.execute('begin');c.execute('update integration_access_policy set policy=?',(json.dumps(dict(owner=142,hours=[14,2],provenance='counterfactual only')),));w=project(c);print('counterfactual',[(a,sum(x['permitted'] for x in w['rows'] if x['actor']==a)) for a in [142,645]],w['paths']);assert w!=v;c.rollback();assert project(c)==v;assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();print('rollback and integrity passed')
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
