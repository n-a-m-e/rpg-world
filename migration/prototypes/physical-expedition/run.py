import sys,os,sqlite3,json
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest/src';sys.path[:0]=[str(r/'Caerness-master'),str(r/'Maxim-main/src'),str(p.parent/'interdependence/loom-engine-main/python')]
from engine import db,simulation,ecology
from loom_engine.ruleset_ast import evaluate_action,make_context
out={}
for branch,actors in [('20',[140,645]),('90',[140])]:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(p.parent/'invite'/ (branch+'.db')) as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  day=simulation.current_day(c); origin=51; target=5
  assert ecology.find_route_path(c,origin,target)
  plans={a:ecology.start_travel(c,'actor',a,target,metadata={'experiment':'expedition','invitation':119}) for a in actors}
  arrivals={}; trace=[]
  for i in range(60):
   simulation.advance_connection(c,1); now=simulation.current_day(c)
   rows=[dict(c.execute('select * from travel_plans where id=?',(pid,)).fetchone()) for pid in plans.values()]
   trace.append([now,[(x['subject_id'],x['status'],x['current_location_id']) for x in rows]])
   for x in rows:
    if x['status']=='arrived':arrivals.setdefault(x['subject_id'],now)
   if len(arrivals)==len(actors):break
  checks={}; state={'epoch':0,'worldSeed':0,'entities':{str(a):{'properties':{},'tags':[]} for a in actors}}
  if len(arrivals)==len(actors):
   for role,bonuses in [('navigation',{140:8,645:0}),('guard',{140:0,645:8})]:
    actor=max(actors,key=lambda a:bonuses[a]);check={'type':'check','roll':{'type':'dice','equation':f'1d20+{bonuses[actor]}'},'dc':{'type':'literal','value':15},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}};v=evaluate_action(state,check,make_context(state,str(actor),5));checks[role]={'actor':actor,'roll':v['roll'],'degree':v['degree']}
  out[branch]=dict(start=day,end=simulation.current_day(c),destination=dict(c.execute('select id,name from locations where id=?',(target,)).fetchone()),arrivals=arrivals,positions=[dict(x) for x in c.execute('select id,name,current_location_id,status from actors where id in (140,645)')],checks=checks,trace=trace,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps({k:{a:b for a,b in v.items() if a!='trace'} for k,v in out.items()},indent=2))
