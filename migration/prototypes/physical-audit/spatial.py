import sys,sqlite3,json,hashlib,dataclasses,os
from pathlib import Path
p=Path(__file__).parent
sys.path[:0]=['/mnt/data/newtests/autonomous_world-main','/mnt/data/newtests/Caerness-master']
from game.world.dungeon_gen import generate_dungeon_for_location
from game.systems.interior_gen import generate_realistic_interior
from engine import db,simulation
out=[]
def encode(o):
 if dataclasses.is_dataclass(o):return dataclasses.asdict(o)
 if hasattr(o,'tolist'):return o.tolist()
 if hasattr(o,'__dict__'):return vars(o)
 raise TypeError(type(o).__name__)
def serial(o):return json.dumps(o,default=encode,sort_keys=True)
dest=p/'spatial.db';dest.unlink(missing_ok=True)
with sqlite3.connect('/mnt/data/chain_next/success.db') as a,sqlite3.connect(dest) as b:a.backup(b)
os.environ['CAERNESS_DB_PATH']=str(dest)
with db.connect() as c:
 for k in ['house','tavern','castle','dungeon']:
  def gen():return generate_dungeon_for_location(10,20,42) if k=='dungeon' else generate_realistic_interior(k,k,seed=42,num_residents=6)
  a=gen();s=serial(a);repeat=s==serial(gen());loc=c.execute('insert into locations(name,kind,parent_location_id,notes) values(?,?,?,?)',(f'Test spatial {k}','site',15,s)).lastrowid
  restored=c.execute('select notes from locations where id=?',(loc,)).fetchone()[0]
  out.append(dict(kind=k,location=loc,rooms=sum(len(f.rooms) for f in a.floors) if k=='dungeon' else len(a.rooms),bytes=len(s.encode()),repeat=repeat,roundtrip=s==restored,sha256=hashlib.sha256(s.encode()).hexdigest()))
 c.commit(); integrity=c.execute('pragma integrity_check').fetchone()[0];fk=len(c.execute('pragma foreign_key_check').fetchall())
result=dict(sites=out,integrity=integrity,fk=fk);(p/'spatial.json').write_text(json.dumps(result,indent=2));print(result)
