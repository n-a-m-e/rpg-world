import sqlite3,json,hashlib,sys,subprocess
from pathlib import Path
p=Path(__file__).parent;r=p.parent
# Reuse the existing native Talktown projection adapter, without its test driver.
ns={'__file__':str(r/'unified_easy/run.py')};exec((r/'unified_easy/run.py').read_text().split("f=p/'world.db'")[0],ns);project=ns['project']
f=p/'world.db'
def candidates(c):
 d,t=c.execute('select day,tick from integration_clock').fetchone();q=project(c);loc=dict(c.execute('select id,current_location_id from actors'));out=[]
 for kind,pairs in [('mediation',q['local_rivalries']),('friendship_conversation',q['asymmetric_friendships'])]:
  for a,b in pairs:
   if loc[a] is None or loc[a]!=loc[b]:continue
   for x,y in [(a,b),(b,a)]:
    out.append(dict(key=f'{kind}:{x}:{y}',actor=x,target=y,location=loc[x],kind=kind,tick=t,source=q['relationship_hash']))
 return sorted(out,key=lambda x:x['key'])
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:
  assert candidates(c)==json.loads(c.execute('select payload from integration_social_candidates').fetchone()[0]);assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
 print('fresh process candidate regeneration passed');sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_easy/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('begin immediate');before=candidates(c);assert len({x['key'] for x in before})==len(before);c.execute('create table integration_social_candidates(id integer primary key check(id=1),payload text not null)');c.execute('insert into integration_social_candidates values(1,?)',(json.dumps(before),));c.commit()
 a=next(x for x in before if x['kind']=='mediation');c.execute('begin immediate');c.execute('update relationships set stance=0 where actor_a_id=? and actor_b_id=?',(a['actor'],a['target']));assert a['key'] not in {x['key'] for x in candidates(c)};c.rollback();assert candidates(c)==before
 result={'count':len(before),'mediation':sum(x['kind']=='mediation' for x in before),'friendship':sum(x['kind']=='friendship_conversation' for x in before),'tick':before[0]['tick'],'invalidation':True,'rollback':True}
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
(p/'results.json').write_text(json.dumps(result,indent=2));print(result)
