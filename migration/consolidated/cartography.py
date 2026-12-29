"""Historical firsthand and received cartography; trusted Adventure sources only."""
import argparse, ast, json, random, re, sqlite3, subprocess, sys
from contextlib import closing
from datetime import datetime,timedelta
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from rpg_world.state import sha, digest, backup
from rpg_world.upstream import load_cartography_api as load_api,seeded_cartography
from rpg_world.environment import actors_colocated,current_actor_location
from rpg_world.information import carry_rumor,publish_rumor_claim

def create_map(ns,actor,room,x,y,skill,key):
 return seeded_cartography(ns,actor,room,x,y,skill,key,restore_rng=False)

def derive_received(c,actor,ns):
 out=[]
 for report,raw in c.execute('select id,payload from integration_map_reports where recipient=? order by id',(actor,)):
  d=json.loads(raw);b=c.execute('select stance,confidence from actor_beliefs where actor_id=? and claim_id=?',(actor,d['claim'])).fetchone()
  if not b or b[0]!='accepts':continue
  match=re.fullmatch(r'.+ reports room ([\d:]+) at local coordinates (\[\d+, \d+\])',d['content']);assert match
  room=match[1];xy=json.loads(match[2]);key=sha(f'{actor}:{report}:100')[:8];m=create_map(ns,actor,room,*xy,100,key)
  payload=dict(room=room,recorded=[m.gx,m.gy],confidence=b[1],direct_observation=False,claim=d['claim'],source_report=report,skill=100)
  out.append((m.id,actor,report,json.dumps(payload,sort_keys=True)))
 return out
def apply_received(c,ns):
 rows=derive_received(c,645,ns)
 for row in rows:c.execute('insert or ignore into integration_received_maps values(?,?,?,?)',row)
 return rows

def derive_interior(c,actor,ns,skill=100):
 rows=c.execute('select distinct k.room_id,k.receipt,k.tick,k.layout_hash,r.geometry,r.site_id from integration_object_knowledge k join integration_rooms r on r.room_id=k.room_id where k.actor_id=? order by k.room_id',(actor,)).fetchall();out=[]
 for rid,receipt,tick,h,g,site in rows:
  assert sha(c.execute('select notes from locations where id=?',(site,)).fetchone()[0])==h
  g=json.loads(g);key=sha(f'{actor}:{rid}:{receipt}:{skill}')[:8];m=create_map(ns,actor,rid,g['x'],g['y'],skill,key)
  payload=json.dumps(dict(id=m.id,room=rid,site=site,recorded=[m.gx,m.gy],skill=skill,value=m.value),sort_keys=True);out.append((m.id,actor,rid,receipt,tick,h,payload))
 return out
def apply_interior(c,ns):
 rows=derive_interior(c,142,ns);assert len(rows)==2;assert not derive_interior(c,645,ns);assert not derive_interior(c,140,ns)
 for row in rows:c.execute('insert or ignore into integration_interior_maps values(?,?,?,?,?,?,?)',row)
 assert c.execute('select * from integration_interior_maps order by room_id').fetchall()==rows
 return rows

def apply_reports(c,belief,Rumor,sender=142,recipient=645):
 """Transmit only maps actually held by the co-located historical sender."""
 day,tick=c.execute('select day,tick from integration_clock').fetchone()
 assert sender!=recipient and actors_colocated(c,sender,recipient)
 location=current_actor_location(c,sender)
 out=[]
 for mid,payload in c.execute('select id,payload from integration_interior_maps where actor=? order by id',(sender,)).fetchall():
  key=sha(f'{mid}:{sender}:{recipient}')[:32]
  old=c.execute('select payload from integration_map_reports where id=?',(key,)).fetchone()
  if old:
   out.append(json.loads(old[0]));continue
  m=json.loads(payload)
  content=f'Aven reports room {m["room"]} at local coordinates {m["recorded"]}'
  rumor=Rumor(content,str(sender),tuple(m['recorded']),rumor_id=mid,confidence_level=.9,
              timestamp_created=datetime(2000,1,1)+timedelta(minutes=tick*30))
  with patch('uuid.uuid4',return_value=key):
   received=carry_rumor(rumor,sender,recipient,None)
  cid,eid,observed=publish_rumor_claim(c,belief,received,'map-report:'+mid,recipient,evidence_kind='testimony',source_actor=sender,statement=content)
  stance=observed.as_dict()
  result=dict(id=key,map=mid,sender=sender,recipient=recipient,day=day,tick=tick,location=location,
              content=received.content,confidence=received.confidence_level,heard_by=sorted(received.heard_by),
              depth=received.spread_count,claim=cid,belief=stance,direct_observation=False)
  c.execute('insert into integration_map_reports values(?,?,?,?,?)',(key,mid,sender,recipient,json.dumps(result,sort_keys=True)))
  out.append(result)
 return out


def run_reports(f,belief,Rumor):
 with closing(sqlite3.connect(f)) as c,c:
  c.row_factory=sqlite3.Row
  c.execute('pragma foreign_keys=on')
  c.execute('create table integration_map_reports(id text primary key,map_id text references integration_interior_maps(id),sender integer references actors(id),recipient integer references actors(id),payload text)')
  c.commit();before=digest(c)
  c.execute('begin immediate');apply_reports(c,belief,Rumor);c.rollback();assert digest(c)==before
  print('rollback exact')
  c.execute('begin immediate');result=apply_reports(c,belief,Rumor);assert len(result)==2;c.commit()
  after=digest(c);assert apply_reports(c,belief,Rumor)==result and digest(c)==after
  assert not apply_reports(c,belief,Rumor,645,140)
  assert c.execute('select count(*) from integration_object_knowledge where actor_id=645').fetchone()[0]==0
  assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
  print(json.dumps(result,indent=2));print('duplicate, knowledge isolation, integrity passed')
  return result


def run_received(f,ns):
 with closing(sqlite3.connect(f)) as c, c:
  c.execute('pragma foreign_keys=on');c.execute('create table integration_received_maps(id text primary key,actor integer references actors(id),report text references integration_map_reports(id),payload text,unique(actor,report))');c.commit();before=digest(c);c.execute('begin immediate');rows=apply_received(c,ns);assert len(rows)==2;c.rollback();assert digest(c)==before;print('rollback exact');c.execute('begin immediate');assert apply_received(c,ns)==rows;c.commit();after=digest(c);assert apply_received(c,ns)==rows and digest(c)==after;assert not derive_received(c,140,ns);assert c.execute('select count(*) from integration_object_knowledge where actor_id=645').fetchone()[0]==0
  c.commit();c.execute('begin immediate');c.execute("update actor_beliefs set stance='rejects' where actor_id=645 and claim_id=908");assert len(derive_received(c,645,ns))==1;c.rollback();assert digest(c)==after;print('rejected belief excluded from new derivation')
  c.execute('begin immediate');rid,raw=c.execute('select id,payload from integration_map_reports order by id limit 1').fetchone();d=json.loads(raw);d['content']=re.sub(r'\[\d+, \d+\]','[99, 98]',d['content']);c.execute('update integration_map_reports set payload=? where id=?',(json.dumps(d),rid));assert any(json.loads(x[3])['recorded']==[99,98] for x in derive_received(c,645,ns));c.rollback();assert digest(c)==after;print('counterfactual inaccurate report copied without truth lookup');assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok';print(rows);print('integrity passed')

def run_interior(f,ns):
 with closing(sqlite3.connect(f)) as c, c:
  c.execute('pragma foreign_keys=on');c.execute('create table integration_interior_maps(id text primary key,actor integer references actors(id),room_id text references integration_rooms(room_id),receipt text references integration_receipts(event_key),tick integer,layout_hash text,payload text)');c.commit();before=digest(c);c.execute('begin immediate');print('trial',apply_interior(c,ns));c.rollback();assert digest(c)==before;print('rollback exact');c.execute('begin immediate');print('commit',apply_interior(c,ns));c.commit();after=digest(c);apply_interior(c,ns);assert digest(c)==after;print('duplicate no-op');print('low skill control',derive_interior(c,142,ns,1));assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok';print('integrity passed')

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('profile',choices=['received','interior','reports'])
 p.add_argument('--database',type=Path,required=True)
 p.add_argument('--adventure-source',type=Path)
 p.add_argument('--caerness-source',type=Path)
 p.add_argument('--rumor-source',type=Path)
 p.add_argument('--restore-worker',type=Path,required=True)
 p.add_argument('--output',type=Path,required=True)
 p.add_argument('--verify',action='store_true')
 a=p.parse_args()
 if sys.flags.optimize:p.error('Assertions must be enabled')
 if a.profile=='reports':
  if not all((a.caerness_source,a.rumor_source)):p.error('reports requires --caerness-source and --rumor-source')
  sys.path[:0]=[str(x.resolve(strict=True)) for x in (a.caerness_source,a.rumor_source)]
  from engine import belief
  from rumor_engine import Rumor
  f=a.output/'world.db'
  if a.verify:
   with closing(sqlite3.connect(f)) as c,c:
    c.execute('begin immediate');before=digest(c);assert len(apply_reports(c,belief,Rumor))==2;assert digest(c)==before
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
   print('fresh process duplicate unchanged');return
  a.output.mkdir(parents=True,exist_ok=False);backup(a.database,f)
  run_reports(f,belief,Rumor)
  subprocess.run([sys.executable,__file__,*sys.argv[1:],'--verify'],check=True)
  subprocess.run([sys.executable,str(a.restore_worker),str(f)],check=True)
  return
 if a.adventure_source is None:p.error('--adventure-source required')
 ns=load_api(a.adventure_source.resolve()); f=a.output/'world.db'
 apply=apply_received if a.profile=='received' else apply_interior
 if a.verify:
  with closing(sqlite3.connect(f)) as c:
   before=digest(c); rows=apply(c); assert len(rows)==2 and digest(c)==before
  return
 a.output.mkdir(parents=True,exist_ok=False); backup(a.database,f)
 (run_received if a.profile=='received' else run_interior)(f,ns)
 subprocess.run([sys.executable,__file__,*sys.argv[1:],'--verify'],check=True)
 subprocess.run([sys.executable,str(a.restore_worker),str(f)],check=True)

if __name__=='__main__': main()
