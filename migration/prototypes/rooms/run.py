import sqlite3,json,hashlib,sys,subprocess
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sha=lambda x:hashlib.sha256(x.encode()).hexdigest()
def project(c):
 raw=c.execute('select notes from locations where id=134 and parent_location_id=5').fetchone()[0];layout=json.loads(raw);h=sha(raw);rooms=layout['rooms'];out=[]
 for i,a in enumerate(rooms):
  assert all(0<=j<len(rooms) for j in a['connected_to']);assert all(i in rooms[j]['connected_to'] for j in a['connected_to']);out.append((f'134:0:{i}',134,i,h,json.dumps(a,sort_keys=True)))
 return out
f=p/'world.db'
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:assert project(c)==c.execute('select * from integration_rooms order by room_index').fetchall();print('fresh process room reconciliation passed')
 sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_learning_service/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('pragma foreign_keys=on');c.execute('create table integration_rooms(room_id text primary key,site_id integer references locations(id),room_index integer,layout_hash text,geometry text,unique(site_id,room_index))');c.commit();rows=project(c);c.executemany('insert into integration_rooms values(?,?,?,?,?)',rows);c.commit();assert rows==project(c);print('rooms',len(rows),'links',sum(len(json.loads(a[4])['connected_to']) for a in rows)//2);print('clock',c.execute('select * from integration_clock').fetchall());c.execute('begin');c.execute("update locations set notes=json_set(notes,'$.rooms[0].room_type','test') where id=134");assert project(c)!=rows;c.rollback();assert project(c)==rows;assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();print('layout change detected; rollback verified; integrity ok')
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
