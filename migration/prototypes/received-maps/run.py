import sqlite3,json,hashlib,sys,ast,random,subprocess,re
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch
p=Path(__file__).parent;r=p.parent;f=p/'world.db';src=r/'unified_explore/src/Adventure-main';sys.path.insert(0,str(src));import items
ns={'random':random,'items':items};tree=ast.parse((src/'entities.py').read_text())
for name in ['create_map','get_map_value']:
 node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name);exec(compile(ast.Module(body=[node],type_ignores=[]),'upstream','exec'),ns)
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
def digest(c):return sha('\n'.join(c.iterdump()))
def derive(c,actor):
 out=[]
 for report,raw in c.execute('select id,payload from integration_map_reports where recipient=? order by id',(actor,)):
  d=json.loads(raw);b=c.execute('select stance,confidence from actor_beliefs where actor_id=? and claim_id=?',(actor,d['claim'])).fetchone()
  if not b or b[0]!='accepts':continue
  match=re.fullmatch(r'.+ reports room ([\d:]+) at local coordinates (\[\d+, \d+\])',d['content']);assert match
  room=match[1];xy=json.loads(match[2]);key=sha(f'{actor}:{report}:100')[:8];random.seed(int(key,16));obj=N(world_size=100,item_type_objs={'parchment':N(base_value=1),'ink':N(base_value=1)},economy=N(set_base_value=lambda *a:None));obj.get_map_value=lambda lvl:ns['get_map_value'](obj,lvl)
  with patch('uuid.uuid4',return_value=N(hex=key)):m=ns['create_map'](obj,N(name=room,gx=xy[0],gy=xy[1]),creator=actor,cartography_lvl=100)
  payload=dict(room=room,recorded=[m.gx,m.gy],confidence=b[1],direct_observation=False,claim=d['claim'],source_report=report,skill=100)
  out.append((m.id,actor,report,json.dumps(payload,sort_keys=True)))
 return out
def apply(c):
 rows=derive(c,645)
 for row in rows:c.execute('insert or ignore into integration_received_maps values(?,?,?,?)',row)
 return rows
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:
  before=digest(c);assert len(apply(c))==2;assert digest(c)==before;print('fresh process duplicate unchanged')
 sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_map_reports/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('pragma foreign_keys=on');c.execute('create table integration_received_maps(id text primary key,actor integer references actors(id),report text references integration_map_reports(id),payload text,unique(actor,report))');c.commit();before=digest(c);c.execute('begin immediate');rows=apply(c);assert len(rows)==2;c.rollback();assert digest(c)==before;print('rollback exact');c.execute('begin immediate');assert apply(c)==rows;c.commit();after=digest(c);assert apply(c)==rows and digest(c)==after;assert not derive(c,140);assert c.execute('select count(*) from integration_object_knowledge where actor_id=645').fetchone()[0]==0
 c.commit();c.execute('begin immediate');c.execute("update actor_beliefs set stance='rejects' where actor_id=645 and claim_id=908");assert len(derive(c,645))==1;c.rollback();assert digest(c)==after;print('rejected belief excluded from new derivation')
 c.execute('begin immediate');rid,raw=c.execute('select id,payload from integration_map_reports order by id limit 1').fetchone();d=json.loads(raw);d['content']=re.sub(r'\[\d+, \d+\]','[99, 98]',d['content']);c.execute('update integration_map_reports set payload=? where id=?',(json.dumps(d),rid));assert any(json.loads(x[3])['recorded']==[99,98] for x in derive(c,645));c.rollback();assert digest(c)==after;print('counterfactual inaccurate report copied without truth lookup');assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok';print(rows);print('integrity passed')
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
