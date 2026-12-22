import sys,glob,json,sqlite3,os
from pathlib import Path
import numpy as np
p=Path(__file__).parent
sys.path.insert(0,glob.glob('/tmp/rpgtest/brileta-*')[0])
from brileta.util.pathfinding import _astar
sys.path.insert(0,'/mnt/data/newtests/Caerness-master')
from engine import db,simulation
out=p/'navigation.db';out.unlink(missing_ok=True)
with sqlite3.connect('/mnt/data/access_chain/access.db') as a,sqlite3.connect(out) as b:a.backup(b)
os.environ['CAERNESS_DB_PATH']=str(out)
access=json.load(open('/mnt/data/access_chain/results.json'))
with db.connect() as c:
 loc=access['location']; layout=json.loads(c.execute('select notes from locations where id=?',(loc,)).fetchone()[0]); tiles=np.array(layout['tiles']).T
 base=np.isin(tiles,[8,14,20,21,22,49,50,57,58,59]).astype(np.int16)
 start=(layout['entry_x'],layout['entry_y']); print('start',start,tiles[start],base[start]); rows=[]
 for hour in [16,8]:
  for actor in [99,140]:
   cost=base.copy(); denied=[]
   for r in access['rows']:
    if r['hour']==hour and r['actor']==actor and not r['permitted']:
     room=layout['rooms'][r['room']]; x,y,w,h=[room[k] for k in ['x','y','w','h']];cost[x:x+w,y:y+h]=0;denied.append(r['room'])
   for i,room in enumerate(layout['rooms']):
    x,y,w,h=[room[k] for k in ['x','y','w','h']]; candidates=[(a,b) for a in range(x,x+w) for b in range(y,y+h) if base[a,b]]
    goal=min(candidates,key=lambda q:abs(q[0]-(x+w/2))+abs(q[1]-(y+h/2))) if candidates else None
    path=_astar(cost,start,goal) if goal and cost[start] and cost[goal] else []
    reachable=bool(path) or (goal==start and bool(cost[start])); assert all(cost[tuple(q)]>0 for q in path)
    row=dict(actor=actor,hour=hour,room=i,kind=room['room_type'],permitted=i not in denied,goal=goal,reachable=reachable,steps=len(path),path=path); assert not reachable or row['permitted']; rows.append(row)
    row['event_id']=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),'navigation_plan','Navigation plan',json.dumps(row),source_actor_id=actor,location_id=loc,visibility='private'))
 c.commit(); result=dict(rows=rows,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()),start=start)
(p/'results.json').write_text(json.dumps(result,indent=2)); print([(h,a,sum(r['reachable'] for r in rows if r['hour']==h and r['actor']==a)) for h in [16,8] for a in [99,140]]); print(result['integrity'],result['fk'])
