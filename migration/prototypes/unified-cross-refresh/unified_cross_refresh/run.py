import sys,sqlite3,json,hashlib,glob,subprocess
from pathlib import Path
from types import SimpleNamespace as N
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[glob.glob(str(r/'injury_mystery/src/one-sim*/sim'))[0]]
from onesim.tom import note_perception
src=(r/'retest/src/talktown-master/drama.py').read_text();ns={};exec('\n'.join(l.replace('print ','print(',1)+')' if l.lstrip().startswith('print ') else l for l in src.splitlines()),ns)
class Person:
 def __init__(self,id):self.id=id;self.relationships={};self.friends=[]
 def dislikes(self,o):return self.relationships.get(o,0)<-10
sha=lambda x:hashlib.sha256(x.encode()).hexdigest()
f=p/'world.db';f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_registry/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('pragma foreign_keys=on');c.execute('begin immediate');day,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);mem=json.loads(json.dumps(s['memory']));loc=dict(c.execute('select id,current_location_id from actors'));assert loc[142]==loc[645];name=c.execute('select name from locations where id=?',(loc[645],)).fetchone()[0];note_perception(mem,'645','Sable Pike',str(loc[645]),name,'unknown','co-location proxy',day,day)
 people={}
 for a,b,v in c.execute('select actor_a_id,actor_b_id,stance from relationships'):
  for i in (a,b):people.setdefault(i,Person(i))
  people[a].relationships[people[b]]=v
 for x in people.values():x.friends=[y for y,v in x.relationships.items() if v>20]
 pairs=sorted({tuple(sorted(x.id for x in e.subjects)) for e in ns['StoryRecognizer'](N(town=N(residents=list(people.values()))))._excavate_rivalries()});local=[x for x in pairs if loc.get(x[0]) is not None and loc.get(x[0])==loc.get(x[1])]
 result={'day':day,'investigation':mem,'political':{'rivalries':pairs,'colocated':local},'historical_seen_day':s['memory']['645']['seen_day']};s['current_projection']['investigation']=mem;s['current_projection']['political']=result['political'];c.execute('update integration_checkpoint set payload=?',(json.dumps(s,sort_keys=True),));c.commit()
with sqlite3.connect(f) as c:
 s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);assert s['current_projection']['investigation']==mem
 for k,h in c.execute('select key,sha256 from integration_projection_registry'):assert sha(json.dumps(s[k],sort_keys=True))==h
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
result['economic_restore']=json.loads(subprocess.check_output([sys.executable,str(r/'unified_feedback_replay/restore.py'),str(f)]));(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
