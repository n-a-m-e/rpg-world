import sys,os,sqlite3,json
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest/src';sys.path[:0]=[str(r/'Caerness-master'),str(r/'Maxim-main/src'),str(p/'loom-engine-main/python')]
from engine import db,simulation,relationships
from maxim.decisions.nac import NAc,Valence
from loom_engine.ruleset_ast import evaluate_action,make_context
out={}
for name,actors in [('team',[140,645]),('navigator',[140]),('guard',[645])]:
 dest=p/(name+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(p.parent/'joint/full.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  day=simulation.current_day(c);state={'epoch':0,'worldSeed':0,'entities':{str(a):{'properties':{},'tags':[]} for a in actors}};checks={}
  for role,bonuses in [('navigation',{140:8,645:0}),('guard',{140:0,645:8})]:
   actor=max(actors,key=lambda a:bonuses[a]);check={'type':'check','roll':{'type':'dice','equation':f'1d20+{bonuses[actor]}'},'dc':{'type':'literal','value':15},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}};v=evaluate_action(state,check,make_context(state,str(actor),5));checks[role]={'actor':actor,'roll':v['roll'],'degree':v['degree']}
  success=all(x['degree']=='success' for x in checks.values());mem={}
  if len(actors)==2:
   for a,b in [(140,645),(645,140)]:
    n=NAc();n.load(str(p.parent/'cooperation'/f'full-{a}.json'),apply_decay=False);link=n.observe(event_type='tool',event_signature=f'cooperate:{b}',outcome_type='result',outcome_signature='expedition',outcome_valence=Valence.POSITIVE if success else Valence.NEGATIVE,delta_seconds=1.);mem[a]=link.predicted_value;n.save(str(p/f'{name}-{a}.json'),overwrite=True)
  simulation.advance_connection(c,7);out[name]=dict(checks=checks,success=success,memory=mem,day=simulation.current_day(c),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
